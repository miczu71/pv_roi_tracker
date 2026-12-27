"""Metody prognozy faktury, ich ocena i wybór — czysta logika, bez I/O.

Metodę zużycia (osobno dla czterech części miesiąca) i ceny energii ocenia się na zafakturowanych
miesiącach, licząc każdą tylko z danych znanych w dniu prognozy. Wybór to odtworzenie reguły
przełączenia miesiąc po miesiącu, więc nie wymaga zapisanego stanu i nie skacze.
"""
from __future__ import annotations

import calendar
import logging
from datetime import date, datetime, timedelta
from statistics import fmean
from typing import Optional

from dateutil.relativedelta import relativedelta

from . import deposit, invoice_store
from . import tariff_catalog as tc
from .forecast_history import DEFAULT_METHODS
from .invoice_forecast import _zone_kwh, month_actual
from .models import MonthlyRecord

logger = logging.getLogger(__name__)

KWH_METHODS = ('tempo', 'shape', 'week')
PRICE_METHODS = ('last_invoice', 'tariff', 'avg3')
METHOD_NAMES = {'tempo': 'dzisiejsze tempo', 'shape': 'kształt z zeszłego roku',
                'week': 'tempo z ostatnich 7 dni', 'last_invoice': 'cena z ostatniej faktury',
                'tariff': 'cennik na dany miesiąc', 'avg3': 'średnia z 3 ostatnich faktur'}
# (nazwa, ostatni dzień, dni oceny, opis)
_BUCKETS = (('1-7', 7, (5,), 'Na początku miesiąca (dni 1–7)'),
            ('8-17', 17, (10, 15), 'W połowie miesiąca (dni 8–17)'),
            ('18-23', 23, (20,), 'W dniach 18–23'),
            ('24+', 31, (25,), 'Pod koniec miesiąca (od 24. dnia)'))
BUCKET_NAMES = tuple(b[0] for b in _BUCKETS)

_MIN_MONTHS = 6         # tyle wspólnych miesięcy, zanim cokolwiek się przełączy
_MAX_ERROR_RATIO = 0.9  # średni błąd mniejszy o co najmniej 10%
_MIN_WIN_SHARE = 0.6
_LEVEL_DAYS = 30        # z tylu dni porównanie poziomu zużycia rok do roku


def bucket(day: int) -> str:
    return next(name for name, last, _days, _label in _BUCKETS if day <= last)


# ── dane licznikowe ──────────────────────────────────────────────────────────

def daily_totals(hourly: dict) -> dict:
    """{'YYYY-MM-DDTHH': (eksport, import)} → {'YYYY-MM-DD': [(godzina, eksport, import), …]}"""
    days: dict = {}
    for hour, (export, imported) in hourly.items():
        days.setdefault(hour[:10], []).append((hour, export, imported))
    return days


def meter(days: dict, module, year: int, month: int, last_day: int) -> dict:
    """Pola licznikowe miesiąca do `last_day`; bez kompletu dni wszystkie None."""
    fields = dict.fromkeys(('purchased_kwh', 'purchased_kwh_peak', 'purchased_kwh_offpeak',
                            'purchased_kwh_zones', 'exported_kwh'))
    dates = [date(year, month, d) for d in range(1, last_day + 1)]
    if any(d.isoformat() not in days for d in dates):
        return fields
    rows = [row for d in dates for row in days[d.isoformat()]]
    fields['purchased_kwh'] = round(sum(r[2] for r in rows), 3)
    fields['exported_kwh'] = round(sum(r[1] for r in rows), 3)
    try:
        end = dates[-1]
        tariff = module.tariff_on(end)
        zones = {z: 0.0 for z in module.period_on(end)['dist_var_net'].get(tariff) or {}}
        if set(zones) != {'all'}:
            for hour, _export, imported in rows:
                zone = module.zone_at(datetime.strptime(hour, '%Y-%m-%dT%H'), tariff)
                zones[zone] = zones.get(zone, 0.0) + imported
            fields['purchased_kwh_zones'] = zones
            fields['purchased_kwh_peak'] = zones.get('peak')
            fields['purchased_kwh_offpeak'] = zones.get('offpeak')
    except (LookupError, ValueError):
        logger.warning('Prognoza z licznika: brak stref dla %d-%02d', year, month, exc_info=True)
    return fields


