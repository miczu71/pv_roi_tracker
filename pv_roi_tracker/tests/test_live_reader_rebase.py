"""
Tests for the v0.35.0 kWh-rebase in live_reader.py (revised design):

  - get_energy_dashboard_sources() parses HA's energy/get_prefs WS reply into
    role-lists, with per-role fallback if a role has nothing configured or
    the whole call fails.
  - _build_record always derives self_consumed_kwh/consumed_kwh (no more
    "measured self-use" concept — this installation has no independent
    whole-house meter, see balance.py) and ratio-splits an authoritative
    import total across zones.
  - read_month_from_statistics resolves entities dynamically instead of
    reading hardcoded names, summing multi-entity roles.
  - read_current_month corrects produced/exported/imported against the
    dashboard-resolved lifetime meters (with graceful fallback to the old
    live REST reads if that extra call fails).
  - a negative LTS 'change' is rejected, not silently coerced.

See docs/pv_roi_energy_rebase (plan) and test_timezone_fix.py (older
_build_record / read_current_month coverage, preserved with the `consumed`
parameter removed to match the new signature).
"""
from __future__ import annotations

import logging
from datetime import date
from unittest.mock import patch

import pytest

import pv_roi_tracker.live_reader as lr


# ── get_energy_dashboard_sources ─────────────────────────────────────────────

def _fake_ws_reply(energy_sources):
    """Build the two messages _ws_connect_authed + energy/get_prefs expect,
    consumed via a fake connection object."""
    class _FakeWS:
        def __init__(self):
            self._sent = []
            self.closed = False

        def send(self, payload):
            self._sent.append(payload)

        def recv(self):
            import json
            return json.dumps({'success': True, 'result': {'energy_sources': energy_sources}})

        def close(self):
            self.closed = True

    return _FakeWS()


def test_get_energy_dashboard_sources_parses_real_config_shape():
    """Reproduces this installation's actual ha_manage_energy_prefs shape:
    one solar entry, one battery entry, three grid entries (one dead 'from'
    with a live 'to', two live 'from'-only peak/offpeak entries)."""
    energy_sources = [
        {'type': 'solar', 'stat_energy_from': 'sensor.energy_pv'},
        {'type': 'battery', 'stat_energy_from': 'sensor.battery_total_discharge',
         'stat_energy_to': 'sensor.battery_total_charge'},
        {'type': 'grid', 'stat_energy_from': 'sensor.energy_history_archive',
         'stat_energy_to': 'sensor.power_meter_exported'},
        {'type': 'grid', 'stat_energy_from': 'sensor.daily_energy_peak', 'stat_energy_to': None},
        {'type': 'grid', 'stat_energy_from': 'sensor.daily_energy_offpeak', 'stat_energy_to': None},
    ]
    lr._energy_prefs_cache = None
    with patch.object(lr, '_ws_connect_authed', return_value=_fake_ws_reply(energy_sources)):
        result = lr.get_energy_dashboard_sources()
    assert result['solar'] == ['sensor.energy_pv']
    assert result['grid_export'] == ['sensor.power_meter_exported']
    assert set(result['grid_import']) == {
        'sensor.energy_history_archive', 'sensor.daily_energy_peak', 'sensor.daily_energy_offpeak'}
    assert result['battery_charge'] == ['sensor.battery_total_charge']
    assert result['battery_discharge'] == ['sensor.battery_total_discharge']
    lr._energy_prefs_cache = None  # don't leak into other tests


def test_get_energy_dashboard_sources_falls_back_on_ws_failure():
    lr._energy_prefs_cache = None
    with patch.object(lr, '_ws_connect_authed', side_effect=RuntimeError('no route to host')):
        result = lr.get_energy_dashboard_sources()
    assert result == lr._FALLBACK_ENERGY_SOURCES
    lr._energy_prefs_cache = None


def test_get_energy_dashboard_sources_falls_back_per_role_when_unconfigured():
    """Only solar configured — grid/battery roles fall back individually,
    not the whole result."""
    energy_sources = [{'type': 'solar', 'stat_energy_from': 'sensor.energy_pv'}]
    lr._energy_prefs_cache = None
    with patch.object(lr, '_ws_connect_authed', return_value=_fake_ws_reply(energy_sources)):
        result = lr.get_energy_dashboard_sources()
    assert result['solar'] == ['sensor.energy_pv']
    assert result['grid_import'] == lr._FALLBACK_ENERGY_SOURCES['grid_import']
    assert result['battery_charge'] == lr._FALLBACK_ENERGY_SOURCES['battery_charge']
    lr._energy_prefs_cache = None


