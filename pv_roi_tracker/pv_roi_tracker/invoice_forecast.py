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


def _distribution(module: TariffModule, day: date, tariff: str, kwh: float, record) -> Optional[float]:
    """Dystrybucja zmienna brutto. Bez akcyzy: zawiera ją już cena energii z faktury."""
    period = module.period_on(day)
    split = _zone_kwh(record, period['dist_var_net'].get(tariff) or {}, kwh)
    if split is None:
        return None
    excise = tc._scalar(period, 'excise_net')
    net = 0.0
    for zone, k in split.items():
        r = tc.rates_per_kwh(tariff, period, zone)
        net += k * (r['dist'] + r['fees'] - excise)
    return round(net * module.vat, 2)


def _fixed(module: TariffModule, day: date, tariff: str) -> float:
    """Opłaty stałe brutto bez handlowej (ta siedzi w cenie energii z faktury)."""
    fees = module.fixed(day, tariff)
    return round(sum(v for k, v in fees.items() if k != 'sales_fee') * module.vat, 2)


def forecast_amount(next_invoice: dict, basis_record, module: TariffModule) -> dict:
    """`{'distribution_proj', 'fixed_proj', 'amount_due_proj'}` dla `DepositResult.next_invoice`."""
    distribution = fixed = amount = None
    try:
        y, m = (int(p) for p in next_invoice['billing_ym'].split('-'))
        day = date(y, m, calendar.monthrange(y, m)[1])
        tariff = module.tariff_on(day)
        fixed = _fixed(module, day, tariff)
        kwh = next_invoice.get('kwh')
        if kwh is not None:
            distribution = _distribution(module, day, tariff, kwh, basis_record)
    except (LookupError, ValueError):
        logger.warning('Prognoza faktury: brak stawek dla %s', next_invoice.get('billing_ym'),
                       exc_info=True)

    cost, used = next_invoice.get('energy_cost_proj'), next_invoice.get('used')
    if None not in (cost, used, distribution, fixed):
        amount = round(max(cost - used + distribution + fixed, 0.0), 2)
    return {'distribution_proj': distribution, 'fixed_proj': fixed, 'amount_due_proj': amount}
