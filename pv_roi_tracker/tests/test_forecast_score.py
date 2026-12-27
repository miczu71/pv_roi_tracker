"""Zapis prognoz faktury i ich ocena (dane syntetyczne)."""
from __future__ import annotations

import json
from datetime import date

from pv_roi_tracker import forecast_history as fh
from pv_roi_tracker import forecast_score as fs

from .test_year_ago import _inv


def _next(**over):
    base = {'billing_ym': '2026-11', 'kwh': 110.0, 'kwh_to_date': 110.0, 'days': None, 'basis_ym': '2026-11',
            'price_per_kwh': 0.6, 'energy_cost_proj': 66.0, 'distribution_proj': 27.0,
            'fixed_proj': 24.6, 'used': 12.0, 'amount_due_proj': 105.6}
    base.update(over)
    return base


def _days(*dates, **over):
    return {d: fh.entry(_next(**over), date.fromisoformat(d)) for d in dates}


def test_wpis_jeden_na_dzien_ostatni_wygrywa(tmp_path):
    path = tmp_path / 'h.json'
    fh.record(path, fh.entry(_next(), date(2026, 11, 30)))
    fh.record(path, fh.entry(_next(amount_due_proj=99.0), date(2026, 11, 30)))
    days = fh.load(path)['2026-11']
    assert list(days) == ['2026-11-30']
    assert days['2026-11-30']['amount_due'] == 99.0
    assert days['2026-11-30']['reconstructed'] is False
    assert days['2026-11-30']['methods'] == {'kwh': 'tempo', 'price': 'last_invoice'}


def test_zapis_przetrwa_ponowne_uruchomienie(tmp_path):
    path = tmp_path / 'h.json'
    fh.record(path, fh.entry(_next(), date(2026, 11, 29)))
    fh.record(path, fh.entry(_next(), date(2026, 11, 30)))
    assert list(json.loads(path.read_text())['months']['2026-11']) == ['2026-11-29', '2026-11-30']


def test_prognoza_bez_kwoty_nie_nadpisuje_dobrej(tmp_path):
    path = tmp_path / 'h.json'
    fh.record(path, fh.entry(_next(), date(2026, 11, 30)))
    assert fh.entry(_next(amount_due_proj=None), date(2026, 11, 30)) is None
    assert fh.entry(None, date(2026, 11, 30)) is None


def test_uszkodzony_plik_odlozony_na_bok(tmp_path, caplog):
    path = tmp_path / 'h.json'
    path.write_text('{nie json')
    assert fh.load(path) == {}
    assert [p.read_text() for p in tmp_path.glob('h.json.corrupt-*')] == ['{nie json']
    assert 'uszkodzony' in caplog.text


def test_zla_struktura_tez_jest_uszkodzeniem(tmp_path):
    path = tmp_path / 'h.json'
    path.write_text('[1]')
    fh.record(path, fh.entry(_next(), date(2026, 11, 30)))
    assert list(tmp_path.glob('h.json.corrupt-*'))
    assert '2026-11' in fh.load(path)


def test_ocena_z_ostatniego_dnia_i_rozbicie_sumuje_sie_do_roznicy():
    out = fs.score({'2026-11': _days('2026-11-15', '2026-11-30')}, {'2026-11': _inv()}, 1.23)
    [m] = out['months']
    assert (m['ym'], m['forecast_date'], m['late']) == ('2026-11', '2026-11-30', False)
    assert m['actual']['amount_due'] == 100.70
    assert m['diff'] == 4.90
    assert m['accuracy'] == round(1 - 4.9 / 100.7, 4)
    p = m['parts']
    # +10 kWh po 0,615 (energia) i 0,246 (dystrybucja) z faktury
    assert p['consumption'] == 8.61
    assert p['price'] == -1.65
    assert p['distribution'] == -0.06
    assert p['fixed'] == 0.0
    assert p['deposit'] == -2.0
    assert round(sum(p.values()), 2) == m['diff']
    assert m['main_cause'] == 'consumption'
    assert [c['day'] for c in m['checkpoints']] == [15]


def test_miesiac_z_trzech_faktur_to_ich_suma():
    stored = {'2026-11': _inv(), '2026-11~cz~A': _inv(), '2026-11~cz~B': _inv()}
    [m] = fs.score({'2026-11': _days('2026-11-30')}, stored, 1.23)['months']
    assert m['actual']['amount_due'] == 302.10
    assert m['actual']['invoices'] == 3


def test_faktura_ponizej_20_zl_bez_procentu():
    stored = {'2026-11': _inv(amount_due_pln=0.0)}
    out = fs.score({'2026-11': _days('2026-11-30')}, stored, 1.23)
    [m] = out['months']
    assert m['accuracy'] is None
    assert m['diff'] == 105.6
    assert out['summary']['mean_accuracy'] is None
    assert out['summary']['mean_abs_error'] == 105.6


def test_pozniejsza_korekta_nie_zmienia_oceny():
    history = {'2026-11': _days('2026-11-30')}
    before = fs.score(history, {'2026-11': _inv()}, 1.23)['months'][0]
    after = fs.score(history, {'2026-11': _inv(), '2026-11~kor~X': _inv(amount_due_pln=5.0)}, 1.23)['months'][0]
    assert (after['diff'], after['accuracy']) == (before['diff'], before['accuracy'])
    assert (before['corrections'], after['corrections']) == (0, 1)


def test_bez_ostatniego_dnia_pierwsza_pozniejsza_sprzed_wystawienia():
    history = {'2026-11': _days('2026-11-28', '2026-12-03', '2026-12-05')}
    stored = {'2026-11': _inv(invoice_number='F/1')}
    [m] = fs.score(history, stored, 1.23, {'F/1': date(2026, 12, 8)})['months']
    assert (m['forecast_date'], m['late']) == ('2026-12-03', True)

    out = fs.score(history, stored, 1.23, {'F/1': date(2026, 12, 2)})
    [m] = out['months']
    assert m['diff'] is None and m['forecast_date'] is None
    assert out['summary']['count'] == 0


def test_bez_faktury_brak_oceny_a_brak_skladnika_trafia_do_reszty():
    assert fs.score({'2026-11': _days('2026-11-30')}, {}, 1.23)['months'] == []
    stored = {'2026-11': _inv(imported_kwh=None)}
    [m] = fs.score({'2026-11': _days('2026-11-30')}, stored, 1.23)['months']
    assert m['parts']['consumption'] is None and m['parts']['price'] is None
    assert round(sum(v for v in m['parts'].values() if v is not None), 2) == m['diff']


def test_podsumowanie_i_kolejnosc_od_najnowszego():
    history = {'2026-10': _days('2026-10-31', billing_ym='2026-10'), '2026-11': _days('2026-11-30')}
    out = fs.score(history, {'2026-10': _inv(), '2026-11': _inv()}, 1.23)
    assert [m['ym'] for m in out['months']] == ['2026-11', '2026-10']
    assert out['summary'] == {'count': 2, 'mean_abs_error': 4.9,
                              'mean_accuracy': round(1 - 4.9 / 100.7, 4), 'mean_diff': 4.9}
