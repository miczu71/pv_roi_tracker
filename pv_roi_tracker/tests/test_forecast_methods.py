"""Wybór metody prognozy: metody, reguła przełączenia, zapis trybu (dane syntetyczne)."""
from __future__ import annotations

import calendar
from datetime import date, timedelta

import pytest

from pv_roi_tracker import deposit
from pv_roi_tracker import forecast_history as fh
from pv_roi_tracker import forecast_methods as fm

from .test_forecast_backfill import _issued, _module, _records, _stored
from .test_year_ago import _inv


def _daily(start=date(2025, 1, 1), end=date(2026, 3, 31), value=lambda d: 10.0):
    out, d = {}, start
    while d <= end:
        out[d.isoformat()] = [(f'{d.isoformat()}T03', 0.0, value(d))]
        d += timedelta(days=1)
    return out


# ── zużycie ──────────────────────────────────────────────────────────────────

def test_trzy_metody_zuzycia():
    days = _daily(value=lambda d: 20.0 if d.year == 2025 else 10.0)
    out = fm.kwh_projections(days, date(2026, 3, 10), 100.0)
    assert out['tempo'] == pytest.approx(310.0)
    # reszta marca 2025 (21 dni po 20) × poziom ostatnich 30 dni (10/20)
    assert out['shape'] == pytest.approx(100.0 + 21 * 20.0 * 0.5)
    assert out['week'] == pytest.approx(100.0 + 21 * 10.0)


def test_brak_danych_z_zeszlego_roku_daje_none():
    days = _daily(start=date(2026, 1, 1))
    out = fm.kwh_projections(days, date(2026, 3, 10), 100.0)
    assert out['shape'] is None
    assert out['tempo'] and out['week']


def test_ostatni_dzien_miesiaca_to_stan_licznika():
    out = fm.kwh_projections(_daily(), date(2026, 3, 31), 310.0)
    assert set(out.values()) == {310.0}


def test_29_lutego():
    days = _daily(start=date(2027, 1, 1), end=date(2028, 2, 29))
    assert fm.kwh_projections(days, date(2028, 2, 29), 290.0)['shape'] == 290.0
    assert fm.kwh_projections(days, date(2028, 2, 10), 100.0)['shape'] == pytest.approx(290.0)


# ── reguła przełączenia ──────────────────────────────────────────────────────

def _errors(pairs):
    return {f'2026-{i + 1:02d}': {'tempo': a, 'shape': b} for i, (a, b) in enumerate(pairs)}


def test_przelaczenie_dopiero_po_6_miesiacach():
    assert fm.choose(_errors([(50, 30)] * 5), 'tempo') == ('tempo', [])
    selected, switches = fm.choose(_errors([(50, 30)] * 6), 'tempo')
    assert selected == 'shape'
    assert switches == [{'ym': '2026-06', 'from': 'tempo', 'to': 'shape', 'months': 6,
                         'error_from': 50.0, 'error_to': 30.0}]


def test_za_mala_poprawa_nie_przelacza():
    assert fm.choose(_errors([(50, 46)] * 8), 'tempo')[0] == 'tempo'


def test_za_malo_wygranych_nie_przelacza():
    # średnia lepsza o połowę, ale wygrana tylko w 3 z 6 miesięcy
    assert fm.choose(_errors([(100, 10)] * 3 + [(20, 25)] * 3), 'tempo')[0] == 'tempo'


def test_wybor_nie_skacze_co_miesiac():
    pairs = [(50, 30)] * 6 + [(20, 60), (50, 30), (20, 60), (50, 30)]
    selected, switches = fm.choose(_errors(pairs), 'tempo')
    assert selected == 'shape' and len(switches) == 1


def test_powrot_ma_ten_sam_prog():
    selected, switches = fm.choose(_errors([(50, 30)] * 6 + [(5, 90)] * 12), 'tempo')
    assert selected == 'tempo'
    assert [s['to'] for s in switches] == ['shape', 'tempo']


def test_liczy_tylko_wspolne_miesiace():
    errors = _errors([(50, 30)] * 6)
    errors['2026-01'] = {'tempo': 50}
    assert fm.choose(errors, 'tempo')[0] == 'tempo'


# ── cena ─────────────────────────────────────────────────────────────────────

def test_ceny_z_faktur_sprzed_miesiaca():
    stored = {f'2026-{m:02d}': _inv(invoice_number=f'F/{m}', energy_sale_gross_pln=50.0 + 10 * m)
              for m in range(1, 5)}
    out = fm.price_candidates(stored, '2026-04', _module(), None, 100.0)
    assert out['last_invoice'] == pytest.approx(0.80)        # marzec; kwiecień jeszcze nieznany
    assert out['avg3'] == pytest.approx(0.70)
    assert fm.price_candidates(stored, '2026-03', _module(), None, 100.0)['avg3'] is None


def test_cena_z_cennika_wymaga_stref():
    module = _module()
    record = _records()[0]
    assert fm.tariff_price(module, '2026-03', record, 300.0) is None      # G12w bez podziału
    record.purchased_kwh_peak, record.purchased_kwh_offpeak = 100.0, 200.0
    assert 0.3 < fm.tariff_price(module, '2026-03', record, 300.0) < 2.0


# ── ocena, wybór i tryb ──────────────────────────────────────────────────────

def _year():
    """Rok 2025: dwa razy więcej poboru niż 2026, ten sam kształt z dołkiem w drugiej połowie
    miesiąca — tempo zawyża, kształt trafia."""
    def value(d):
        base = 10.0 if d.day <= calendar.monthrange(d.year, d.month)[1] // 2 else 4.0
        return base * (2 if d.year == 2025 else 1)
    days = _daily(end=date(2026, 8, 31), value=value)
    stored = {}
    for m in range(1, 9):
        ym = f'2026-{m:02d}'
        kwh = sum(rows[0][2] for k, rows in days.items() if k.startswith(ym))
        stored[ym] = _inv(invoice_number=f'F/{ym}', imported_kwh=kwh,
                          energy_sale_gross_pln=round(kwh * 0.6, 2))
    return days, stored