def test_get_energy_dashboard_sources_caches_result():
    energy_sources = [{'type': 'solar', 'stat_energy_from': 'sensor.energy_pv'}]
    lr._energy_prefs_cache = None
    with patch.object(lr, '_ws_connect_authed', return_value=_fake_ws_reply(energy_sources)) as mock_ws:
        lr.get_energy_dashboard_sources()
        lr.get_energy_dashboard_sources()  # second call must not reconnect
    assert mock_ws.call_count == 1
    lr._energy_prefs_cache = None


def test_get_energy_dashboard_sources_force_refresh_bypasses_cache():
    energy_sources = [{'type': 'solar', 'stat_energy_from': 'sensor.energy_pv'}]
    lr._energy_prefs_cache = None
    with patch.object(lr, '_ws_connect_authed', return_value=_fake_ws_reply(energy_sources)) as mock_ws:
        lr.get_energy_dashboard_sources()
        lr.get_energy_dashboard_sources(force_refresh=True)
    assert mock_ws.call_count == 2
    lr._energy_prefs_cache = None


# ── _sum_role_month ───────────────────────────────────────────────────────────

def test_sum_role_month_sums_available_entities():
    vals = {'sensor.a': 10.0, 'sensor.b': 20.0}
    assert lr._sum_role_month(vals, ['sensor.a', 'sensor.b']) == pytest.approx(30.0)


def test_sum_role_month_partial_read_still_sums():
    """One entity missing (None) — sum what's available, don't fail the whole
    role, matching how the Energy Dashboard itself behaves."""
    vals = {'sensor.a': 10.0, 'sensor.b': None}
    assert lr._sum_role_month(vals, ['sensor.a', 'sensor.b']) == pytest.approx(10.0)


def test_sum_role_month_none_when_all_missing():
    vals = {'sensor.a': None}
    assert lr._sum_role_month(vals, ['sensor.a']) is None


def test_sum_role_month_none_for_empty_entity_list():
    assert lr._sum_role_month({}, []) is None


def test_sum_role_month_warn_missing_logs_once_per_entity(caplog):
    lr._warned_missing_entities.clear()
    vals = {'sensor.a': 10.0}
    with caplog.at_level(logging.WARNING, logger='pv_roi_tracker.live_reader'):
        assert lr._sum_role_month(vals, ['sensor.a', 'sensor.b'], warn_missing=True) == pytest.approx(10.0)
        assert lr._sum_role_month(vals, ['sensor.a', 'sensor.b'], warn_missing=True) == pytest.approx(10.0)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING and 'sensor.b' in r.getMessage()]
    assert len(warnings) == 1


def test_sum_role_month_no_warning_without_warn_missing(caplog):
    lr._warned_missing_entities.clear()
    with caplog.at_level(logging.WARNING, logger='pv_roi_tracker.live_reader'):
        assert lr._sum_role_month({'sensor.a': 10.0}, ['sensor.a', 'sensor.b']) == pytest.approx(10.0)
    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


def test_sum_role_month_all_missing_returns_none_without_warning(caplog):
    lr._warned_missing_entities.clear()
    with caplog.at_level(logging.WARNING, logger='pv_roi_tracker.live_reader'):
        assert lr._sum_role_month({'sensor.a': None}, ['sensor.a'], warn_missing=True) is None
    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


# ── _build_record: always-derived self_consumed/consumed ────────────────────

def test_build_record_derives_self_consumed_and_consumed():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=867.11, exported=431.56,
            peak=4.53, offpeak=79.79, arb_kwh=None, rcem_price=0.35,
            imported=84.65,
        )
    assert rec.self_consumed_kwh == pytest.approx(867.11 - 431.56)
    assert rec.self_consumed_source == 'derived'
    assert rec.consumed_kwh == pytest.approx((867.11 - 431.56) + 84.65)


def test_build_record_consumed_none_without_imported():
    """No independent consumed sensor exists anymore — without `imported`,
    consumed_kwh must be None, not silently wrong."""
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=867.11, exported=431.56,
            peak=4.53, offpeak=79.79, arb_kwh=None, rcem_price=0.35,
        )
    assert rec.consumed_kwh is None


def test_build_record_stores_cross_family_produced():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=643.98, exported=307.0,
            peak=4.53, offpeak=79.79, arb_kwh=None, rcem_price=0.35,
            cross_family_produced_kwh=685.53,
        )
    assert rec.cross_family_produced_kwh == pytest.approx(685.53)
    assert rec.balance_residual_kwh == pytest.approx(abs(643.98 - 685.53), abs=0.01)


# ── _build_record: authoritative import ratio-split (unchanged from before) ─

def test_build_record_ratio_splits_authoritative_import():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=867.11, exported=431.56,
            peak=4.53, offpeak=79.79, arb_kwh=None, rcem_price=0.35,
            imported=84.65,
        )
    assert rec.purchased_kwh == pytest.approx(84.65)
    assert rec.purchased_kwh_peak + rec.purchased_kwh_offpeak == pytest.approx(84.65, abs=0.01)


