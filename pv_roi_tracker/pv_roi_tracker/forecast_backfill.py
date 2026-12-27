"""Odtworzenie prognoz faktury z przeszłych dni — czysta logika, bez I/O.

Każdy dzień D liczy ten sam `deposit.calculate` i `forecast_amount` co panel, na danych przyciętych
do D: faktury wystawione do D, zużycie z licznika do D, RCEm już opublikowana. Cennik i historia
taryf są dzisiejsze.
"""
from __future__ import annotations

import calendar
import logging
from dataclasses import replace
from datetime import date
from typing import Optional

from dateutil.relativedelta import relativedelta

from . import deposit, forecast_history, invoice_forecast, invoice_store
from .forecast_methods import alternatives, daily_totals, meter
from .models import MonthlyRecord

logger = logging.getLogger(__name__)

VERSION = 1
START_YM = '2025-02'
_DAYS = (5, 10, 15, 20, 25)
_RCEM_DAY = 11          # RCEm miesiąca M ukazuje się ok. 11. dnia M+1


def _cut_days(today: date):
    month = date(int(START_YM[:4]), int(START_YM[5:]), 1)
    while month <= today:
        for day in _DAYS + (calendar.monthrange(month.year, month.month)[1],):
            if month.replace(day=day) <= today:
                yield month.replace(day=day)
        month += relativedelta(months=1)


def _issued(key: str, inv: dict, issue_dates: dict) -> Optional[date]:
    known = issue_dates.get(inv.get('invoice_number'))
    if known:
        return known
    if '~kor~' in key or '~nota~' in key:
        return None     # korekta bez daty: nie wiadomo, kiedy przyszła
    return deposit._issue_date(key[:7], inv, {})


def _records_at(day: date, records: list, billed: dict, days: dict, module) -> list:
    """Rekordy miesięczne takie, jakie były znane w dniu `day`."""
    out, current_seen = [], False
    for r in records:
        first = date(r.year, r.month, 1)
        if deposit._ym_str(first) > deposit._ym_str(day):
            continue
        current = deposit._ym_str(first) == deposit._ym_str(day)
        current_seen |= current
        changes: dict = {}
        if current:
            changes = {**meter(days, module, r.year, r.month, day.day),
                       'feedin_price_pln_kwh': None, 'feedin_revenue_pln': None}
        else:
            # zużycie w historii bywa nadpisane z faktury, której jeszcze nie było
            if deposit._ym_str(first) not in billed:
                changes = meter(days, module, r.year, r.month,
                                calendar.monthrange(r.year, r.month)[1])
                del changes['exported_kwh']
            if day < (first + relativedelta(months=1)).replace(day=_RCEM_DAY):
                changes.update(feedin_price_pln_kwh=None, feedin_revenue_pln=None)
        out.append(replace(r, **changes))
    if not current_seen:
        out.append(MonthlyRecord(year=day.year, month=day.month,
                                 **meter(days, module, day.year, day.month, day.day)))
    return out


def _forecast_at(day: date, records: list, stored: dict, days: dict, module,
                 issue_dates: dict) -> Optional[dict]:
    """`next_invoice` z prognozą kwoty, jak w panelu w dniu `day`."""
    known = {}
    for key, inv in invoice_store.filter_real(stored).items():
        issued = _issued(key, inv, issue_dates)
        if issued and issued <= day:
            known[key] = inv
    effective = invoice_store.effective_by_month(known)
    cut = _records_at(day, records, effective, days, module)
    next_invoice = deposit.calculate(
        cut, effective, today=day,
        issue_dates={n: d for n, d in issue_dates.items() if d <= day}).next_invoice
    if not next_invoice:
        return None
    basis = invoice_forecast.basis_record(cut, next_invoice)
    next_invoice.update(invoice_forecast.forecast_amount(next_invoice, basis, module))
    cut_days = {k: v for k, v in days.items() if k <= day.isoformat()}
    next_invoice['alternatives'] = alternatives(next_invoice, day, cut_days, known, module, basis)
    return next_invoice


def reconstruct(records: list, stored: dict, hourly: dict, module, issue_dates: Optional[dict],
                today: date) -> tuple[list, dict, int]:
    """(wpisy, {miesiąc bez prognozy: powód}, liczba dni zakończonych błędem).

    `hourly` to `{'YYYY-MM-DDTHH': (eksport, import)}`."""
    days = daily_totals(hourly)
    issue_dates = issue_dates or {}
    wanted = {ym for ym in invoice_store.filter_billing(invoice_store.filter_real(stored))
              if ym >= START_YM}
    entries, errors = [], 0
    for day in _cut_days(today):
        try:
            next_invoice = _forecast_at(day, records, stored, days, module, issue_dates)
        except Exception:
            errors += 1
            logger.warning('Odtwarzanie prognoz: dzień %s nie dał się policzyć', day, exc_info=True)
            continue
        if not next_invoice or next_invoice.get('billing_ym') not in wanted:
            continue
        # zamknięty miesiąc bez kompletu licznika liczyłby się z tempa następnego
        billing = next_invoice['billing_ym']
        if billing < deposit._ym_str(day) and next_invoice.get('basis_ym') != billing:
            continue
        item = forecast_history.entry(next_invoice, day, reconstructed=True)
        if item:
            entries.append(item)
    done = {e['billing_ym'] for e in entries}
    skipped = {ym: ('brak_prognozy_sprzed_faktury'
                    if any(d.startswith(ym) for d in days) else 'brak_zuzycia_godzinowego')
               for ym in sorted(wanted - done)}
    return entries, skipped, errors