def _sum(days: dict, wanted: list) -> Optional[float]:
    """Import z podanych dni; None, gdy któregoś brakuje."""
    keys = [d.isoformat() for d in wanted]
    if any(k not in days for k in keys):
        return None
    return sum(row[2] for k in keys for row in days[k])


# ── metody ───────────────────────────────────────────────────────────────────

def kwh_projections(days: dict, day: date, kwh_to_date: float,
                    today_left: float = 0.0) -> dict:
    """{metoda: zużycie całego miesiąca dnia `day`}; brak danych → None.
    `today_left` to część dnia `day`, której `kwh_to_date` jeszcze nie obejmuje."""
    dim = calendar.monthrange(day.year, day.month)[1]
    left = dim - day.day
    ahead = left + today_left
    if not ahead:
        return dict.fromkeys(KWH_METHODS, kwh_to_date)
    out = {'tempo': kwh_to_date / day.day * dim, 'shape': None, 'week': None}

    week = _sum(days, [day - timedelta(i) for i in range(1, 8)])
    if week is not None:
        out['week'] = kwh_to_date + week / 7 * ahead

    # kształt: reszta tego miesiąca sprzed roku, w skali ostatnich 30 dni rok do roku
    recent = [day - timedelta(i) for i in range(1, _LEVEL_DAYS + 1)]
    now, then = _sum(days, recent), _sum(days, [d - relativedelta(years=1) for d in recent])
    ly_dim = calendar.monthrange(day.year - 1, day.month)[1]
    rest = _sum(days, [date(day.year - 1, day.month, d)
                       for d in range(min(day.day, ly_dim - 1) + 1, ly_dim + 1)])
    if now is not None and then and rest is not None:
        rest_per_day = rest / (ly_dim - min(day.day, ly_dim - 1))
        out['shape'] = kwh_to_date + rest_per_day * ahead * now / then
    return out


def tariff_price(module, billing_ym: str, record, kwh: Optional[float]) -> Optional[float]:
    """Cena energii brutto zł/kWh z cennika na miesiąc: strefy jak w `record`, z akcyzą
    i opłatą handlową (jak „Energia” na fakturze)."""
    if not kwh or kwh <= 0:
        return None
    try:
        y, m = int(billing_ym[:4]), int(billing_ym[5:7])
        end = date(y, m, calendar.monthrange(y, m)[1])
        tariff = module.tariff_on(end)
        period = module.period_on(end)
        split = _zone_kwh(record, period['dist_var_net'].get(tariff) or {}, kwh)
        if not split:
            return None
        excise = tc._scalar(period, 'excise_net')
        net = sum(k * (tc.rates_per_kwh(tariff, period, z)['energy'] + excise)
                  for z, k in split.items())
        net += module.fixed(end, tariff).get('sales_fee') or 0.0
        return net * module.vat / kwh
    except (LookupError, ValueError):
        logger.warning('Cena z cennika niedostępna dla %s', billing_ym, exc_info=True)
        return None


def price_candidates(stored: dict, billing_ym: str, module, record, kwh: Optional[float]) -> dict:
    """{metoda: cena zł/kWh} dla `billing_ym`, tylko z faktur za wcześniejsze miesiące."""
    before = {k: v for k, v in invoice_store.filter_real(stored).items() if k[:7] < billing_ym}
    last = avg3 = None
    settlements = deposit._settlement_list(invoice_store.effective_by_month(before))
    if settlements:
        last = deposit.invoice_price(settlements[-1][1])
    months = sorted(invoice_store.filter_billing(before))[-3:]
    if len(months) == 3:
        actual = [month_actual(before, ym, module.vat) for ym in months]
        if all(a and a['energy'] is not None and a['kwh'] for a in actual):
            avg3 = sum(a['energy'] for a in actual) / sum(a['kwh'] for a in actual)
    return {'last_invoice': last, 'tariff': tariff_price(module, billing_ym, record, kwh),
            'avg3': avg3}