def test_build_record_without_imported_keeps_old_half_sum_behavior():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=867.11, exported=431.56,
            peak=4.53, offpeak=None, arb_kwh=None, rcem_price=0.35,
        )
    assert rec.purchased_kwh == pytest.approx(4.53)
    assert rec.purchased_kwh_offpeak is None


# ── _fetch_lifetime_month_stats: negative change rejected, zero preserved ───

def test_fetch_lifetime_month_stats_rejects_negative_change():
    with patch.object(lr, 'get_ha_monthly_stats',
                      return_value={'sensor.x': {'2026-07': -148.06}}):
        result = lr._fetch_lifetime_month_stats(2026, 7, ['sensor.x'])
    assert result['sensor.x'] is None


def test_fetch_lifetime_month_stats_preserves_genuine_zero():
    with patch.object(lr, 'get_ha_monthly_stats',
                      return_value={'sensor.x': {'2026-07': 0.0}}):
        result = lr._fetch_lifetime_month_stats(2026, 7, ['sensor.x'])
    assert result['sensor.x'] == 0.0


# ── read_month_from_statistics: dynamic entity resolution ───────────────────

def _fixed_sources():
    return {
        'solar': ['sensor.energy_pv'],
        'grid_export': ['sensor.power_meter_exported'],
        'grid_import': ['sensor.daily_energy_peak', 'sensor.daily_energy_offpeak'],
        'battery_charge': ['sensor.battery_total_charge'],
        'battery_discharge': ['sensor.battery_total_discharge'],
    }


def test_read_month_from_statistics_uses_dashboard_resolved_entities():
    """Reproduces the confirmed measurement: dashboard-family produced
    (energy_pv, 643.98) differs from template-family (inverter_total_yield,
    685.53) for March 2026 — both must be captured on the record."""
    lts_values = {
        'sensor.energy_pv':                  {'2026-03': 643.98},
        'sensor.power_meter_exported':        {'2026-03': 307.0},
        'sensor.daily_energy_peak':           {'2026-03': 20.0},
        'sensor.daily_energy_offpeak':        {'2026-03': 15.0},
        'sensor.battery_total_charge':        {'2026-03': 100.0},
        'sensor.battery_total_discharge':     {'2026-03': 95.0},
        lr._ZONE_PEAK_METER:                  {'2026-03': 20.0},
        lr._ZONE_OFFPEAK_METER:               {'2026-03': 15.0},
        lr._TEMPLATE_PRODUCED_METER:          {'2026-03': 685.53},
    }
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, 'get_ha_monthly_stats',
                    side_effect=lambda entity_ids, start_month=None, end_month=None:
                        {eid: lts_values.get(eid, {}) for eid in entity_ids}),
    ):
        rec = lr.read_month_from_statistics(2026, 3, rcem_price=0.35)
    assert rec is not None
    assert rec.produced_kwh == pytest.approx(643.98)
    assert rec.exported_kwh == pytest.approx(307.0)
    assert rec.purchased_kwh == pytest.approx(35.0)  # 20+15
    assert rec.battery_charge_kwh == pytest.approx(100.0)
    assert rec.battery_discharge_kwh == pytest.approx(95.0)
    assert rec.cross_family_produced_kwh == pytest.approx(685.53)
    assert rec.source == 'lts'
    # Reproduces the confirmed ~6.45% cross-family divergence for March 2026.
    assert rec.balance_residual_kwh == pytest.approx(41.55, abs=0.01)


def test_read_month_from_statistics_none_when_solar_missing():
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, 'get_ha_monthly_stats',
                    side_effect=lambda entity_ids, start_month=None, end_month=None: {eid: {} for eid in entity_ids}),
    ):
        rec = lr.read_month_from_statistics(2026, 3, rcem_price=0.35)
    assert rec is None


def test_read_month_from_statistics_sums_g13_zone_meters():
    """Od 05.11.2026 bieżący pobór liczy licznik g13_energia (3 strefy); stare
    liczniki są zamrożone. peak = stary peak + morning_peak + evening_peak,
    offpeak = stary offpeak + other."""
    lts_values = {
        'sensor.energy_pv':                  {'2026-03': 643.98},
        'sensor.power_meter_exported':        {'2026-03': 307.0},
        'sensor.daily_energy_peak':           {'2026-03': 20.0},
        'sensor.daily_energy_offpeak':        {'2026-03': 15.0},
        'sensor.battery_total_charge':        {'2026-03': 100.0},
        'sensor.battery_total_discharge':     {'2026-03': 95.0},
        'sensor.g13_energia_morning_peak':    {'2026-03': 3.0},
        'sensor.g13_energia_evening_peak':    {'2026-03': 2.0},
        'sensor.g13_energia_other':           {'2026-03': 5.0},
        lr._TEMPLATE_PRODUCED_METER:          {'2026-03': 685.53},
    }
    # Po E2 panel Energia ma nowe liczniki w grid_import — suma importu jest autorytatywna
    # dla _build_record (dzieli ją proporcją stref), więc musi je zawierać.
    sources = _fixed_sources()
    sources['grid_import'] = sources['grid_import'] + [
        'sensor.g13_energia_morning_peak', 'sensor.g13_energia_evening_peak',
        'sensor.g13_energia_other',
    ]
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=sources),
        patch.object(lr, 'get_ha_monthly_stats',
                    side_effect=lambda entity_ids, start_month=None, end_month=None:
                        {eid: lts_values.get(eid, {}) for eid in entity_ids}),
    ):
        rec = lr.read_month_from_statistics(2026, 3, rcem_price=0.35)
    assert rec is not None
    assert rec.purchased_kwh_peak == pytest.approx(25.0)    # 20 + 3 + 2
    assert rec.purchased_kwh_offpeak == pytest.approx(20.0)  # 15 + 5


