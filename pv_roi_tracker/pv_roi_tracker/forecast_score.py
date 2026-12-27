"""Ocena zapisanych prognoz względem faktur — czysta logika, bez I/O."""
from __future__ import annotations

import calendar
from datetime import date
from typing import Optional

from . import invoice_store
from .invoice_forecast import month_actual

_MIN_AMOUNT_FOR_PCT = 20.0      # poniżej tej kwoty procent trafności nic nie mówi
_CHECKPOINT_DAYS = (5, 10, 15, 20, 25)
_MONTH_NAMES = ('styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień',
                'wrzesień', 'październik', 'listopad', 'grudzień')


def _sub(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else round(a - b, 2)


def _issued(stored: dict, ym: str, issue_dates: dict) -> Optional[date]:
    """Najwcześniejsza znana data wystawienia faktur rozliczeniowych miesiąca."""
    keys = invoice_store.part_keys(stored, ym) + [ym]
    known = [issue_dates.get(stored[k].get('invoice_number')) for k in keys]
    return min((d for d in known if d), default=None)


def _pick(days: dict, ym: str, issued: Optional[date]) -> Optional[dict]:
    """Prognoza z ostatniego dnia miesiąca, a gdy jej nie ma — pierwsza późniejsza
    sprzed wystawienia faktury."""
    year, month = int(ym[:4]), int(ym[5:7])
    last = date(year, month, calendar.monthrange(year, month)[1]).isoformat()
    if last in days:
        return days[last]
    for day in sorted(days):
        if day > last and (issued is None or day < issued.isoformat()):
            return days[day]
    return None


def _parts(forecast: dict, actual: dict, diff: float) -> dict:
    """Różnica rozbita na przyczyny (dodatnia = prognoza za wysoka). Części, których nie da się
    policzyć, są None; `other` domyka sumę do `diff`."""
    kwh_f, kwh_a = forecast.get('kwh'), actual.get('kwh')
    energy_f, energy_a = forecast.get('energy'), actual.get('energy')
    dist_f, dist_a = forecast.get('distribution'), actual.get('distribution')

    consumption = price = None
    distribution = _sub(dist_f, dist_a)
    if None not in (kwh_f, kwh_a, energy_f, energy_a) and kwh_f and kwh_a:
        price_a = energy_a / kwh_a
        unit_dist = dist_a / kwh_a if dist_a is not None else 0.0
        consumption = round((kwh_f - kwh_a) * (price_a + unit_dist), 2)
        price = round(energy_f - kwh_f * price_a, 2)
        if dist_f is not None and dist_a is not None:
            distribution = round(dist_f - kwh_f * unit_dist, 2)

    used = _sub(forecast.get('deposit_used'), actual.get('deposit_used'))
    parts = {'consumption': consumption, 'price': price, 'distribution': distribution,
             'fixed': _sub(forecast.get('fixed'), actual.get('fixed')),
             'deposit': None if used is None else round(0.0 - used, 2)}
    parts['other'] = round(diff - sum(v for v in parts.values() if v is not None), 2)
    return parts


def _compare(forecast: dict, actual: dict) -> dict:
    """Błąd jednej prognozy: różnica, trafność i przyczyny."""
    amount = actual.get('amount_due')
    diff = _sub(forecast.get('amount_due'), amount)
    if diff is None:
        return {'diff': None, 'accuracy': None, 'parts': None, 'main_cause': None}
    accuracy = (round(max(0.0, 1 - abs(diff) / amount), 4)
                if amount >= _MIN_AMOUNT_FOR_PCT else None)
    parts = _parts(forecast, actual, diff)
    known = {k: v for k, v in parts.items() if v}
    return {'diff': diff, 'accuracy': accuracy, 'parts': parts,
            'main_cause': max(known, key=lambda k: abs(known[k])) if known else None}


def _mean(values: list, ndigits: int) -> Optional[float]:
    return round(sum(values) / len(values), ndigits) if values else None


def _zl(value: float) -> str:
    return ('−' if value < 0 else '') + f'{abs(value):.2f}'.replace('.', ',') + ' zł'


def notifications(months: list, sent: set) -> list:
    """[(miesiąc, treść)] dla ocenionych, jeszcze niewysłanych miesięcy, najstarszy pierwszy.
    Miesiące odtworzone pomijane: ich faktury były znane przed tą funkcją."""
    out = []
    for m in sorted(months, key=lambda m: m['ym']):
        if m['diff'] is None or m['reconstructed'] or m['ym'] in sent:
            continue
        verdict = (f"różnica {_zl(m['diff'])}" if m['accuracy'] is None
                   else f"trafność {m['accuracy'] * 100:.0f}%")
        out.append((m['ym'],
                    f"Faktura za {_MONTH_NAMES[int(m['ym'][5:7]) - 1]}: "
                    f"{_zl(m['actual']['amount_due'])}, "
                    f"prognoza {_zl(m['forecast']['amount_due'])}, {verdict}"))
    return out


def score(history: dict, stored: dict, vat: float, issue_dates: Optional[dict] = None) -> dict:
    """Ocena każdego miesiąca, który ma zapisane prognozy i fakturę. Najnowszy pierwszy."""
    months = []
    for ym in sorted(history, reverse=True):
        actual = month_actual(stored, ym, vat)
        if actual is None:
            continue
        days = history[ym]
        forecast = _pick(days, ym, _issued(stored, ym, issue_dates or {}))
        checkpoints = []
        for day in _CHECKPOINT_DAYS:
            item = days.get(f'{ym}-{day:02d}')
            if item:
                checkpoints.append({'day': day, 'forecast': item, **_compare(item, actual)})
        months.append({
            'ym': ym,
            'actual': actual,
            'forecast': forecast,
            'forecast_date': forecast['date'] if forecast else None,
            'late': bool(forecast) and forecast['date'][:7] != ym,
            'reconstructed': bool(forecast) and forecast['reconstructed'],
            **_compare(forecast or {}, actual),
            'checkpoints': checkpoints,
            'corrections': len(invoice_store.corrections_for(stored, ym)),
        })
    scored = [m for m in months if m['diff'] is not None]
    return {'months': months, 'summary': {
        'count': len(scored),
        'mean_abs_error': _mean([abs(m['diff']) for m in scored], 2),
        'mean_accuracy': _mean([m['accuracy'] for m in scored if m['accuracy'] is not None], 4),
        'mean_diff': _mean([m['diff'] for m in scored], 2),
    }}
