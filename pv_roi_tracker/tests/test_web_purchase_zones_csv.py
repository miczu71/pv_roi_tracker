"""Testy podziału zakupu z sieci na 3 strefy G13 w eksporcie CSV (web._purchase_zone_cols).

Podział musi być identyczny jak JS `_purchaseCols` w static/app.js:
[szczyt przedpoł., szczyt popoł., poza szczytem].
"""
from types import SimpleNamespace

import pytest

from pv_roi_tracker import web
from pv_roi_tracker.models import MonthlyRecord


def _rec(zones=None, peak=None, offpeak=None):
    return SimpleNamespace(purchased_kwh_zones=zones,
                           purchased_kwh_peak=peak,
                           purchased_kwh_offpeak=offpeak)


def test_g13_zones_split_into_three_columns():
    r = _rec(zones={'morning_peak': 1.5, 'evening_peak': 2.25, 'other': 7.0})
    assert web._purchase_zone_cols(r) == [1.5, 2.25, 7.0]


def test_g12w_plus_g13_mix_merges_g12w_into_matching_zones():
    # peak (G12W) wlicza się do szczytu przedpoł., offpeak (G12W) do poza szczytem
    r = _rec(zones={'peak': 4.0, 'offpeak': 3.0, 'morning_peak': 1.0,
                    'evening_peak': 2.0, 'other': 0.5})
    assert web._purchase_zone_cols(r) == [5.0, 2.0, 3.5]


def test_missing_and_none_zone_values_count_as_zero():
    r = _rec(zones={'morning_peak': None, 'evening_peak': 2.0})
    assert web._purchase_zone_cols(r) == [0.0, 2.0, 0.0]


def test_zone_values_rounded_to_three_decimals():
    r = _rec(zones={'morning_peak': 0.1234567, 'evening_peak': 0.0, 'other': 0.3333333})
    assert web._purchase_zone_cols(r) == [0.123, 0.0, 0.333]


def test_no_zones_falls_back_to_peak_offpeak_with_none_middle():
    r = _rec(zones=None, peak=10.0, offpeak=5.0)
    assert web._purchase_zone_cols(r) == [10.0, None, 5.0]


def test_no_zones_and_no_peak_gives_none_cells():
    r = _rec(zones=None, peak=None, offpeak=None)
    assert web._purchase_zone_cols(r) == [None, None, None]


def test_zones_with_only_peak_offpeak_keys_use_record_fields():
    # same klucze peak/offpeak w zones nie są podziałem G13 → jak bez stref
    r = _rec(zones={'peak': 10.0, 'offpeak': 5.0}, peak=10.0, offpeak=5.0)
    assert web._purchase_zone_cols(r) == [10.0, None, 5.0]


def test_zones_with_only_peak_offpeak_keys_do_not_leak_zone_values():
    r = _rec(zones={'peak': 10.0, 'offpeak': 5.0}, peak=9.0, offpeak=4.0)
    assert web._purchase_zone_cols(r) == [9.0, None, 4.0]


@pytest.fixture
def client(monkeypatch):
    web.app.config['TESTING'] = True
    monkeypatch.setitem(web._state, 'result', object())
    monkeypatch.setitem(web._state, 'records', [])
    return web.app.test_client()


def test_csv_header_has_three_zone_columns_and_no_old_columns(client):
    resp = client.get('/api/export/csv')
    assert resp.status_code == 200
    header = resp.data.decode('utf-8-sig').splitlines()[0].split(',')
    assert 'Zakup szczyt przedpol. kWh' in header
    assert 'Zakup szczyt popol. kWh' in header
    assert 'Zakup poza szczytem kWh' in header
    assert 'Zakup szczyt kWh' not in header
    i = header.index('Zakup szczyt przedpol. kWh')
    assert header[i + 1] == 'Zakup szczyt popol. kWh'
    assert header[i + 2] == 'Zakup poza szczytem kWh'


def test_csv_row_values_sit_under_their_headers(client, monkeypatch):
    rec = MonthlyRecord(year=2026, month=1,
                        purchased_kwh_zones={'morning_peak': 12.0, 'evening_peak': 7.0, 'other': 30.0})
    monkeypatch.setitem(web._state, 'records', [rec])
    lines = client.get('/api/export/csv').data.decode('utf-8-sig').splitlines()
    header, row = lines[0].split(','), lines[1].split(',')
    assert len(row) == len(header)
    cols = dict(zip(header, row))
    assert (cols['Zakup szczyt przedpol. kWh'], cols['Zakup szczyt popol. kWh'],
            cols['Zakup poza szczytem kWh']) == ('12.0', '7.0', '30.0')