def test_zone_sum_ignores_missing_g13_meters():
    """Brak encji g13_energia (przed E2 / przed 05.11.2026) jest pomijany:
    wynik jak dotychczas, bez zerowania i bez wyjątku."""
    lts_values = {
        'sensor.energy_pv':                  {'2026-03': 643.98},
        'sensor.power_meter_exported':        {'2026-03': 307.0},
        'sensor.daily_energy_peak':           {'2026-03': 20.0},
        'sensor.daily_energy_offpeak':        {'2026-03': 15.0},
        'sensor.battery_total_charge':        {'2026-03': 100.0},
        'sensor.battery_total_discharge':     {'2026-03': 95.0},
        lr._TEMPLATE_PRODUCED_METER:          {'2026-03': 685.53},
    }
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, 'get_ha_monthly_stats',
                    side_effect=lambda entity_ids, start_month=None, end_month=None:
                        {eid: lts_values.get(eid, {}) for eid in entity_ids}),
    ):
        rec = lr.read_month_from_statistics(2026, 3, rcem_price=0.35)
    assert rec is not None
    assert rec.purchased_kwh_peak == pytest.approx(20.0)
    assert rec.purchased_kwh_offpeak == pytest.approx(15.0)


# ── read_current_month: dashboard correction with graceful fallback ────────

def test_read_current_month_corrects_produced_exported_from_dashboard_sources():
    states = {
        'sensor.inverter_yield_monthly': 200.0,               # provisional, will be overridden
        'sensor.power_meter_exported_energy_monthly': 80.0,   # provisional, will be overridden
        'sensor.battery_grid_charge_off_peak_monthly': 5.0,
    }
    lts_values = {
        'sensor.energy_pv': 210.0,
        'sensor.power_meter_exported': 82.0,
        'sensor.daily_energy_peak': 20.0,
        'sensor.daily_energy_offpeak': 15.0,
        'sensor.battery_total_charge': 30.0,
        'sensor.battery_total_discharge': 28.0,
        lr._TEMPLATE_PRODUCED_METER: 225.0,
    }
    with (
        patch.object(lr, '_get_state', side_effect=lambda eid: states.get(eid, None)),
        patch.object(lr, '_solcast_month_projection', return_value=None),
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, '_fetch_lifetime_month_stats', return_value=lts_values),
        patch('pv_roi_tracker.live_reader.date') as mock_date,
    ):
        mock_date.today.return_value = date(2026, 7, 15)
        result = lr.read_current_month(rcem_price=None)
    assert result is not None
    assert result.produced_kwh == pytest.approx(210.0)   # dashboard-corrected, not the provisional 200.0
    assert result.exported_kwh == pytest.approx(82.0)     # dashboard-corrected, not the provisional 80.0
    # Regression: peak/offpeak must come from the LTS (month-integrated)
    # values, not a raw REST read of the daily-cycle zone sensors — those
    # reset every day and would silently understate the month-to-date split.
    assert result.purchased_kwh_peak == pytest.approx(20.0)
    assert result.purchased_kwh_offpeak == pytest.approx(15.0)
    assert result.cross_family_produced_kwh == pytest.approx(225.0)
    assert result.source == 'live'


