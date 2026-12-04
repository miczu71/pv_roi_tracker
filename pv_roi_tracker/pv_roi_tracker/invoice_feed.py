"""Eksport faktur Tauron do /share dla magazynu faktur w Budżecie.

Źródłem prawdy o dokumentach jest lista z eBOK (`EbokDocument`); zaimportowane rekordy
`invoice_store` dają kwotę przelewu po depozycie prosumenckim, okres i PDF. Wynik:
`<feed_dir>/faktury.json` i obok PDF-y.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

from . import invoice_store
from .ebok_client import EbokDocument, EbokLoginBlocked, normalize_signature

logger = logging.getLogger(__name__)

SOURCE = 'tauron'
FEED_NAME = 'faktury.json'
_AMOUNT_TOLERANCE = 0.02


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Nazwa per wątek: eksport z panelu WWW i z harmonogramu mogą się nałożyć.
    tmp = path.with_name(f'{path.name}.{threading.get_ident()}.tmp')
    try:
        tmp.write_bytes(data)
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


def _issued_iso(issued_on: str) -> Optional[str]:
    try:
        return datetime.strptime(issued_on or '', '%d.%m.%Y').date().isoformat()
    except ValueError:
        return None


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


def _transfer_amount(gross: float, records: list) -> float:
    """Kwota przelewu: brutto z eBOK bywa częściowo pokryte depozytem prosumenckim."""
    if gross > 0:
        parts = [(r['amount_due_pln'], r.get('deposit_used_pln') or 0.0) for r in records
                 if r.get('doc_type', 'rozliczeniowa') == 'rozliczeniowa'
                 and r.get('amount_due_pln') is not None]
        for due, used in parts:
            if abs(due + used - gross) < _AMOUNT_TOLERANCE:
                return round(due, 2)
        if parts and abs(sum(due + used for due, used in parts) - gross) < _AMOUNT_TOLERANCE:
            return round(sum(due for due, _ in parts), 2)
    return round(gross, 2)


def _has_content(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def export(docs, records, payment_state: dict, feed_dir: Path,
           fetch_pdf: Optional[Callable[[EbokDocument], bytes]] = None,
           max_downloads: int = 15) -> dict:
    """Zapisuje `faktury.json` i brakujące PDF-y do `feed_dir`; zwraca liczniki.
    Pusta `docs` nic nie zapisuje. `EbokLoginBlocked` z `fetch_pdf` propaguje."""
    counts = {'invoices': 0, 'pdf_copied': 0, 'pdf_downloaded': 0, 'pdf_failed': 0, 'pdf_pending': 0}
    if not docs:
        return counts
    feed_dir = Path(feed_dir)
    feed_dir.mkdir(parents=True, exist_ok=True)

    by_signature: dict = {}
    for rec in records:
        keys = {normalize_signature(rec.get('invoice_number') or ''),
                invoice_store._doc_signature(rec.get('filename') or '')}
        for key in keys - {''}:
            by_signature.setdefault(key, []).append(rec)

    attempts = 0
    items = []
    # Od najnowszych: przy limicie pobrań świeże faktury dostają PDF jako pierwsze.
    for doc in sorted(docs, key=lambda d: _issued_iso(d.issued_on) or '', reverse=True):
        if doc.amount_gross_pln is None:
            continue
        key = normalize_signature(doc.signature)
        matched = by_signature.get(key, [])
        gross = round(doc.amount_gross_pln, 2)
        amount = _transfer_amount(doc.amount_gross_pln, matched)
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

        name = f'{key}.pdf'
        target = feed_dir / name
        if key and not _has_content(target):
            try:
                source = next((p for p in (Path(r['pdf_path']) for r in matched if r.get('pdf_path'))
                               if _has_content(p)), None)
                if source:
                    _atomic_write(target, source.read_bytes())
                    counts['pdf_copied'] += 1
                elif fetch_pdf and doc.pdf_url:
                    if attempts >= max_downloads:
                        counts['pdf_pending'] += 1
                    else:
                        attempts += 1
                        _atomic_write(target, fetch_pdf(doc))
                        counts['pdf_downloaded'] += 1
            except EbokLoginBlocked:
                raise
            except Exception as exc:
                # Sam typ błędu: treść wyjątków HTTP zawiera URL dokumentu.
                logger.warning('Eksport faktur: PDF %s nie powiódł się (%s)',
                               doc.signature, type(exc).__name__)
                counts['pdf_failed'] += 1
        if key and _has_content(target):
            item['pdf'] = name
        items.append(item)

    counts['invoices'] = len(items)
    _write_json(feed_dir / FEED_NAME, {
        'zrodlo': SOURCE,
        'wygenerowano': datetime.now().astimezone().isoformat(timespec='seconds'),
        'faktury': items,
    })
    return counts
