"""Prognoza kwoty następnej faktury (dystrybucja + opłaty stałe + energia − depozyt)."""
from __future__ import annotations

from datetime import date

import pytest

from pv_roi_tracker import tariff_catalog as tc
from pv_roi_tracker.invoice_forecast import forecast_amount
from pv_roi_tracker.models import MonthlyRecord
from pv_roi_tracker.tariff_module import TariffModule


@pytest.fixture(scope='module')
def catalog():
    return tc.load_catalog()


def _module(catalog, tariff='G12w'):
    return TariffModule(catalog, periods=[{'tariff': tariff, 'from': None}])


def _ni(billing_ym='2026-02', kwh=704.0, cost=402.83, used=37.34):
    return {'billing_ym': billing_ym, 'kwh': kwh, 'energy_cost_proj': cost, 'used': used}


def _rec(peak=None, offpeak=None, zones=None):
    return MonthlyRecord(year=2026, month=2, purchased_kwh_peak=peak,
                         purchased_kwh_offpeak=offpeak, purchased_kwh_zones=zones)


def test_kotwica_g12w_luty_2026(catalog):
    out = forecast_amount(_ni(), _rec(peak=159, offpeak=545), _module(catalog))
    # (159×0,3298 + 545×0,0512 + 704×0,0435) × 1,23; akcyza jest już w cenie energii
    assert out['distribution_proj'] == 136.49
    # (10,86 + 4,56 + 24,05) × 1,23
    assert out['fixed_proj'] == 48.55
    assert out['amount_due_proj'] == 550.53


def test_styczen_2027_bierze_stawki_2027(catalog):
    out = forecast_amount(_ni(billing_ym='2027-01'), _rec(peak=159, offpeak=545), _module(catalog))
    dist = (159 * 0.3217 + 545 * 0.0491 + 704 * (0.0358 + 0.0064 + 0.00341)) * 1.23
    assert out['distribution_proj'] == round(dist, 2)
    assert out['fixed_proj'] == round((13.20 + 7.07 + 24.05) * 1.23, 2)


def test_udzialy_stref_skalowane_do_kwh_faktury(catalog):
    half = forecast_amount(_ni(), _rec(peak=318, offpeak=1090), _module(catalog))
    assert half['distribution_proj'] == 136.49


def test_oplata_handlowa_nie_wchodzi_do_oplat_stalych(catalog):
    module = TariffModule(catalog, settings=tc.TariffSettings(sales_fee_net=20.0))
    out = forecast_amount(_ni(), _rec(peak=159, offpeak=545), module)
    assert out['fixed_proj'] == 48.55


def test_g13_pomija_obce_strefy(catalog):
    zones = {'morning_peak': 100.0, 'evening_peak': 100.0, 'other': 200.0, 'peak': 999.0, 'offpeak': 999.0}
    out = forecast_amount(_ni(billing_ym='2026-12', kwh=800.0), _rec(peak=5, offpeak=5, zones=zones),
                          _module(catalog, 'G13'))
    dist = (200 * 0.2203 + 200 * 0.3898 + 400 * 0.0392 + 800 * 0.0435) * 1.23
    assert out['distribution_proj'] == round(dist, 2)


def test_g12_bierze_strefy_day_night(catalog):
    out = forecast_amount(_ni(kwh=100.0), _rec(zones={'day': 60.0, 'night': 40.0}), _module(catalog, 'G12'))
    assert out['distribution_proj'] == round((60 * 0.2841 + 40 * 0.0558 + 100 * 0.0435) * 1.23, 2)


def test_g12_z_samym_peak_offpeak_to_none(catalog):
    # liczniki peak/offpeak mają godziny G12w — nie udają stref day/night
    out = forecast_amount(_ni(), _rec(peak=159, offpeak=545), _module(catalog, 'G12'))
    assert out['distribution_proj'] is None
    assert out['amount_due_proj'] is None
    assert out['fixed_proj'] == 48.55


def test_g11_nie_potrzebuje_podzialu(catalog):
    out = forecast_amount(_ni(), None, _module(catalog, 'G11'))
    assert out['distribution_proj'] == round(704 * (0.2464 + 0.0435) * 1.23, 2)


@pytest.mark.parametrize('record', [None, _rec(), _rec(peak=0, offpeak=0),
                                    _rec(zones={'morning_peak': 5.0})])
def test_brak_podzialu_to_none(catalog, record):
    out = forecast_amount(_ni(), record, _module(catalog))
    assert out['distribution_proj'] is None
    assert out['amount_due_proj'] is None


@pytest.mark.parametrize('field', ['energy_cost_proj', 'used', 'kwh'])
def test_brak_skladnika_to_none(catalog, field):
    ni = {**_ni(), field: None}
    out = forecast_amount(ni, _rec(peak=159, offpeak=545), _module(catalog))
    assert out['amount_due_proj'] is None


def test_kwota_nie_schodzi_ponizej_zera(catalog):
    out = forecast_amount(_ni(cost=10.0, used=900.0), _rec(peak=159, offpeak=545), _module(catalog))
    assert out['amount_due_proj'] == 0.0


def test_dzien_sprzed_katalogu_to_none(catalog):
    out = forecast_amount(_ni(billing_ym='2020-01'), _rec(peak=1, offpeak=1), _module(catalog))
    assert out == {'distribution_proj': None, 'fixed_proj': None, 'amount_due_proj': None,
                   'distribution_items': None, 'fixed_items': None}


def test_period_on_uwzglednia_korekty(catalog):
    module = TariffModule(catalog, overrides=[{'from': '2026-02-01', 'to': None,
                                               'patch': {'quality_net': 0.5}}])
    assert module.period_on(date(2026, 2, 28))['quality_net'] == 0.5


@pytest.mark.parametrize('record', [_rec(peak=100.0), _rec(offpeak=100.0),
                                    _rec(zones={'peak': 100.0})])
def test_brakujaca_strefa_to_none_a_nie_cale_kwh_w_drugiej(catalog, record):
    out = forecast_amount(_ni(), record, _module(catalog))
    assert out['distribution_proj'] is None and out['amount_due_proj'] is None


def test_pozycje_sumuja_sie_do_skladnikow(catalog):
    out = forecast_amount(_ni(), _rec(peak=159, offpeak=545), _module(catalog))
    items = out['distribution_items']
    assert {i['zone']: i['kwh'] for i in items} == {'peak': 159.0, 'offpeak': 545.0}
    assert sum(i['amount'] for i in items) == pytest.approx(out['distribution_proj'], abs=0.01)
    for i in items:
        assert i['kwh'] * i['rate'] == pytest.approx(i['amount'], abs=0.05)
    names = [i['name'] for i in out['fixed_items']]
    assert 'sales_fee' not in names
    assert sum(i['amount'] for i in out['fixed_items']) == pytest.approx(out['fixed_proj'], abs=0.02)


def test_brak_podzialu_nie_daje_pozycji_dystrybucji(catalog):
    out = forecast_amount(_ni(), None, _module(catalog))
    assert out['distribution_items'] is None
    assert out['fixed_items']
