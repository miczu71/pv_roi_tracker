"""Faktury sprzed roku jako kolumna porównawcza prognozy."""
from __future__ import annotations

from pv_roi_tracker.invoice_forecast import year_ago


def _inv(**over):
    base = {
        'tariff': 'G12W', 'imported_kwh': 100.0, 'imported_kwh_peak': 40.0, 'imported_kwh_offpeak': 60.0,
        'energy_sale_gross_pln': 61.50, 'deposit_used_pln': 10.0,
        'dist_var_amount_net': 15.0, 'dist_jakosciowa_amount_net': 3.0,
        'dist_oze_amount_net': 1.0, 'dist_kogeneracja_amount_net': 1.0,
        'dist_var_peak_net': 0.30, 'dist_var_offpeak_net': 0.05,
        'dist_jakosciowa_net': 0.03, 'dist_oze_net': 0.01, 'dist_kogeneracja_net': 0.01,
        'fixed_mocowa_net': 10.0, 'fixed_abonament_net': 5.0, 'fixed_stalysieciowy_net': 5.0,
        # 61,50 − 10 + 20×1,23 + 20×1,23
        'amount_due_pln': 100.70,
    }
    base.update(over)
    return base


def test_bierze_ten_sam_miesiac_rok_wczesniej():
    out = year_ago({'2025-12': _inv()}, '2026-12', 1.23)
    assert out['ym'] == '2025-12'
    assert out['tariff'] == 'G12W'
    assert out['invoices'] == 1
    assert out['kwh'] == 100.0
    assert out['energy'] == 61.50
    assert out['price_per_kwh'] == 0.615
    assert out['distribution'] == 24.60
    assert out['fixed'] == 24.60
    assert out['deposit_used'] == 10.0
    assert out['amount_due'] == 100.70
    assert out['other'] == 0.0


def test_pozycje_stref_i_oplat():
    out = year_ago({'2025-12': _inv()}, '2026-12', 1.23)
    zones = {i['zone']: i for i in out['distribution_items']}
    assert zones['peak'] == {'zone': 'peak', 'kwh': 40.0, 'amount': round(40 * 0.35 * 1.23, 2)}
    assert zones['offpeak']['amount'] == round(60 * 0.10 * 1.23, 2)
    assert {i['name']: i['amount'] for i in out['fixed_items']} == {
        'capacity': 12.30, 'subscription_dist': 6.15, 'network': 6.15}


def test_miesiac_z_kilku_faktur_sumuje_i_pokazuje_obie_taryfy():
    stored = {'2025-11': _inv(tariff='G13', imported_kwh_peak=None, imported_kwh_offpeak=None,
                              imported_kwh_other=100.0, dist_var_other_net=0.05),
              '2025-11~cz~A': _inv()}
    out = year_ago(stored, '2026-11', 1.23)
    assert out['invoices'] == 2
    assert out['tariff'] == 'G12W + G13'
    assert out['kwh'] == 200.0
    assert out['amount_due'] == 201.40
    assert out['distribution_items'] is None      # stref dwóch taryf nie da się zsumować


def test_brak_skladnika_w_jednej_czesci_daje_none_a_nie_sume_czesciowa():
    stored = {'2025-11': _inv(), '2025-11~cz~A': _inv(energy_sale_gross_pln=None)}
    out = year_ago(stored, '2026-11', 1.23)
    assert out['energy'] is None
    assert out['price_per_kwh'] is None
    assert out['other'] is None


def test_reszta_pokazuje_to_czego_skladniki_nie_tlumacza():
    out = year_ago({'2025-12': _inv(amount_due_pln=130.70)}, '2026-12', 1.23)
    assert out['other'] == 30.0


def test_korekta_nie_zmienia_porownania():
    stored = {'2025-12': _inv(), '2025-12~kor~B': _inv(amount_due_pln=1.0, deposit_used_pln=99.0)}
    out = year_ago(stored, '2026-12', 1.23)
    assert (out['amount_due'], out['deposit_used']) == (100.70, 10.0)


def test_brak_faktury_albo_zly_miesiac_to_none():
    assert year_ago({}, '2026-12', 1.23) is None
    assert year_ago({'2025-12~kor~B': _inv()}, '2026-12', 1.23) is None
    assert year_ago({'2025-12': _inv()}, None, 1.23) is None