def test_read_current_month_falls_back_when_dashboard_correction_unavailable():
    """If the supplementary LTS call fails (empty dict, e.g. WS/recorder
    hiccup), produced/exported fall back to the old provisional REST-read,
    so the poll does not fail. peak/offpeak have no REST fallback (the
    sensor.monthly_energy_* meters are frozen since G13), so they stay None."""
    states = {
        'sensor.inverter_yield_monthly': 200.0,
        'sensor.power_meter_exported_energy_monthly': 80.0,
        'sensor.battery_grid_charge_off_peak_monthly': 5.0,
    }
    with (
        patch.object(lr, '_get_state', side_effect=lambda eid: states.get(eid, None)),
        patch.object(lr, '_solcast_month_projection', return_value=None),
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, '_fetch_lifetime_month_stats', return_value={}),
        patch('pv_roi_tracker.live_reader.date') as mock_date,
    ):
        mock_date.today.return_value = date(2026, 7, 15)
        result = lr.read_current_month(rcem_price=None)
    assert result is not None
    assert result.produced_kwh == pytest.approx(200.0)   # old provisional value, unchanged
    assert result.exported_kwh == pytest.approx(80.0)    # old provisional value, unchanged
    assert result.purchased_kwh_peak is None
    assert result.purchased_kwh_offpeak is None
    assert result.cross_family_produced_kwh is None


def _g13_current_month_sources():
    """Źródła jak po 05.11.2026 bez importu z sieci (imported=None)."""
    sources = _fixed_sources()
    sources['grid_import'] = []
    return sources


def test_read_current_month_sums_g13_zone_meters_with_legacy():
    """Od G13 peak = stary daily_energy_peak + morning_peak + evening_peak,
    offpeak = stary daily_energy_offpeak + g13_energia_other."""
    lts_values = {
        'sensor.energy_pv': 210.0,
        'sensor.power_meter_exported': 82.0,
        lr._ZONE_PEAK_METER: 10.0,
        'sensor.g13_energia_morning_peak': 2.0,
        'sensor.g13_energia_evening_peak': 3.0,
        lr._ZONE_OFFPEAK_METER: 5.0,
        'sensor.g13_energia_other': 4.0,
        lr._TEMPLATE_PRODUCED_METER: 225.0,
    }
    with (
        patch.object(lr, '_get_state', side_effect=lambda eid: {
            'sensor.inverter_yield_monthly': 200.0,
            'sensor.power_meter_exported_energy_monthly': 80.0,
            'sensor.battery_grid_charge_off_peak_monthly': 5.0,
        }.get(eid)),
        patch.object(lr, '_solcast_month_projection', return_value=None),
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_g13_current_month_sources()),
        patch.object(lr, '_fetch_lifetime_month_stats', return_value=lts_values),
        patch('pv_roi_tracker.live_reader.date') as mock_date,
    ):
        mock_date.today.return_value = date(2026, 11, 6)
        result = lr.read_current_month(rcem_price=None)
    assert result is not None
    assert result.purchased_kwh_peak == pytest.approx(15.0)   # 10 + 2 + 3
    assert result.purchased_kwh_offpeak == pytest.approx(9.0)  # 5 + 4


def test_read_current_month_none_peak_offpeak_when_lts_empty_warns(caplog):
    lr._warned_missing_entities.clear()
    with (
        patch.object(lr, '_get_state', side_effect=lambda eid: {
            'sensor.inverter_yield_monthly': 200.0,
            'sensor.power_meter_exported_energy_monthly': 80.0,
        }.get(eid)),
        patch.object(lr, '_solcast_month_projection', return_value=None),
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_g13_current_month_sources()),
        patch.object(lr, '_fetch_lifetime_month_stats', return_value={}),
        patch('pv_roi_tracker.live_reader.date') as mock_date,
        caplog.at_level(logging.WARNING, logger='pv_roi_tracker.live_reader'),
    ):
        mock_date.today.return_value = date(2026, 11, 6)
        result = lr.read_current_month(rcem_price=None)
    assert result is not None
    assert result.purchased_kwh_peak is None
    assert result.purchased_kwh_offpeak is None
    assert any('brak LTS peak/offpeak' in r.getMessage() for r in caplog.records)


# ── get_energy_window: peak/offpeak zone sums include G13 meters ──────────────

def _window_data(series: dict) -> dict:
    """series: {entity_id: [change, ...]} → shape returned by _ws_statistics."""
    return {eid: [{'start': f'2026-11-0{i + 1}T00:00:00+01:00', 'change': c}
                  for i, c in enumerate(changes)]
            for eid, changes in series.items()}


def test_get_energy_window_zone_sums_include_g13_meters():
    data = _window_data({
        lr._ZONE_PEAK_METER: [4.0, 1.0],
        'sensor.g13_energia_morning_peak': [2.0],
        'sensor.g13_energia_evening_peak': [3.0],
        lr._ZONE_OFFPEAK_METER: [5.0],
        'sensor.g13_energia_other': [4.0],
    })
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, '_ws_statistics', side_effect=lambda *a, **k: data),
    ):
        win = lr.get_energy_window(date(2026, 11, 1), date(2026, 11, 3))
    assert win['peak'] == pytest.approx(10.0)    # 5 + 2 + 3
    assert win['offpeak'] == pytest.approx(9.0)  # 5 + 4


