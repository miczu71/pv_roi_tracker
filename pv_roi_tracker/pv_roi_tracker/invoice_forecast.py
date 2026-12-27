"""Prognoza kwoty do zapłaty następnej faktury — czysta logika, bez I/O.

Kwota = koszt energii (z ceny ostatniej faktury) − depozyt + dystrybucja + opłaty stałe (brutto zł).
Czego nie da się policzyć, to None, nigdy 0.
"""
from __future__ import annotations

import calendar
import logging
from datetime import date
from typing import Optional

from . import tariff_catalog as tc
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
