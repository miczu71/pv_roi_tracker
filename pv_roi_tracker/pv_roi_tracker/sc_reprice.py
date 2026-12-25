"""Przeliczenie historii: wycena autokonsumpcji i efektu baterii ceną strefy taryfy każdej godziny.

Dwa kroki wzorem rebase.py — nic nie jest zapisane, dopóki nie zawoła się apply():
  simulate() — tylko odczyt; raport różnic per miesiąc + ROI przed/po.
  apply()    — kopia historic.json (*.bak-<UTC>), potem zapis.

Zmienia WYŁĄCZNIE `self_consumed_savings_pln`, `sc_pricing`, `battery_arbitrage_savings_pln`
i `battery_pricing` rekordu oraz składniki korzyści z baterii
(BATTERY_PARTS_FIELDS, także przy ręcznej kwocie efektu). Miesiąc z fakturą zachowuje kWh z rekordu (faktura jest
ostateczna); godzinowy kształt tylko je rozkłada na strefy cenowe. Efekt baterii nie jest
skalowany (faktura nie mówi nic o ładowaniu). Autokonsumpcja i bateria są rozstrzygane
niezależnie. Kwoty poprawione ręcznie (tag 'manual') zostają bez zmian.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from . import historic_store, roi
from .models import BATTERY_PARTS_FIELDS, MonthlyRecord, battery_benefit
from .rebase import _roi_headline
from .sc_pricing import battery_effect, battery_parts, hourly_sc, zone_priced_self_consumption

logger = logging.getLogger(__name__)

FetchHourly = Callable[[int, int], tuple]
PriceAt = Callable[[str], Optional[float]]


def _default_fetch_hourly(year: int, month: int) -> tuple:
    from . import live_reader
    sources = live_reader.get_energy_dashboard_sources()
    return live_reader.get_hourly_roles(sources, year, month)


def _reprice_record(rec: dict, frozen: bool, produced_h: dict, exported_h: dict,
                    price_at: PriceAt) -> tuple:
    """Autokonsumpcja -> (new_pln | None, tag, method, kwh). new_pln None = wartość bez zmian."""
    old_kwh = rec.get('self_consumed_kwh')
    fallback = (None, 'monthly_avg', 'monthly_avg', old_kwh)
    if not produced_h or not exported_h:
        return fallback

    if not frozen:
        res = zone_priced_self_consumption(produced_h, exported_h, price_at)
        if res is None:
            return fallback
        kwh, pln = res
        return pln, 'hourly_zone', 'hourly_zone', kwh

    if not isinstance(old_kwh, (int, float)):
        return fallback
    sc_h = hourly_sc(produced_h, exported_h)
    total = sum(sc_h.values())
    if total <= 0:
        return fallback
    factor = old_kwh / total
    pln = 0.0
    for hour, sc in sc_h.items():
        if sc <= 0:
            continue
        price = price_at(hour)
        if price is None:
            logger.warning('sc_reprice: brak ceny dla godziny %s — miesiąc bez zmian', hour)
            return fallback
        pln += sc * factor * price
    return round(pln, 2), 'hourly_zone', 'hourly_zone_invoice', old_kwh


def _without_tag_downgrade(changes: dict, current_tag: Optional[str]) -> dict:
    """Chwilowy brak danych (tag bez nowej kwoty) nie degraduje wyceny godzinowej."""
    if 'self_consumed_savings_pln' not in changes and current_tag == 'hourly_zone':
        return {k: v for k, v in changes.items() if k != 'sc_pricing'}
    return changes


def _delta(old, new) -> Optional[float]:
    """Zmiana wartości; nowa wartość przy braku starej liczy się od 0 (jak w sumie ROI)."""
    if not isinstance(new, (int, float)):
        return None
    return new - (old if isinstance(old, (int, float)) else 0.0)


def _build(records: list, reconciled_months: set, fetch_hourly: FetchHourly,
           price_at: Optional[PriceAt], roi_kwargs: dict) -> tuple:
    """-> (raport, {(rok, miesiąc): tylko przeliczone pola}, rekordy po zmianie)."""
    if price_at is None:
        raise ValueError('price_at is required')
    months_out, unchanged, no_data = [], [], []
    updates: dict = {}
    new_dicts: list[dict] = []

    for r in sorted(records, key=lambda rec: (rec.year, rec.month)):
        d = r.to_dict()
        ym = f'{r.year}-{r.month:02d}'
        if not historic_store.has_energy_data(r.produced_kwh):
            unchanged.append(ym)
            new_dicts.append(d)
            continue
        frozen = (r.year, r.month) in reconciled_months
        produced_h, exported_h, charge_h, discharge_h = fetch_hourly(r.year, r.month)
        if d.get('sc_pricing') == 'manual':
            new_pln, tag, method, kwh = None, 'manual', 'manual', d.get('self_consumed_kwh')
        else:
            new_pln, tag, method, kwh = _reprice_record(d, frozen, produced_h, exported_h, price_at)
        new_bat = (None if d.get('battery_pricing') == 'manual' else
                   battery_effect(produced_h, exported_h, charge_h, discharge_h, price_at))
        old_pln = d.get('self_consumed_savings_pln')
        old_bat = d.get('battery_arbitrage_savings_pln')
        old_bat_pricing = d.get('battery_pricing')

        changes: dict = {'sc_pricing': tag}
        if new_pln is not None:
            changes['self_consumed_savings_pln'] = new_pln
        changes = _without_tag_downgrade(changes, d.get('sc_pricing'))
        if (new_pln is None and tag != 'manual') or (new_bat is None and d.get('battery_pricing') != 'manual'):
            no_data.append(ym)
        if new_bat is not None:
            changes['battery_arbitrage_savings_pln'] = new_bat
            changes['battery_pricing'] = 'hourly'
        parts = battery_parts(produced_h, exported_h, charge_h, discharge_h, price_at)
        if parts is not None:
            changes.update(zip(BATTERY_PARTS_FIELDS, parts))
        d.update(changes)
        updates[(r.year, r.month)] = changes

        deltas = [x for x in (_delta(old_pln, d.get('self_consumed_savings_pln')),
                              _delta(old_bat, d.get('battery_arbitrage_savings_pln')))
                  if x is not None]
        months_out.append({'ym': ym, 'method': method, 'old_pln': old_pln,
                           'new_pln': d.get('self_consumed_savings_pln'),
                           'old_battery_pln': old_bat,
                           'new_battery_pln': d.get('battery_arbitrage_savings_pln'),
                           'old_battery_pricing': old_bat_pricing,
                           'new_battery_pricing': d.get('battery_pricing'),
                           'benefit_pln': battery_benefit(MonthlyRecord.from_dict(d)),
                           'delta_pln': round(sum(deltas), 2) if deltas else None,
                           'kwh': kwh, 'frozen': frozen})
        new_dicts.append(d)

    report = {
        'months': months_out,
        'unchanged': unchanged,
        'no_data': no_data,  # choć jedna z dwóch kwot bez wyceny godzinowej (brak danych lub ceny)
        'roi_before': _roi_headline(roi.calculate(records, **roi_kwargs)),
        'roi_after': _roi_headline(roi.calculate([MonthlyRecord.from_dict(d) for d in new_dicts], **roi_kwargs)),
        'total_delta_pln': round(sum(m['delta_pln'] or 0.0 for m in months_out), 2),
    }
    return report, updates


def simulate(records: list, reconciled_months: Optional[set] = None,
             fetch_hourly: Optional[FetchHourly] = None, price_at: Optional[PriceAt] = None,
             roi_kwargs: Optional[dict] = None) -> dict:
    """Tylko odczyt — nie dotyka historic.json."""
    report, _ = _build(records, reconciled_months or set(), fetch_hourly or _default_fetch_hourly,
                       price_at, roi_kwargs or {})
    return report


_SC_FIELDS = ('self_consumed_kwh', 'self_consumed_savings_pln', 'sc_pricing')
_BATTERY_FIELDS = ('battery_arbitrage_savings_pln', 'battery_pricing')


def _drop_stale(changes: dict, before: dict, now: dict) -> dict:
    """Bez pól, których podstawa zmieniła się w pliku w trakcie pobierania (faktura, ręczna korekta)."""
    for group in (_SC_FIELDS, _BATTERY_FIELDS):
        if any(before.get(f) != now.get(f) for f in group):
            changes = {k: v for k, v in changes.items() if k not in group}
    return changes


def _write_backup(path: Path) -> Path:
    """Kopia `<plik>.bak-<UTC z mikrosekundami>`; istniejącej kopii nigdy nie nadpisuje
    (tryb 'x', przy kolizji sufiks -1, -2, …)."""
    base = f"{path.name}.bak-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    content = path.read_text(encoding='utf-8')
    n = 0
    while True:
        target = path.with_name(base if n == 0 else f'{base}-{n}')
        try:
            with open(target, 'x', encoding='utf-8') as fh:
                fh.write(content)
            return target
        except FileExistsError:
            n += 1


def apply(path: Path = historic_store.DEFAULT_PATH, reconciled_months: Optional[set] = None,
          fetch_hourly: Optional[FetchHourly] = None, price_at: Optional[PriceAt] = None,
          roi_kwargs: Optional[dict] = None) -> dict:
    """Kopia `<plik>.bak-<UTC>` PRZED zapisem, potem zapis przeliczonych rekordów.
    Wynik jak simulate() + 'backup_path'. Idempotentny."""
    doc = historic_store._load_document(path)
    before = {(m.get('year'), m.get('month')): m for m in doc.get('months', [])}
    records = [MonthlyRecord.from_dict(m) for m in doc.get('months', [])]
    report, updates = _build(records, reconciled_months or set(),
                             fetch_hourly or _default_fetch_hourly, price_at, roi_kwargs or {})

    backup_path = None
    if path.exists():
        backup_path = _write_backup(path)

    # Pobieranie godzinowe jest wolne — przed zapisem czytamy dokument ponownie i nakładamy
    # tylko przeliczone pola, żeby nie nadpisać zmian zapisanych w międzyczasie (faktura, zamknięcie miesiąca).
    doc = historic_store._load_document(path)
    skipped: list = []
    saved_delta = 0.0
    for m in doc.get('months', []):
        key = (m.get('year'), m.get('month'))
        changes = updates.get(key, {})
        fresh = _drop_stale(changes, before.get(key, {}), m)
        if fresh != changes:
            skipped.append(f'{key[0]}-{key[1]:02d}')
        saved_delta += sum(_delta(m.get(f), fresh[f]) or 0.0 for f in
                           ('self_consumed_savings_pln', 'battery_arbitrage_savings_pln') if f in fresh)
        m.update(fresh)
    historic_store._save_document(doc, path)
    logger.info('sc_reprice applied: %d month(s), backup %s', len(report['months']), backup_path)
    if skipped:
        after = [MonthlyRecord.from_dict(m) for m in doc.get('months', [])]
        report['total_delta_pln'] = round(saved_delta, 2)
        report['roi_after'] = _roi_headline(roi.calculate(after, **(roi_kwargs or {})))
        logger.warning('sc_reprice: rekord zmienił się w trakcie przeliczania, pominięto: %s', ', '.join(skipped))
    report['skipped_changed'] = skipped
    report['backup_path'] = str(backup_path) if backup_path else None
    return report