def test_ocena_wybiera_metode_i_tlumaczy():
    days, stored = _year()
    report = fm.evaluate(stored, days, _module(), 'auto')
    slot = report['kwh']['8-17']
    assert slot['selected'] == slot['auto'] == 'shape'
    assert slot['since'] == '2026-07'       # styczeń bez grudnia 2024: kształt od lutego
    assert slot['errors']['shape'] < slot['errors']['tempo']
    assert report['price']['selected'] == 'last_invoice'
    assert any('kształt z zeszłego roku' in line for line in report['conclusions'])
    assert report['history'][0]['slot'] == 'kwh'


def test_tryb_po_staremu():
    days, stored = _year()
    report = fm.evaluate(stored, days, _module(), 'fixed')
    assert report['mode'] == 'fixed'
    assert all(s['selected'] == 'tempo' for s in report['kwh'].values())
    assert report['kwh']['8-17']['auto'] == 'shape'


def test_tryb_zapisany_w_pliku(tmp_path):
    path = tmp_path / 'h.json'
    assert fh.load_mode(path) == 'auto'
    fh.set_mode(path, 'fixed')
    assert fh.load_mode(path) == 'fixed'
    fh.record(path, {'billing_ym': '2026-02', 'date': '2026-02-15'})
    assert fh.load_mode(path) == 'fixed'


# ── zastosowanie do prognozy ─────────────────────────────────────────────────

def _next(**over):
    base = {'billing_ym': '2026-03', 'kwh': 310.0, 'kwh_to_date': 100.0, 'days': 10,
            'price_per_kwh': 0.6, 'basis_ym': '2026-03'}
    base.update(over)
    return base


def _selection(kwh='shape', price='last_invoice'):
    return {'kwh': {b: {'selected': kwh} for b in fm.BUCKET_NAMES}, 'price': {'selected': price}}


def test_wybrana_metoda_daje_nadpisanie():
    days = _daily(value=lambda d: 20.0 if d.year == 2025 else 10.0)
    kwargs, meta = fm.overrides(_next(), date(2026, 3, 10), _selection(), days, _stored(),
                                _module(), None)
    assert kwargs == {'kwh_projection': pytest.approx(310.0)}
    assert meta['methods'] == {'kwh': 'shape', 'price': 'last_invoice'}
    assert meta['method_fallback'] == []
    assert set(meta['alternatives']['kwh']) == set(fm.KWH_METHODS)


def test_brak_danych_dla_wybranej_to_stara_metoda():
    days = _daily(start=date(2026, 1, 1))
    kwargs, meta = fm.overrides(_next(), date(2026, 3, 10), _selection(price='tariff'), days,
                                _stored(), _module(), None)
    assert kwargs == {}
    assert meta['methods'] == {'kwh': 'tempo', 'price': 'last_invoice'}
    assert meta['method_fallback'] == ['kwh', 'price']


def test_zamkniety_miesiac_nie_ma_prognozy_zuzycia():
    kwargs, meta = fm.overrides(_next(days=None), date(2026, 4, 5), _selection(), _daily(),
                                _stored(), _module(), None)
    assert kwargs == {}
    assert meta['alternatives']['kwh'] == {} and meta['method_fallback'] == []


def test_nadpisania_w_depozycie():
    args = (_records(), _stored())
    kw = {'today': date(2026, 4, 10), 'issue_dates': _issued()}
    base = deposit.calculate(*args, **kw).next_invoice
    assert deposit.calculate(*args, kwh_projection=None, price_override=None,
                             **kw).next_invoice == base
    changed = deposit.calculate(*args, price_override=1.0, **kw).next_invoice
    assert changed['price_per_kwh'] == 1.0
    assert changed['energy_cost_proj'] == changed['kwh']


def test_nierozliczona_czesc_dzisiejszego_dnia():
    days, day = _daily(), date(2026, 3, 10)
    full = fm.kwh_projections(days, day, 100.0)
    morning = fm.kwh_projections(days, day, 90.0, today_left=1.0)
    assert morning['week'] == pytest.approx(full['week'])
    assert morning['shape'] == pytest.approx(full['shape'])
    assert morning['tempo'] == pytest.approx(279.0)


def test_cena_z_cennika_dla_wybranego_zuzycia(monkeypatch):
    seen = []
    monkeypatch.setattr(fm, 'tariff_price',
                        lambda module, ym, record, kwh: seen.append(kwh) or 100.0 / kwh)
    days = _daily(value=lambda d: 20.0 if d.year == 2025 else 10.0)
    kwargs, _meta = fm.overrides(_next(kwh=600.0), date(2026, 3, 10),
                                 _selection(price='tariff'), days, _stored(), _module(), None)
    assert kwargs['price_override'] == pytest.approx(100.0 / kwargs['kwh_projection'], abs=1e-4)


def test_api_przelacza_tryb(monkeypatch):
    from pv_roi_tracker import web

    client = web.app.test_client()
    monkeypatch.setattr(web, '_forecast_method_callback', None)
    assert client.post('/api/forecast_method', json={'mode': 'auto'}).status_code == 503
    modes = []
    web.set_forecast_method_callback(modes.append)
    assert client.post('/api/forecast_method', json={'mode': 'fixed'}).get_json() == {'ok': True}
    assert client.post('/api/forecast_method', json={'mode': 'x'}).status_code == 400
    assert client.post('/api/forecast_method', data='x').status_code == 400
    assert modes == ['fixed']
