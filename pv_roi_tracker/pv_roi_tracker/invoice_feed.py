"""Eksport faktur Tauron do /share dla magazynu faktur w Budżecie.

Źródłem prawdy o dokumentach jest lista z eBOK (`EbokDocument`); zaimportowane rekordy
`invoice_store` dają kwotę przelewu po depozycie prosumenckim, okres i PDF (gdy rekordy nie
uzgadniają się z brutto, kwota pochodzi z blankietu w PDF). Wynik:
`<feed_dir>/faktury.json` i obok PDF-y.
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

import requests

from . import invoice_parser, invoice_store
from .ebok_client import (EbokDocument, EbokLoginBlocked, EbokLoginFailed, _parse_date,
                          normalize_signature)

logger = logging.getLogger(__name__)

SOURCE = 'tauron'
FEED_NAME = 'faktury.json'
FAILURES_NAME = '.pdf_failures.json'
MAX_CONSECUTIVE_FAILURES = 3
_AMOUNT_TOLERANCE = 0.02
_SLIP_PARTS = 2  # jeden blankiet: odcinek i potwierdzenie
# „Do zapłaty PLN ***123,45***” z blankietu; „.” za „ł”, bo pypdf psuje polskie znaki.
_SLIP_AMOUNT = re.compile(r'Do\s+zap.aty\s+PLN\s*\*{3}\s*(\d[\d \xa0\u202f]*,\d{2})\s*\*{3}', re.I)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # /share jest wspólny z innymi add-onami: losowa nazwa tmp tworzona na wyłączność.
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f'{path.name}.', suffix='.tmp')
    tmp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as fh:
            os.fchmod(fh.fileno(), 0o644)
            fh.write(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _write_json(path: Path, doc) -> None:
    _atomic_write(path, json.dumps(doc, indent=2, ensure_ascii=False).encode('utf-8'))


def save_documents(docs, path: Path) -> None:
    """Snapshot listy dokumentów eBOK. Pusta lista nie nadpisuje poprzedniego."""
    if not docs:
        return
    rows = []
    for doc in docs:
        row = asdict(doc)
        row['due_date'] = doc.due_date.isoformat() if doc.due_date else None
        rows.append(row)
    _write_json(Path(path), rows)


def load_documents(path: Path) -> list[EbokDocument]:
    """Ostatni snapshot; brak pliku albo zła zawartość → []."""
    try:
        docs = []
        for row in json.loads(Path(path).read_text(encoding='utf-8')):
            due = row.get('due_date')
            docs.append(EbokDocument(**{**row, 'due_date': date.fromisoformat(due) if due else None}))
        return docs
    except FileNotFoundError:
        return []
    except (OSError, ValueError, TypeError, AttributeError):
        logger.warning('Snapshot dokumentów eBOK nieczytelny: %s', path, exc_info=True)
        return []


def merge_partial(docs, previous) -> list:
    """Lista bez pozycji „do zapłaty” (eBOK zwrócił samo archiwum): zachowaj niezapłacone
    z poprzedniego snapshotu, żeby faktura nie zniknęła z feedu."""
    seen = {normalize_signature(d.signature) for d in docs}
    return list(docs) + [d for d in previous
                         if not d.paid and normalize_signature(d.signature) not in seen]


def _issued_iso(issued_on: str) -> Optional[str]:
    issued = _parse_date(issued_on)
    return issued.isoformat() if issued else None


def _period(records: list) -> Optional[tuple]:
    """(od, do) ISO ze wszystkich rekordów dokumentu; None gdy żaden nie ma czytelnego okresu."""
    ranges = []
    for rec in records:
        raw = invoice_store._period_range(rec.get('billing_period_raw'))
        if raw is None:
            continue
        try:
            ranges.append((date(*raw[0]), date(*raw[1])))
        except ValueError:
            continue
    if not ranges:
        return None
    return min(r[0] for r in ranges).isoformat(), max(r[1] for r in ranges).isoformat()


def _transfer_amount(gross: float, records: list) -> Optional[float]:
    """Kwota przelewu: brutto z eBOK bywa częściowo pokryte depozytem prosumenckim.
    None, gdy brutto > 0, a żadna grupa rekordów się z nim nie uzgadnia."""
    if gross > 0:
        parts = [(r['amount_due_pln'], r.get('deposit_used_pln') or 0.0) for r in records
                 if r.get('doc_type', 'rozliczeniowa') == 'rozliczeniowa'
                 and r.get('amount_due_pln') is not None]
        # Najpierw pojedynczy rekord, potem suma wszystkich (dokument z kilku części).
        for group in [[part] for part in parts] + ([parts] if parts else []):
            if abs(sum(due + used for due, used in group) - gross) < _AMOUNT_TOLERANCE:
                return round(sum(due for due, _ in group), 2)
        return None
    return gross


def _slip_amount(path: Path, signature: str) -> Optional[float]:
    """Kwota z blankietu w PDF; None, gdy brak, kilka różnych, więcej niż jeden blankiet
    (odcinek i potwierdzenie) albo PDF nieczytelny."""
    try:
        text = invoice_parser._extract_text(path.read_bytes())
    except Exception as exc:
        # Sam typ błędu: treść wyjątku parsera może cytować zawartość PDF.
        logger.warning('Eksport faktur: odczyt PDF %s nie powiódł się (%s)',
                       signature, type(exc.__cause__ or exc).__name__)
        return None
    found = _SLIP_AMOUNT.findall(text)
    amounts = {invoice_parser._n(re.sub(r'\s', '', raw)) for raw in found}
    return amounts.pop() if len(found) <= _SLIP_PARTS and len(amounts) == 1 else None


def _has_content(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _records_by_signature(records) -> dict:
    by_signature: dict = {}
    for rec in records:
        keys = {normalize_signature(rec.get('invoice_number') or ''),
                invoice_store._doc_signature(rec.get('filename') or '')}
        for key in keys - {''}:
            by_signature.setdefault(key, []).append(rec)
    return by_signature


def _local_pdf(matched: list) -> Optional[Path]:
    return next((p for p in (Path(r['pdf_path']) for r in matched if r.get('pdf_path'))
                 if _has_content(p)), None)


def _newest_first(docs) -> list:
    return sorted(docs, key=lambda d: _issued_iso(d.issued_on) or '', reverse=True)


def _load_failures(path: Path) -> set:
    try:
        return set(json.loads(path.read_text(encoding='utf-8')))
    except FileNotFoundError:
        return set()
    except (OSError, ValueError, TypeError):
        logger.warning('Eksport faktur: nieczytelna lista nieudanych PDF %s', path, exc_info=True)
        return set()


def download_missing(docs, records, feed_dir: Path, fetch_pdf: Callable[[EbokDocument], bytes],
                     max_downloads: int = 15) -> dict:
    """Dociąga z eBOK PDF-y, których nie ma w `feed_dir` ani w lokalnych rekordach.
    Wcześniej nieudane idą na koniec kolejki, żeby nie zjadały limitu. Błąd sieci, logowania
    albo kilka porażek z rzędu kończy pobieranie w tym przebiegu; `EbokLoginBlocked` propaguje."""
    counts = {'pdf_downloaded': 0, 'pdf_failed': 0, 'pdf_pending': 0}
    feed_dir = Path(feed_dir)
    feed_dir.mkdir(parents=True, exist_ok=True)
    by_signature = _records_by_signature(records)
    failures_path = feed_dir / FAILURES_NAME
    failures = _load_failures(failures_path)

    queue = []
    for doc in _newest_first(docs):
        key = normalize_signature(doc.signature)
        if (key and doc.pdf_url and doc.amount_gross_pln is not None
                and not _has_content(feed_dir / f'{key}.pdf')
                and not _local_pdf(by_signature.get(key, []))):
            queue.append((key, doc))
    queue.sort(key=lambda entry: entry[0] in failures)

    attempts = in_row = 0
    stopped = False
    try:
        for key, doc in queue:
            if stopped or attempts >= max_downloads:
                counts['pdf_pending'] += 1
                continue
            attempts += 1
            try:
                _atomic_write(feed_dir / f'{key}.pdf', fetch_pdf(doc))
            except EbokLoginBlocked:
                raise
            except Exception as exc:
                # Sam typ błędu: treść wyjątków HTTP zawiera URL dokumentu.
                logger.warning('Eksport faktur: PDF %s nie powiódł się (%s)',
                               doc.signature, type(exc).__name__)
                counts['pdf_failed'] += 1
                in_row += 1
                outage = isinstance(exc, (EbokLoginFailed, requests.exceptions.RequestException))
                if not outage:
                    failures.add(key)
                stopped = outage or in_row >= MAX_CONSECUTIVE_FAILURES
            else:
                counts['pdf_downloaded'] += 1
                in_row = 0
                failures.discard(key)
    finally:
        if failures or failures_path.exists():
            _write_json(failures_path, sorted(failures))
    return counts


def export(docs, records, payment_state: dict, feed_dir: Path) -> dict:
    """Zapisuje `faktury.json` i kopiuje lokalne PDF-y do `feed_dir`; zwraca liczniki.
    Bez sieci (brakujące PDF-y dociąga `download_missing`). Pusta `docs` nic nie zapisuje."""
    counts = {'invoices': 0, 'pdf_copied': 0, 'pdf_copy_failed': 0}
    if not docs:
        return counts
    feed_dir = Path(feed_dir)
    feed_dir.mkdir(parents=True, exist_ok=True)
    by_signature = _records_by_signature(records)

    items = []
    for doc in _newest_first(docs):
        if doc.amount_gross_pln is None:
            continue
        key = normalize_signature(doc.signature)
        matched = by_signature.get(key, [])
        gross = round(doc.amount_gross_pln, 2)
        name = f'{key}.pdf'
        target = feed_dir / name
        source = _local_pdf(matched) if key and not _has_content(target) else None
        if source:
            try:
                _atomic_write(target, source.read_bytes())
                counts['pdf_copied'] += 1
            except OSError:
                logger.warning('Eksport faktur: kopia PDF %s nie powiodła się',
                               doc.signature, exc_info=True)
                counts['pdf_copy_failed'] += 1
        has_pdf = bool(key) and _has_content(target)

        amount = _transfer_amount(gross, matched)
        if amount is None:
            pdf = target if has_pdf else _local_pdf(matched)
            slip = _slip_amount(pdf, doc.signature) if pdf else None
            if slip is not None and 0 < slip < gross:
                amount = slip
                logger.info('Eksport faktur: %s – kwota z blankietu w PDF', doc.signature)
            else:
                amount = gross
        paid = bool(doc.paid or (payment_state.get(doc.signature) or {}).get('paid') or amount <= 0)

        item = {'numer': doc.signature,
                'data_wystawienia': _issued_iso(doc.issued_on),
                'termin_platnosci': doc.due_date.isoformat() if doc.due_date else None,
                'kwota': amount,
                'do_zaplaty': 0 if paid else amount,
                'status': 'oplacona' if paid else 'nieoplacona'}
        if gross != amount:
            item['brutto'] = gross
        period = _period(matched)
        if period:
            item['okres_od'], item['okres_do'] = period

        if has_pdf:
            item['pdf'] = name
        items.append(item)

    counts['invoices'] = len(items)
    _write_json(feed_dir / FEED_NAME, {
        'zrodlo': SOURCE,
        'wygenerowano': datetime.now().astimezone().isoformat(timespec='seconds'),
        'faktury': items,
    })
    return counts