def test_get_energy_window_offpeak_without_g13_other_uses_legacy_only():
    data = _window_data({
        lr._ZONE_OFFPEAK_METER: [5.0],
    })
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, '_ws_statistics', side_effect=lambda *a, **k: data),
    ):
        win = lr.get_energy_window(date(2026, 11, 1), date(2026, 11, 3))
    assert win['offpeak'] == pytest.approx(5.0)


def test_get_energy_window_skips_negative_change():
    data = _window_data({
        lr._ZONE_OFFPEAK_METER: [5.0, -7.0],
        'sensor.g13_energia_other': [4.0],
    })
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, '_ws_statistics', side_effect=lambda *a, **k: data),
    ):
        win = lr.get_energy_window(date(2026, 11, 1), date(2026, 11, 3))
    assert win['offpeak'] == pytest.approx(9.0)  # -7 pominięte


@pytest.mark.parametrize('with_price,discharge,expected', [
    (True, 9.0, pytest.approx(-10.0 * 0.5 + 9.0 * 1.0)),
    (False, 9.0, None),
    (True, None, None),   # brak danych jednej roli = brak wyceny, nie fałszywa strata
])
def test_get_energy_window_battery_effect(with_price, discharge, expected):
    from datetime import datetime
    def rows(hour, change):
        return [{'start': datetime(2026, 11, 1, hour).timestamp() * 1000, 'change': change}]
    src = _fixed_sources()
    data = {src['solar'][0]: rows(3, 0.0), src['grid_export'][0]: rows(3, 0.0),
            src['battery_charge'][0]: rows(3, 10.0)}
    if discharge is not None:
        data[src['battery_discharge'][0]] = rows(18, discharge)
    with (
        patch.object(lr, 'get_energy_dashboard_sources', return_value=src),
        patch.object(lr, '_ws_statistics', return_value=data),
    ):
        win = lr.get_energy_window(date(2026, 11, 1), date(2026, 11, 3),
                                   price_at=_bat_price if with_price else None)
    assert win['battery_effect'] == expected


def test_build_record_uses_zone_priced_sc_when_given():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=867.11, exported=431.56,
            peak=4.53, offpeak=79.79, arb_kwh=None, rcem_price=0.35,
            imported=84.65, sc_savings_pln=123.45, sc_pricing='hourly_zone',
        )
    assert rec.self_consumed_savings_pln == 123.45
    assert rec.sc_pricing == 'hourly_zone'


def test_build_record_without_zone_priced_sc_keeps_monthly_avg_formula():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=867.11, exported=431.56,
            peak=4.53, offpeak=79.79, arb_kwh=None, rcem_price=0.35,
            imported=84.65,
        )
    assert rec.sc_pricing is None
    assert rec.self_consumed_savings_pln == round(rec.self_consumed_kwh * rec.buy_price_pln_kwh, 2)


def test_zone_priced_sc_success_returns_pln_and_hourly_tag():
    sources = {'solar': ['sensor.solar'], 'grid_export': ['sensor.export']}

    def fake_role(entity_ids, year, month):
        if not entity_ids:
            return {}  # role baterii nieskonfigurowane w `sources`
        if entity_ids == ['sensor.solar']:
            return {'2026-07-01T10': 2.0}
        return {'2026-07-01T10': 0.5}

    with patch.object(lr, 'get_hourly_role_kwh', side_effect=fake_role):
        assert lr._zone_priced_sc(2026, 7, sources, lambda h: 0.8) == (1.2, 'hourly_zone', None, None)


def test_zone_priced_sc_empty_production_falls_back_to_monthly_avg():
    sources = {'solar': ['sensor.solar'], 'grid_export': ['sensor.export']}
    with patch.object(lr, 'get_hourly_role_kwh', return_value={}):
        assert lr._zone_priced_sc(2026, 7, sources, lambda h: 0.8) == (None, 'monthly_avg', None, None)


def test_zone_priced_sc_without_price_at_returns_none_none():
    sources = {'solar': ['sensor.solar'], 'grid_export': ['sensor.export']}
    assert lr._zone_priced_sc(2026, 7, sources, None) == (None, None, None, None)