# ── ocena i wybór ────────────────────────────────────────────────────────────

def _actuals(stored: dict, vat: float) -> dict:
    months = invoice_store.filter_billing(invoice_store.filter_real(stored))
    return {ym: month_actual(stored, ym, vat) for ym in sorted(months)}


def kwh_errors(actuals: dict, days: dict) -> dict:
    """{część miesiąca: {miesiąc: {metoda: średni błąd kWh z dni oceny}}}"""
    out: dict = {name: {} for name in BUCKET_NAMES}
    for ym, actual in actuals.items():
        if not actual or actual.get('kwh') is None:
            continue
        year, month = int(ym[:4]), int(ym[5:7])
        for name, _last, checkpoints, _label in _BUCKETS:
            errors: dict = {}
            for d in checkpoints:
                day = date(year, month, d)
                to_date = _sum(days, [date(year, month, i) for i in range(1, d + 1)])
                if to_date is None:
                    continue
                for method, value in kwh_projections(days, day, to_date).items():
                    if value is not None:
                        errors.setdefault(method, []).append(abs(value - actual['kwh']))
            if errors:
                out[name][ym] = {m: sum(v) / len(v) for m, v in errors.items()}
    return out


def price_errors(stored: dict, actuals: dict, days: dict, module) -> dict:
    """{miesiąc: {metoda: błąd ceny w złotych przy faktycznym zużyciu}}"""
    out: dict = {}
    for ym, actual in actuals.items():
        if not actual or actual.get('price_per_kwh') is None:
            continue
        year, month = int(ym[:4]), int(ym[5:7])
        fields = meter(days, module, year, month, calendar.monthrange(year, month)[1])
        record = MonthlyRecord(year=year, month=month, **fields)
        prices = price_candidates(stored, ym, module, record, fields['purchased_kwh'])
        errors = {m: abs(p - actual['price_per_kwh']) * actual['kwh']
                  for m, p in prices.items() if p is not None}
        if errors:
            out[ym] = errors
    return out


def choose(errors: dict, default: str) -> tuple[str, list]:
    """(metoda, zmiany). Po każdym miesiącu rywal zastępuje obecną metodę, gdy we wspólnych
    miesiącach (co najmniej 6) ma błąd mniejszy o ≥10% i wygrywa w ≥60% z nich."""
    current, switches, seen = default, [], []
    for ym in sorted(errors):
        seen.append(errors[ym])
        best = None
        for method in sorted({m for e in seen for m in e} - {current}):
            common = [e for e in seen if method in e and current in e]
            if len(common) < _MIN_MONTHS:
                continue
            old, new = fmean([e[current] for e in common]), fmean([e[method] for e in common])
            wins = sum(e[method] < e[current] for e in common) / len(common)
            if (new < old and new <= old * _MAX_ERROR_RATIO and wins >= _MIN_WIN_SHARE
                    and (best is None or new < best['error_to'])):
                best = {'ym': ym, 'from': current, 'to': method, 'months': len(common),
                        'error_from': round(old, 2), 'error_to': round(new, 2)}
        if best:
            current = best['to']
            switches.append(best)
    return current, switches


def _slot(errors: dict, default: str, mode: str) -> tuple[dict, list]:
    auto, switches = choose(errors, default)
    methods = {m for e in errors.values() for m in e}
    common = [e for e in errors.values() if set(e) == methods]
    means = {m: round(fmean([e[m] for e in common]), 2) for m in sorted(methods)} if common else {}
    return ({'selected': default if mode == 'fixed' else auto, 'auto': auto,
             'since': switches[-1]['ym'] if switches else None,
             'errors': means, 'months': len(common)}, switches)


