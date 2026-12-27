"""Prognoza kwoty do zapłaty następnej faktury — czysta logika, bez I/O.

Kwota = koszt energii (z ceny ostatniej faktury) − depozyt + dystrybucja + opłaty stałe (brutto zł).
Czego nie da się policzyć, to None, nigdy 0.
"""
from __future__ import annotations

import calendar
import logging
from datetime import date
from typing import Optional

from . import invoice_store
from . import tariff_catalog as tc
from .invoice_components import _COST_COMPONENTS, _pick_amount
from .models import scale_zones
from .tariff_module import TariffModule

logger = logging.getLogger(__name__)


def _zone_kwh(record, zones: dict, kwh: float) -> Optional[dict]:
    """`{strefa: kWh}` dla stref taryfy dnia, przeskalowane do `kwh`; bez pełnego podziału → None.
    Komplet stref jest wymagany: `scale_zones` pomija braki i przerzuciłby ich kWh na resztę."""
    if set(zones) == {'all'}:
        return {'all': kwh}
    if record is None:
        return None
    known = {z: k for z, k in (record.purchased_kwh_zones or {}).items() if z in zones}
    if set(known) != set(zones) or None in known.values():
        known = {'peak': record.purchased_kwh_peak, 'offpeak': record.purchased_kwh_offpeak}
        if set(known) != set(zones) or None in known.values():
            return None
    return scale_zones(known, kwh)


def _distribution(module: TariffModule, day: date, tariff: str, kwh: float,
                  record) -> tuple[Optional[float], Optional[list]]:
    """Dystrybucja zmienna brutto: suma i pozycje per strefa. Bez akcyzy: zawiera ją już cena energii."""
    period = module.period_on(day)
    split = _zone_kwh(record, period['dist_var_net'].get(tariff) or {}, kwh)
    if split is None:
        return None, None
    excise = tc._scalar(period, 'excise_net')
    net, items = 0.0, []
    for zone, k in split.items():
        r = tc.rates_per_kwh(tariff, period, zone)
        rate = r['dist'] + r['fees'] - excise
        net += k * rate
        items.append({'zone': zone, 'kwh': round(k, 2), 'rate': round(rate * module.vat, 4),
                      'amount': round(k * rate * module.vat, 2)})
    return round(net * module.vat, 2), items


def _fixed(module: TariffModule, day: date, tariff: str) -> tuple[float, list]:
    """Opłaty stałe brutto bez handlowej (ta siedzi w cenie energii z faktury): suma i pozycje."""
    fees = {k: v for k, v in module.fixed(day, tariff).items() if k != 'sales_fee'}
    items = [{'name': k, 'amount': round(v * module.vat, 2)} for k, v in fees.items() if v]
    return round(sum(fees.values()) * module.vat, 2), items


def basis_record(records: list, next_invoice: dict):
    """Rekord miesiąca, z którego wzięto zużycie prognozy (`basis_ym`), albo None."""
    return next((r for r in records
                 if f'{r.year}-{r.month:02d}' == next_invoice.get('basis_ym')), None)


def forecast_amount(next_invoice: dict, basis_record, module: TariffModule) -> dict:
    """Pola prognozy (sumy i pozycje `*_items`) dla `DepositResult.next_invoice`."""
    distribution = fixed = amount = distribution_items = fixed_items = None
    try:
        y, m = (int(p) for p in next_invoice['billing_ym'].split('-'))
        day = date(y, m, calendar.monthrange(y, m)[1])
        tariff = module.tariff_on(day)
        fixed, fixed_items = _fixed(module, day, tariff)
        kwh = next_invoice.get('kwh')
        if kwh is not None:
            distribution, distribution_items = _distribution(module, day, tariff, kwh, basis_record)
    except (LookupError, ValueError):
        logger.warning('Prognoza faktury: brak stawek dla %s', next_invoice.get('billing_ym'),
                       exc_info=True)

    cost, used = next_invoice.get('energy_cost_proj'), next_invoice.get('used')
    if None not in (cost, used, distribution, fixed):
        amount = round(max(cost - used + distribution + fixed, 0.0), 2)
    return {'distribution_proj': distribution, 'fixed_proj': fixed, 'amount_due_proj': amount,
            'distribution_items': distribution_items, 'fixed_items': fixed_items}