def test_get_hourly_role_kwh_sums_entities_and_skips_negative():
    from datetime import datetime as _dtt
    h10 = _dtt(2026, 7, 1, 10).timestamp() * 1000
    h11 = _dtt(2026, 7, 1, 11).timestamp() * 1000
    h12 = _dtt(2026, 7, 1, 12).timestamp() * 1000
    data = {
        'sensor.a': [{'start': h10, 'change': 1.0}, {'start': h11, 'change': 0.5}],
        'sensor.b': [{'start': h10, 'change': 2.0}, {'start': h12, 'change': -1.0}],
    }
    with patch.object(lr, '_ws_statistics', return_value=data) as ws:
        out = lr.get_hourly_role_kwh(['sensor.a', 'sensor.b'], 2026, 7)
    assert out == {'2026-07-01T10': pytest.approx(3.0), '2026-07-01T11': pytest.approx(0.5)}
    from datetime import timezone as _tz
    expected_start = _dtt(2026, 7, 1).astimezone().astimezone(_tz.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')
    assert ws.call_args.args[1] == expected_start


def test_get_hourly_role_kwh_empty_on_ws_error():
    with patch.object(lr, '_ws_statistics', side_effect=RuntimeError('ws down')):
        assert lr.get_hourly_role_kwh(['sensor.a'], 2026, 7) == {}


def test_get_hourly_role_kwh_empty_entities_returns_empty_without_call():
    with patch.object(lr, '_ws_statistics') as ws:
        assert lr.get_hourly_role_kwh([], 2026, 7) == {}
    ws.assert_not_called()


# ── Arbitraż baterii: chwilowe `unavailable` sensora nie zeruje wkładu miesiąca ──

_ARB_ENTITY = 'sensor.battery_grid_charge_off_peak_monthly'


def _read_current_month_with_arb(rest_arb, lts_arb, fallback_state=None):
    """read_current_month z podanym odczytem REST i LTS sensora arbitrażu (None = brak)."""
    states = {
        'sensor.inverter_yield_monthly': 200.0,
        'sensor.power_meter_exported_energy_monthly': 80.0,
        _ARB_ENTITY: rest_arb,
        'sensor.battery_arbitrage_savings_monthly': fallback_state,
    }
    lts_values = {
        'sensor.energy_pv': 210.0,
        'sensor.power_meter_exported': 82.0,
        'sensor.daily_energy_peak': 20.0,
        'sensor.daily_energy_offpeak': 15.0,
        lr._TEMPLATE_PRODUCED_METER: 225.0,
        _ARB_ENTITY: lts_arb,
    }
    with (
        patch.object(lr, '_get_state', side_effect=lambda eid: states.get(eid)),
        patch.object(lr, '_solcast_month_projection', return_value=None),
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, '_fetch_lifetime_month_stats', return_value=lts_values),
        patch('pv_roi_tracker.live_reader.date') as mock_date,
    ):
        mock_date.today.return_value = date(2026, 11, 17)
        return lr.read_current_month(rcem_price=None, peak_gross=1.0, offpeak_gross=0.5)


def test_read_current_month_arbitrage_survives_transient_unavailable_rest():
    """Regresja 17.11 16:18: REST arb=None (sensor migał unavailable), a zapasowy
    sensor też unavailable → arbitraż spadał do None (=0 w sumie ROI, −34 PLN)."""
    live = _read_current_month_with_arb(rest_arb=45.83, lts_arb=45.83)
    glitch = _read_current_month_with_arb(rest_arb=None, lts_arb=45.83)
    assert live.battery_arbitrage_savings_pln is not None
    assert glitch.battery_arbitrage_savings_pln == pytest.approx(live.battery_arbitrage_savings_pln)


def test_read_current_month_arbitrage_prefers_lts_over_wrong_semantics_sensor():
    """Gdy REST=None, a LTS ma wartość, zapasowy sensor (inna semantyka) nie jest użyty."""
    result = _read_current_month_with_arb(rest_arb=None, lts_arb=10.0, fallback_state=999.0)
    assert result.battery_arbitrage_savings_pln == pytest.approx(10.0 * (1.0 * lr._BATTERY_RT_EFF - 0.5), abs=0.01)


# ── _build_record: purchased_kwh_zones ──────────────────────────────────────

def _build_zones(zone_kwh, imported):
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        return lr._build_record(
            year=2026, month=12, produced=100.0, exported=10.0,
            peak=30.0, offpeak=70.0, arb_kwh=None, rcem_price=0.35,
            imported=imported, zone_kwh=zone_kwh,
        )


def test_build_record_g13_zones_scaled_to_imported():
    rec = _build_zones({'peak': 0.0, 'offpeak': 0.0, 'morning_peak': 10.0,
                        'evening_peak': 20.0, 'other': 70.0}, imported=105.0)
    assert rec.purchased_kwh_zones == {'morning_peak': 10.5, 'evening_peak': 21.0, 'other': 73.5}


def test_build_record_mixed_month_zones_sum_exactly_to_imported():
    rec = _build_zones({'peak': 33.0, 'offpeak': 33.0, 'morning_peak': 33.0}, imported=100.0)
    assert set(rec.purchased_kwh_zones) == {'peak', 'offpeak', 'morning_peak'}
    assert round(sum(rec.purchased_kwh_zones.values()), 3) == 100.0


def test_build_record_zones_raw_without_imported():
    rec = _build_zones({'morning_peak': 10.12345, 'other': 5.0, 'evening_peak': 0.0}, imported=None)
    assert rec.purchased_kwh_zones == {'morning_peak': 10.123, 'other': 5.0}


