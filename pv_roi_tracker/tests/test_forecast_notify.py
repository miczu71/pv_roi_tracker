"""Powiadomienie o ocenie prognozy po przyjściu faktury (dane syntetyczne)."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from pv_roi_tracker import forecast_history as fh
from pv_roi_tracker import forecast_score as fs
from pv_roi_tracker import main as main_module
from pv_roi_tracker import web
from pv_roi_tracker.models import MonthlyRecord
from pv_roi_tracker.roi import calculate


def _month(ym='2026-12', **over):
    base = {'ym': ym, 'diff': 2.0, 'accuracy': 0.98, 'reconstructed': False,
            'actual': {'amount_due': 100.0}, 'forecast': {'amount_due': 102.0}}
    base.update(over)
    return base


def test_tresc_z_trafnoscia():
    assert fs.notifications([_month()], set()) == [
        ('2026-12', 'Faktura za grudzień: 100,00 zł, prognoza 102,00 zł, trafność 98%')]


def test_mala_faktura_ma_tylko_blad_w_zl():
    month = _month(accuracy=None, diff=-3.5, actual={'amount_due': 5.0},
                   forecast={'amount_due': 1.5})
    assert fs.notifications([month], set())[0][1] == (
        'Faktura za grudzień: 5,00 zł, prognoza 1,50 zł, różnica −3,50 zł')


@pytest.mark.parametrize('month,sent', [
    (_month(reconstructed=True), set()),        # odtworzona
    (_month(diff=None, forecast=None), set()),  # bez prognozy
    (_month(), {'2026-12'}),                    # już wysłane
])
def test_bez_powiadomienia(month, sent):
    assert fs.notifications([month], sent) == []


def test_najstarszy_miesiac_pierwszy():
    out = fs.notifications([_month('2027-01'), _month('2026-12')], set())
    assert [ym for ym, _ in out] == ['2026-12', '2027-01']


def _poll(path, monkeypatch, result, invoices, day):
    monkeypatch.setattr(main_module, 'FORECAST_HISTORY_PATH', path)
    monkeypatch.setattr(web, 'update_forecast_score', lambda payload: None)
    main_module._update_forecast_history(
        result, invoices, lambda: SimpleNamespace(vat=1.23), None, day)


def test_raz_na_miesiac_i_ponowienie_po_bledzie(monkeypatch, tmp_path):
    path = tmp_path / 'h.json'
    calls, answers = [], [False, True]
    monkeypatch.setattr(main_module, '_notify_ha',
                        lambda title, msg, target='family': calls.append(target) or answers.pop(0))
    result = SimpleNamespace(next_invoice={'billing_ym': '2026-12', 'amount_due_proj': 50.0})
    invoiced = {'2026-12': {'amount_due_pln': 40.0}}

    _poll(path, monkeypatch, result, {}, date(2026, 12, 31))
    assert calls == []                                      # jeszcze bez faktury
    for day in (8, 9, 10):
        _poll(path, monkeypatch, result, invoiced, date(2027, 1, day))
    assert calls == ['kacper', 'kacper']                    # błąd, ponowienie, potem cisza
    assert fh.notified(path) == {'2026-12'}


@pytest.mark.parametrize('fail', ['http', 'network', 'no_token'])
def test_notify_ha_mowi_czy_wyslane(monkeypatch, fail):
    import requests

    def post(*a, **kw):
        if fail == 'network':
            raise requests.ConnectionError('x')

        def check():
            raise requests.HTTPError('500')
        return SimpleNamespace(raise_for_status=check)

    monkeypatch.setattr(requests, 'post', post)
    monkeypatch.setenv('SUPERVISOR_TOKEN', '' if fail == 'no_token' else 't')
    assert main_module._notify_ha('t', 'm', target='kacper') is False
    monkeypatch.setenv('SUPERVISOR_TOKEN', 't')
    monkeypatch.setattr(requests, 'post',
                        lambda *a, **kw: SimpleNamespace(raise_for_status=lambda: None))
    assert main_module._notify_ha('t', 'm', target='kacper') is True


def test_api_data_niesie_ocene(monkeypatch):
    monkeypatch.setattr(web, '_state', dict(web._state))
    records = [MonthlyRecord(year=2024, month=1, produced_kwh=500.0)]
    web.update_state(calculate(records, today=date(2024, 3, 15)), records, None)
    web.update_forecast_score({'months': []})
    body = web.app.test_client().get('/api/data').get_json()
    assert body['forecast_score'] == {'months': []}
