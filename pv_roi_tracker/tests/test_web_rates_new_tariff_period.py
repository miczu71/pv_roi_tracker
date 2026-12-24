"""Cennik z okresu nowszego niż faktura wygrywa z fakturą; dryf liczony na datę końca okresu faktury."""
import json
from datetime import date

import pytest

from pv_roi_tracker import web
from pv_roi_tracker import tariff_catalog as tc
from pv_roi_tracker.tariff_module import TariffModule

G12W = [{'tariff': 'G12w', 'from': None}]
G13 = [{'tariff': 'G12w', 'from': None}, {'tariff': 'G13', 'from': '2026-11-03'}]


def _module(periods=G12W):
    return TariffModule(tc.load_catalog(), periods=periods)


@pytest.fixture
def use_module(monkeypatch):
    def _use(periods=G12W):
        monkeypatch.setattr(web, '_tariff_module', lambda: _module(periods))
        return _module(periods)
    return _use


def _invoice(day: date, periods=G12W, raw=None, **extra):
    """Faktura o stawkach równych katalogowi z dnia `day`."""
    r = _module(periods).legacy_rates(day)
    return {'peak_gross': r['peak_gross'], 'offpeak_gross': r['offpeak_gross'],
            'fixed_total_net': r['fixed_total_net'], 'billing_period_raw': raw, **extra}


def test_period_start_on():
    module = _module()
    assert module.period_start_on(date(2026, 10, 20)) == date(2026, 10, 1)
    assert module.period_start_on(date(2027, 1, 2)) == date(2027, 1, 1)
    assert module.period_start_on(date(2028, 6, 1)) == date(2027, 1, 1)   # przyjęty (po końcu katalogu)


def test_faktura_2026_w_2027_stawki_z_nowego_cennika(use_module):
    module = use_module()
    real = {'2026-12': _invoice(date(2026, 12, 31), raw='01.12.2026 - 31.12.2026')}
    rates = web.latest_invoice_rates(real, _today=date(2027, 1, 2))
    expected = module.legacy_rates(date(2027, 1, 2))
    assert rates['peak_gross'] == pytest.approx(expected['peak_gross'])
    assert rates['fixed_total_net'] == pytest.approx(expected['fixed_total_net'])


def test_faktura_2026_nie_daje_dryfu_przez_cennik_2027(use_module):
    use_module()
    real = {'2026-12': _invoice(date(2026, 12, 31), raw='01.12.2026 - 31.12.2026')}
    assert web._build_tariff_drift(real) is None


def test_faktura_2027_nadpisuje_katalog(use_module):
    use_module()
    real = {'2027-01': {'peak_gross': 1.3333, 'billing_period_raw': '01.01.2027 - 31.01.2027'}}
    assert web.latest_invoice_rates(real, _today=date(2027, 2, 5))['peak_gross'] == 1.3333


def test_ten_sam_okres_cennika_faktura_wygrywa(use_module):
    use_module()
    real = {'2026-10': {'peak_gross': 1.31, 'billing_period_raw': '01.10.2026 - 31.10.2026'}}
    assert web.latest_invoice_rates(real, _today=date(2026, 12, 20))['peak_gross'] == 1.31


def test_zmiana_cennika_w_ciagu_roku_katalog_wygrywa(use_module):
    module = use_module()
    real = {'2026-09': {'peak_gross': 1.31, 'billing_period_raw': '01.09.2026 - 30.09.2026'}}
    rates = web.latest_invoice_rates(real, _today=date(2026, 10, 20))
    assert rates['peak_gross'] == pytest.approx(module.legacy_rates(date(2026, 10, 20))['peak_gross'])


def test_bez_okresu_na_fakturze_liczy_sie_koniec_miesiaca_z_klucza(use_module):
    module = use_module()
    real = {'2026-12': {'peak_gross': 1.31}}
    assert web.latest_invoice_rates(real, _today=date(2026, 12, 31))['peak_gross'] == 1.31
    assert web.latest_invoice_rates(real, _today=date(2027, 1, 2))['peak_gross'] == pytest.approx(
        module.legacy_rates(date(2027, 1, 2))['peak_gross'])


def test_po_koncu_katalogu_faktura_z_ostatniego_okresu_wygrywa(use_module):
    use_module()
    real = {'2027-12': {'peak_gross': 1.31, 'billing_period_raw': '01.12.2027 - 31.12.2027'}}
    assert web.latest_invoice_rates(real, _today=date(2028, 3, 1))['peak_gross'] == 1.31