@pytest.mark.parametrize('zone_kwh', [None, {}, {'peak': 0.0, 'offpeak': 0.0}])
def test_build_record_without_zone_data_has_no_zones(zone_kwh):
    rec = _build_zones(zone_kwh, imported=100.0)
    assert rec.purchased_kwh_zones is None
    assert rec.purchased_kwh_peak == pytest.approx(30.0)


def test_measured_zones_rejects_partial_meters():
    from pv_roi_tracker import live_reader
    assert live_reader._measured_zones({'other': 100.0}, 300.0, '2026-12') is None
    assert live_reader._measured_zones({'other': 98.0}, 100.0, '2026-12') == {'other': 100.0}


# ── Efekt baterii godzinowo (battery_pricing) ────────────────────────────────

_BAT_ROLES = {
    'sensor.energy_pv': {'2026-11-10T03': 0.0, '2026-11-10T18': 0.0},
    'sensor.power_meter_exported': {'2026-11-10T03': 0.0, '2026-11-10T18': 0.0},
    'sensor.battery_total_charge': {'2026-11-10T03': 10.0},
    'sensor.battery_total_discharge': {'2026-11-10T18': 9.0},
}


def _bat_price(hour):
    return 0.5 if hour.endswith('03') else 1.0


def _hourly_roles(calls, broken=()):
    def fake(entity_ids, year, month):
        calls.append(tuple(entity_ids))
        if entity_ids[0] in broken:
            return {}
        return dict(_BAT_ROLES[entity_ids[0]])
    return fake


def _read_with_hourly(reader, broken=()):
    calls: list = []
    values = {'sensor.energy_pv': 210.0, 'sensor.power_meter_exported': 82.0, _ARB_ENTITY: 10.0}
    states = {'sensor.inverter_yield_monthly': 200.0, _ARB_ENTITY: 10.0}
    with (
        patch.object(lr, '_get_state', side_effect=lambda eid: states.get(eid)),
        patch.object(lr, '_solcast_month_projection', return_value=None),
        patch.object(lr, 'get_energy_dashboard_sources', return_value=_fixed_sources()),
        patch.object(lr, '_fetch_lifetime_month_stats', return_value=values),
        patch.object(lr, 'get_hourly_role_kwh', side_effect=_hourly_roles(calls, broken)),
        patch('pv_roi_tracker.live_reader.date') as mock_date,
    ):
        mock_date.today.return_value = date(2026, 11, 17)
        kw = dict(peak_gross=1.0, offpeak_gross=0.5, price_at=_bat_price)
        rec = reader(**kw)
    return rec, calls


_READERS = [
    pytest.param(lambda **kw: lr.read_current_month(**kw), id='current'),
    pytest.param(lambda **kw: lr.read_month_from_statistics(2026, 11, **kw), id='statistics'),
]


@pytest.mark.parametrize('reader', _READERS)
def test_readers_price_battery_hourly_and_fetch_each_role_once(reader):
    rec, calls = _read_with_hourly(reader)
    assert rec.battery_arbitrage_savings_pln == pytest.approx(4.0)
    assert rec.battery_pricing == 'hourly'
    assert len(calls) == 4 and len(set(calls)) == 4


@pytest.mark.parametrize('reader', _READERS)
def test_readers_battery_fetch_failure_falls_back_and_keeps_sc(reader):
    rec, _ = _read_with_hourly(reader, broken=('sensor.battery_total_discharge',))
    assert rec.battery_pricing == 'monthly_rate'
    assert rec.battery_arbitrage_savings_pln == pytest.approx(
        10.0 * (1.0 * lr._BATTERY_RT_EFF - 0.5), abs=0.01)
    assert rec.sc_pricing == 'hourly_zone'


def test_build_record_battery_pricing_none_without_any_arbitrage():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=100.0, exported=40.0,
            peak=1.0, offpeak=2.0, arb_kwh=None, rcem_price=0.35)
    assert rec.battery_arbitrage_savings_pln is None
    assert rec.battery_pricing is None


def test_build_record_negative_battery_effect_is_kept():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(
            year=2026, month=7, produced=100.0, exported=40.0,
            peak=1.0, offpeak=2.0, arb_kwh=5.0, rcem_price=0.35, battery_savings_pln=-3.5)
    assert rec.battery_arbitrage_savings_pln == -3.5
    assert rec.battery_pricing == 'hourly'


def test_build_record_stores_battery_parts_in_matching_fields():
    with patch.object(lr, '_get_state', side_effect=lambda eid: None):
        rec = lr._build_record(2026, 7, 100.0, 40.0, None, None, None, 0.4, parts=(9.0, 1.0, 5.0))
    assert (rec.battery_discharge_value_pln, rec.battery_grid_charge_pln,
            rec.battery_forgone_export_kwh) == (9.0, 1.0, 5.0)