def _conclusion(label: str, slot: dict, unit: str, digits: int = 0) -> Optional[str]:
    if not slot['errors']:
        return None
    ranked = sorted(slot['errors'].items(), key=lambda kv: kv[1])
    parts = [f'{METHOD_NAMES[m]} o {v:.{digits}f} {unit}'.replace('.', ',') for m, v in ranked]
    return f"{label} średni błąd ({slot['months']} mies.): {', '.join(parts)}."


def evaluate(stored: dict, days: dict, module, mode: str) -> dict:
    """Błędy metod, wybór dla każdej części miesiąca i ceny, zdania z wnioskami, historia zmian."""
    actuals = _actuals(stored, module.vat)
    report: dict = {'mode': mode, 'kwh': {}, 'names': METHOD_NAMES,
                    'bucket_labels': {name: label for name, _l, _c, label in _BUCKETS}}
    history, conclusions = [], []
    by_bucket = kwh_errors(actuals, days)
    for name, _last, _checkpoints, label in _BUCKETS:
        slot, switches = _slot(by_bucket[name], DEFAULT_METHODS['kwh'], mode)
        report['kwh'][name] = slot
        history += [{'slot': 'kwh', 'bucket': name, **s} for s in switches]
        conclusions.append(_conclusion(f'{label}: zużycie —', slot, 'kWh'))
    slot, switches = _slot(price_errors(stored, actuals, days, module),
                           DEFAULT_METHODS['price'], mode)
    report['price'] = slot
    history += [{'slot': 'price', 'bucket': None, **s} for s in switches]
    conclusions.append(_conclusion('Cena energii —', slot, 'zł na fakturze', 2))
    report['history'] = sorted(history, key=lambda h: h['ym'])
    report['conclusions'] = [c for c in conclusions if c]
    return report


# ── zastosowanie do prognozy ─────────────────────────────────────────────────

def alternatives(next_invoice: dict, day: date, days: dict, stored: dict, module,
                 record, today_left: float = 0.0) -> dict:
    """Wyniki wszystkich metod dla prognozy z dnia `day`. Zużycie tylko dla bieżącego miesiąca
    liczonego z tempa (zamknięty ma licznik)."""
    billing = next_invoice['billing_ym']
    kwh: dict = {}
    to_date = next_invoice.get('kwh_to_date')
    if next_invoice.get('days') and billing == f'{day:%Y-%m}' and to_date is not None:
        kwh = kwh_projections(days, day, to_date, today_left)
    prices = price_candidates(stored, billing, module, record, next_invoice.get('kwh'))
    return {'kwh': {m: None if v is None else round(v, 2) for m, v in kwh.items()},
            'price': {m: None if v is None else round(v, 4) for m, v in prices.items()}}


def overrides(next_invoice: dict, day: date, selection: dict, days: dict, stored: dict,
              module, record, today_left: float = 0.0) -> tuple[dict, dict]:
    """(argumenty dla `deposit.calculate`, pola do `next_invoice`). Wybrana metoda bez danych
    ustępuje dzisiejszej i trafia do `method_fallback`."""
    values = alternatives(next_invoice, day, days, stored, module, record, today_left)
    wanted = {'kwh': selection['kwh'][bucket(day.day)]['selected'],
              'price': selection['price']['selected']}
    used, fallback, kwargs = dict(DEFAULT_METHODS), [], {}
    for slot, argument in (('kwh', 'kwh_projection'), ('price', 'price_override')):
        method = wanted[slot]
        if method == DEFAULT_METHODS[slot] or not values[slot]:
            continue
        if values[slot].get(method) is None:
            fallback.append(slot)
            continue
        used[slot] = method
        kwargs[argument] = values[slot][method]
    if used['price'] == 'tariff' and 'kwh_projection' in kwargs:
        # opłata handlowa rozkłada się na to zużycie, które faktycznie pójdzie do wyliczenia
        price = tariff_price(module, next_invoice['billing_ym'], record, kwargs['kwh_projection'])
        kwargs['price_override'] = round(price, 4)
    return kwargs, {'methods': used, 'method_fallback': fallback, 'alternatives': values}