# nazwa opłaty w cenniku → składnik faktury (`invoice_components._COST_COMPONENTS`)
_FIXED_ON_INVOICE = {'capacity': 'mocowa', 'subscription_dist': 'abonament',
                     'network': 'staly_sieciowy', 'transitional': 'przejsciowa'}
_DIST_FEES = ('jakosciowa', 'oze', 'kogeneracja')
# strefa w cenniku → przyrostek pól faktury
_ZONE_ON_INVOICE = {'peak': 'peak', 'offpeak': 'offpeak', 'morning_peak': 'morning',
                    'evening_peak': 'evening', 'other': 'other'}


def _component(record: dict, key: str) -> Optional[float]:
    amount_field, fallback = next((f, fb) for k, _label, f, fb in _COST_COMPONENTS if k == key)
    return _pick_amount(record, amount_field, fallback)[0]


def _total(values: list) -> Optional[float]:
    """Suma, a gdy czegokolwiek brakuje — None (suma częściowa udawałaby całość)."""
    return None if None in values else round(sum(values), 2)


def _dist_net(record: dict) -> Optional[float]:
    variable = _component(record, 'dist_var')
    if variable is None:
        return None
    return variable + sum(_component(record, k) or 0.0 for k in _DIST_FEES)


def _fixed_items(records: list, vat: float) -> list:
    items = []
    for name, key in _FIXED_ON_INVOICE.items():
        values = [v for v in (_component(r, key) for r in records) if v is not None]
        if any(values):
            items.append({'name': name, 'amount': round(sum(values) * vat, 2)})
    return items


def _zone_items(records: list, vat: float) -> Optional[list]:
    """Dystrybucja per strefa; tylko gdy wszystkie faktury są w jednej taryfie i mają stawki."""
    if len({r.get('tariff') for r in records}) != 1:
        return None
    totals: dict = {}
    for r in records:
        fees = sum(r.get(f'dist_{k}_net') or 0.0 for k in _DIST_FEES)
        for zone, suffix in _ZONE_ON_INVOICE.items():
            k, rate = r.get(f'imported_kwh_{suffix}'), r.get(f'dist_var_{suffix}_net')
            if k is None:
                continue
            if rate is None:
                return None
            got_kwh, got = totals.get(zone, (0.0, 0.0))
            totals[zone] = (got_kwh + k, got + k * (rate + fees) * vat)
    return [{'zone': z, 'kwh': round(k, 2), 'amount': round(a, 2)}
            for z, (k, a) in totals.items()] or None


def month_actual(stored: dict, ym: str, vat: float) -> Optional[dict]:
    """Faktury rozliczeniowe miesiąca (główna i części), brutto. Korekty pomijane: dotyczą rzeczy
    nieznanych w dniu prognozy. `other` = to, czego składniki nie tłumaczą w kwocie do zapłaty."""
    billing = invoice_store.filter_billing(invoice_store.filter_real(stored))
    if ym not in billing:
        return None
    records = [stored[k] for k in invoice_store.part_keys(stored, ym)] + [billing[ym]]

    energy = _total([r.get('energy_sale_gross_pln') for r in records])
    kwh = _total([r.get('imported_kwh') for r in records])
    deposit = _total([r.get('deposit_used_pln') for r in records])
    amount = _total([r.get('amount_due_pln') for r in records])
    dist_net = _total([_dist_net(r) for r in records])
    distribution = None if dist_net is None else round(dist_net * vat, 2)
    fixed_items = _fixed_items(records, vat)
    fixed = round(sum(i['amount'] for i in fixed_items), 2) if fixed_items else None
    other = None
    if None not in (energy, deposit, amount, distribution, fixed):
        other = round(amount - (energy - deposit + distribution + fixed), 2)
    return {
        'ym': ym,
        'tariff': ' + '.join(sorted({r.get('tariff') or '?' for r in records})),
        'invoices': len(records),
        'kwh': kwh,
        'price_per_kwh': round(energy / kwh, 4) if energy is not None and kwh else None,
        'energy': energy,
        'distribution': distribution,
        'distribution_items': _zone_items(records, vat),
        'fixed': fixed,
        'fixed_items': fixed_items or None,
        'deposit_used': deposit,
        'amount_due': amount,
        'other': other,
    }


def year_ago(stored: dict, billing_ym: Optional[str], vat: float) -> Optional[dict]:
    """Faktury za ten sam miesiąc rok wcześniej."""
    if not billing_ym:
        return None
    return month_actual(stored, f'{int(billing_ym[:4]) - 1}{billing_ym[4:]}', vat)