def test_dryf_faktury_czesciowej_po_zmianie_taryfy_liczony_w_g13(use_module):
    module = use_module(G13)
    zones = module.zone_rates(date(2026, 11, 30))
    real = {'2026-11': _invoice(date(2026, 11, 30), G13, raw='03.11.2026 - 30.11.2026',
                                morning_gross=zones['morning_peak'], evening_gross=zones['evening_peak'],
                                other_gross=zones['other'])}
    assert web._build_tariff_drift(real) is None


@pytest.fixture
def store(tmp_path):
    """Zapisuje faktury do pliku i podpina go pod web; po teście odpina."""
    path = tmp_path / 'invoices.json'

    def _write(invoices):
        path.write_text(json.dumps({'schema_version': 2, 'invoices': invoices}), encoding='utf-8')
        web.set_invoice_path(path)
    yield _write
    web.set_invoice_path(None)


def _part(raw, total, capacity=None):
    return {'fixed_total_net': total, 'fixed_mocowa_net': capacity, 'peak_gross': 1.2304,
            'offpeak_gross': 0.6306, 'billing_period_raw': raw}


def test_miesiac_z_czesciami_sumuje_oplaty_stale(use_module, store):
    use_module()
    main_record = _part('19.11.2026 - 30.11.2026', 13.96, capacity=4.004)
    store({'2026-11': main_record,
           '2026-11~cz~A1': _part('01.11.2026 - 02.11.2026', 2.32, capacity=1.001),
           '2026-11~cz~A2': _part('03.11.2026 - 18.11.2026', 18.62)})
    real = web._load_real_billing()
    assert list(real) == ['2026-11']
    rates = web.latest_invoice_rates(real, _today=date(2026, 12, 20))
    assert rates['fixed_total_net'] == 34.9
    assert rates['fixed_mocowa_net'] == 5.0            # suma z rekordów, które podają pole (zaokrąglona)
    assert rates['peak_gross'] == 1.2304               # stawki za kWh z rekordu głównego
    assert rates['fixed_abonament_net'] == pytest.approx(
        _module().legacy_rates(date(2026, 12, 20))['fixed_abonament_net'])
    assert web._build_tariff_drift(real) is None
    assert real['2026-11']['fixed_total_net'] == 13.96  # rekord wejściowy bez zmian


def test_miesiac_bez_czesci_bez_zmian(use_module, store):
    use_module()
    store({'2026-11': _part('01.11.2026 - 30.11.2026', 13.96)})
    real = web._load_real_billing()
    assert web.latest_invoice_rates(real, _today=date(2026, 12, 20))['fixed_total_net'] == 13.96
    assert web._build_tariff_drift(real)['fixed_net']['invoice'] == 13.96


def test_dryf_liczony_na_date_konca_okresu_faktury(use_module):
    module = use_module()
    inv = _invoice(date(2026, 12, 31), raw='01.12.2026 - 31.12.2026')
    inv['peak_gross'] += 0.10
    drift = web._build_tariff_drift({'2026-12': inv})
    expected = module.legacy_rates(date(2026, 12, 31))['peak_gross']
    assert drift['peak']['configured'] == pytest.approx(expected, abs=1e-4)


def test_nieistniejaca_data_okresu_to_caly_miesiac():
    from pv_roi_tracker.invoice_store import period_bounds
    assert period_bounds('01.11.2026 - 31.11.2026', 2026, 11) == (date(2026, 11, 1), date(2026, 11, 30))


def test_g13s_po_nowym_cenniku_zostaja_stawki_faktury(monkeypatch):
    class NoCatalogView:
        def legacy_rates(self, day):
            raise ValueError('G13s: brak widoku')

        def period_start_on(self, day):
            return date(2027, 1, 1)

        def tariff_on(self, day):
            return 'G13s'

    monkeypatch.setattr(web, '_tariff_module', NoCatalogView)
    monkeypatch.setattr(web, '_three_zone_tariff', lambda module, day: None)
    monkeypatch.setattr(web, '_override_layer_rates', lambda module, real, day: {})
    real = {'2026-12': {'peak_gross': 1.5, 'billing_period_raw': '01.12.2026 - 31.12.2026'}}
    assert web.latest_invoice_rates(real, _today=date(2027, 1, 5))['peak_gross'] == 1.5
