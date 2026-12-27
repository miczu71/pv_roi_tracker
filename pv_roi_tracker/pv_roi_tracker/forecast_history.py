"""Zapisane prognozy faktury: `{miesiąc rozliczeniowy: {dzień prognozy: wpis}}` w jednym pliku."""
from __future__ import annotations

import json
import logging
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from .battery_store import _atomic_write

logger = logging.getLogger(__name__)

_VERSION = 1
_lock = threading.RLock()      # odczyt-zmiana-zapis z więcej niż jednego wątku
DEFAULT_METHODS = {'kwh': 'tempo', 'price': 'last_invoice'}
# pole wpisu → pole `DepositResult.next_invoice`
_FIELDS = {'kwh': 'kwh', 'kwh_to_date': 'kwh_to_date', 'days': 'days', 'basis_ym': 'basis_ym',
           'price_per_kwh': 'price_per_kwh', 'energy': 'energy_cost_proj',
           'distribution': 'distribution_proj', 'fixed': 'fixed_proj', 'deposit_used': 'used',
           'amount_due': 'amount_due_proj'}


def entry(next_invoice: Optional[dict], day: date, reconstructed: bool = False) -> Optional[dict]:
    """Wpis z prognozy dnia `day`; bez kwoty do zapłaty nie ma czego zapisać."""
    if not next_invoice or next_invoice.get('amount_due_proj') is None:
        return None
    return {'billing_ym': next_invoice['billing_ym'], 'date': day.isoformat(),
            **{field: next_invoice.get(src) for field, src in _FIELDS.items()},
            'methods': dict(next_invoice.get('methods') or DEFAULT_METHODS),
            **({'alternatives': next_invoice['alternatives']}
               if next_invoice.get('alternatives') else {}),
            'reconstructed': reconstructed}


def _read(path: Path) -> dict:
    """Cały dokument z pliku. Uszkodzony jest odkładany na bok; błąd odczytu leci dalej,
    żeby zapis nie nadpisał historii, której nie dało się przeczytać."""
    empty = {'version': _VERSION, 'months': {}}
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return empty
    try:
        doc = json.loads(raw)
        if not all(isinstance(days, dict) for days in doc['months'].values()):
            raise ValueError('zła struktura')
    except (ValueError, TypeError, KeyError, AttributeError):
        aside = path.with_name(f'{path.name}.corrupt-{datetime.now():%Y%m%d-%H%M%S-%f}')
        path.rename(aside)
        logger.error('Historia prognoz: plik %s uszkodzony, odłożony jako %s',
                     path, aside.name, exc_info=True)
        return empty
    return doc


def load(path) -> dict:
    """Miesiące z pliku."""
    with _lock:
        return _read(Path(path))['months']


def record(path, item: Optional[dict]) -> None:
    """Zapisuje wpis; w danym dniu wygrywa ostatni."""
    if item is None:
        return
    path = Path(path)
    with _lock:
        doc = _read(path)
        days = doc['months'].setdefault(item['billing_ym'], {})
        if days.get(item['date']) == item:
            return
        days[item['date']] = item
        doc['months'][item['billing_ym']] = dict(sorted(days.items()))
        _atomic_write(path, doc)


def notified(path) -> set:
    """Miesiące, o których ocenie poszło już powiadomienie."""
    with _lock:
        return set(_read(Path(path)).get('notified') or [])


def mark_notified(path, ym: str) -> None:
    path = Path(path)
    with _lock:
        doc = _read(path)
        doc['notified'] = sorted({*(doc.get('notified') or []), ym})
        _atomic_write(path, doc)


def load_mode(path) -> str:
    """'auto' (metoda wybierana z błędów) albo 'fixed' (zawsze po staremu)."""
    with _lock:
        return _read(Path(path)).get('mode') or 'auto'


def set_mode(path, mode: str) -> None:
    path = Path(path)
    with _lock:
        doc = _read(path)
        doc['mode'] = mode
        _atomic_write(path, doc)


def backfill_version(path) -> Optional[int]:
    """Wersja wykonanego odtworzenia przeszłości; None, gdy go nie było."""
    with _lock:
        return (_read(Path(path)).get('backfill') or {}).get('version')


def add_reconstructed(path, entries: list, meta: Optional[dict]) -> None:
    """Dopisuje wpisy odtworzone, nie ruszając prawdziwych; `meta` oznacza zakończone odtworzenie."""
    path = Path(path)
    with _lock:
        doc = _read(path)
        for item in entries:
            days = doc['months'].setdefault(item['billing_ym'], {})
            if days.get(item['date'], {}).get('reconstructed', True):
                days[item['date']] = item
        doc['months'] = {ym: dict(sorted(days.items())) for ym, days in doc['months'].items()}
        if meta is not None:
            doc['backfill'] = meta
        _atomic_write(path, doc)
