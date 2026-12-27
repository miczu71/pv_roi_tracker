"""Odtworzenie przeszłych prognoz z danych znanych w dniu prognozy (dane syntetyczne)."""
from __future__ import annotations

import calendar
from datetime import date

from pv_roi_tracker import forecast_backfill as fb
from pv_roi_tracker import forecast_history as fh
from pv_roi_tracker import tariff_module as tm
from pv_roi_tracker.models import MonthlyRecord

from .test_year_ago import _inv

TODAY = date(2026, 4, 20)
MONTHS = ('2025-12', '2026-01', '2026-02', '2026-03')


def _module():
    catalog = tm.tc.load_catalog()
    return tm.TariffModule(catalog, default_tariff='G12w')


def _records():
    return [MonthlyRecord(year=int(ym[:4]), month=int(ym[5:]), purchased_kwh=310.0, exported_kwh=200.0,
                          feedin_price_pln_kwh=0.3, feedin_revenue_pln=60.0) for ym in MONTHS]


def _stored():
    return {ym: _inv(invoice_number=f'F/{ym}', deposit_previous_pln=20.0) for ym in MONTHS}


def _issued():
    return {'F/2025-12': date(2026, 1, 12), 'F/2026-01': date(2026, 2, 12),
            'F/2026-02': date(2026, 3, 12), 'F/2026-03': date(2026, 4, 12)}


def _hourly(start='2025-12', end='2026-04', per_day=10.0):
    hours = {}
    y, m = int(start[:4]), int(start[5:])
    while f'{y}-{m:02d}' <= end:
        for d in range(1, calendar.monthrange(y, m)[1] + 1):
            hours[f'{y}-{m:02d}-{d:02d}T03'] = (0.0, per_day * 0.6)
            hours[f'{y}-{m:02d}-{d:02d}T17'] = (1.0, per_day * 0.4)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return hours


def _run(records=None, stored=None, hourly=None, today=TODAY):
    return fb.reconstruct(records or _records(), stored or _stored(),
                          _hourly() if hourly is None else hourly, _module(), _issued(), today)


def test_odtwarza_prognozy_zafakturowanych_miesiecy():
    entries, skipped, errors = _run()
    assert errors == 0
    by_key = {(e['billing_ym'], e['date']): e for e in entries}
    item = by_key[('2026-02', '2026-02-15')]
    assert item['reconstructed'] is True
    assert (item['kwh_to_date'], item['days'], item['basis_ym']) == (150.0, 15, '2026-02')
    assert item['kwh'] == 280.0
    assert item['amount_due'] > 0
    assert ('2026-02', '2026-02-28') in by_key
    assert '2025-01' not in {e['billing_ym'] for e in entries}
    # tylko miesiące z fakturą i tylko przed jej wystawieniem
    issued = {n[2:]: d for n, d in _issued().items()}
    assert all(e['billing_ym'] in MONTHS and e['date'] < issued[e['billing_ym']].isoformat()
               for e in entries)


def test_miesiac_zamkniety_bez_faktury_bierze_licznik_a_nie_zuzycie_z_faktury():
    records = _records()
    records[2].purchased_kwh = 999.0        # luty po uzgodnieniu z fakturą
    entries, _, _ = _run(records=records)
    item = next(e for e in entries if (e['billing_ym'], e['date']) == ('2026-02', '2026-03-05'))
    assert item['kwh'] == 280.0


def test_zmiana_danych_po_dniu_prognozy_nie_zmienia_wyniku():
    cut = date(2026, 2, 15)
    before = [e for e in _run()[0] if e['date'] <= cut.isoformat()]

    records = _records()
    for r in records[2:]:
        r.purchased_kwh, r.feedin_revenue_pln, r.feedin_price_pln_kwh = 9999.0, 999.0, 9.0
    stored = _stored()
    for ym in ('2026-02', '2026-03'):
        stored[ym] = _inv(invoice_number=f'F/{ym}', energy_sale_gross_pln=500.0, deposit_previous_pln=900.0)
    stored['2026-01~kor~X'] = {'invoice_number': 'K/1', 'deposit_used_pln': 999.0}
    hourly = _hourly()
    hourly.update({k: (50.0, 50.0) for k in hourly if k[:10] > cut.isoformat()})
    after = [e for e in _run(records=records, stored=stored, hourly=hourly)[0]
             if e['date'] <= cut.isoformat()]
    assert before and after == before


def test_rcem_przed_publikacja_jest_nieznane():
    # luty rozliczany z eksportu stycznia; RCEm stycznia wychodzi 11.02
    dates = {e['date'] for e in _run()[0] if e['billing_ym'] == '2026-02'}
    assert '2026-02-15' in dates
    assert '2026-02-05' not in dates and '2026-02-10' not in dates


def test_brak_zuzycia_godzinowego_zostawia_miesiac_pusty_z_powodem():
    hourly = {k: v for k, v in _hourly().items() if not k.startswith('2026-02')}
    entries, skipped, errors = _run(hourly=hourly)
    assert errors == 0
    assert not [e for e in entries if e['billing_ym'] == '2026-02']
    assert skipped['2026-02'] == 'brak_zuzycia_godzinowego'


def test_blad_jednego_dnia_nie_zatrzymuje_reszty(monkeypatch):
    real = fb.deposit.calculate

    def flaky(records, stored, today, **kw):
        if today == date(2026, 2, 15):
            raise RuntimeError('x')
        return real(records, stored, today=today, **kw)

    monkeypatch.setattr(fb.deposit, 'calculate', flaky)
    entries, _, errors = _run()
    assert errors == 1
    assert '2026-02-20' in {e['date'] for e in entries}


def test_zapis_odtworzonych_nie_nadpisuje_prawdziwych(tmp_path):
    path = tmp_path / 'h.json'
    real = {'billing_ym': '2026-02', 'date': '2026-02-15', 'amount_due': 1.0, 'reconstructed': False}
    fh.record(path, real)
    entries, skipped, _ = _run()
    fh.add_reconstructed(path, entries, {'version': 1, 'skipped': skipped})
    months = fh.load(path)
    assert months['2026-02']['2026-02-15'] == real
    assert months['2026-02']['2026-02-28']['reconstructed'] is True
    assert fh.backfill_version(path) == 1
    # zwykły zapis po odtworzeniu nie gubi znacznika
    fh.record(path, {**real, 'date': '2026-02-16'})
    assert fh.backfill_version(path) == 1
