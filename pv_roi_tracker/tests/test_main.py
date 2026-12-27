"""Tests for main.py's pure, module-level helpers.

main() itself wires together apscheduler/MQTT/Flask/HA and isn't unit-tested
directly (no test_main.py existed before this file) — but the decision logic
for the v0.31.0 missed-month-close catch-up (previous_month / month_present)
is deliberately kept as plain module-level functions so it can be tested in
isolation, without booting the rest of the add-on.
"""
from datetime import date
import json

import pytest

from pv_roi_tracker import main as main_module
from pv_roi_tracker.main import (
    previous_month, month_present, month_has_data,
    _months_since_commissioning, _heal_month_if_needed, _heal_action,
    _format_heatpump_push_line, _ebok_missing_documents, MAX_NEW_PER_SYNC,
    _baseline_tariff, _periods_fns,
)
from pv_roi_tracker.models import MonthlyRecord


# ── previous_month ────────────────────────────────────────────────────────────

def test_previous_month_normal():
    assert previous_month(date(2026, 7, 25)) == (2026, 6)


def test_previous_month_january_wraps_to_prior_december():
    assert previous_month(date(2026, 1, 15)) == (2025, 12)


def test_previous_month_february():
    assert previous_month(date(2026, 2, 1)) == (2026, 1)


# ── month_present ─────────────────────────────────────────────────────────────

def _rec(year, month):
    return MonthlyRecord(year=year, month=month, produced_kwh=500.0)


def test_month_present_true_when_found():
    records = [_rec(2026, 5), _rec(2026, 6)]
    assert month_present(records, 2026, 6) is True


def test_month_present_false_when_missing():
    """Reproduces the B3 scenario: month-close never fired for June, so the
    month is entirely absent from historic.json (not even a zero row)."""
    records = [_rec(2026, 5)]
    assert month_present(records, 2026, 6) is False


def test_month_present_false_on_empty_records():
    assert month_present([], 2026, 6) is False


def test_month_present_distinguishes_year():
    """A same-numbered month in a different year must not count as present —
    guards against a year/month field mix-up in the caller."""
    records = [_rec(2025, 6)]
    assert month_present(records, 2026, 6) is False


# ── month_has_data ────────────────────────────────────────────────────────────

def _placeholder(year, month):
    """A data-less row — same shape as the ones a CSV import pre-seeds for
    future calendar months. See historic_store.has_energy_data."""
    return MonthlyRecord(year=year, month=month, produced_kwh=None)


def test_month_has_data_true_for_real_record():
    records = [_rec(2026, 7)]
    assert month_has_data(records, 2026, 7) is True


def test_month_has_data_false_for_placeholder():
    """Reproduces the 2026-08-01 incident: month_present() would say True here
    (the row exists), but month_has_data() must say False — this is exactly
    the distinction that should have triggered the startup catch-up backfill
    for July 2026 instead of silently accepting the empty row."""
    records = [_placeholder(2026, 7)]
    assert month_present(records, 2026, 7) is True
    assert month_has_data(records, 2026, 7) is False


def test_month_has_data_false_when_missing_entirely():
    assert month_has_data([], 2026, 7) is False


def test_month_has_data_false_for_zero_production():
    records = [MonthlyRecord(year=2026, month=7, produced_kwh=0.0)]
    assert month_has_data(records, 2026, 7) is False


# ── _months_since_commissioning (v0.35.0 multi-month healer scan) ────────────

def test_months_since_commissioning_spans_full_range():
    records = [_rec(2026, 3), _rec(2026, 4), _rec(2026, 5)]
    months = _months_since_commissioning(records, date(2026, 7, 15))
    assert months == [(2026, 3), (2026, 4), (2026, 5), (2026, 6)]


def test_months_since_commissioning_wraps_year_boundary():
    records = [_rec(2025, 11)]
    months = _months_since_commissioning(records, date(2026, 2, 1))
    assert months == [(2025, 11), (2025, 12), (2026, 1)]


def test_months_since_commissioning_ignores_placeholders():
    """A future data-less placeholder must not push the scan window forward."""
    records = [_rec(2026, 5), _placeholder(2026, 12)]
    months = _months_since_commissioning(records, date(2026, 7, 1))
    assert months == [(2026, 5), (2026, 6)]


def test_months_since_commissioning_empty_when_no_data():
    assert _months_since_commissioning([_placeholder(2026, 1)], date(2026, 7, 1)) == []


# ── _heal_month_if_needed ─────────────────────────────────────────────────────

def _balanced_rec(year, month):
    """March 2026 figures — dashboard-family produced within normal
    cross-family drift of the template-family figure (see balance.py)."""
    return MonthlyRecord(year=year, month=month, produced_kwh=643.98, exported_kwh=307.0,
                         self_consumed_kwh=336.98, consumed_kwh=670.88, purchased_kwh=35.0,
                         cross_family_produced_kwh=685.53)


def test_heal_month_if_needed_none_for_missing_key():
    assert _heal_month_if_needed({}, 2026, 7) == ('no_data', 'brak danych')


def test_heal_month_if_needed_none_for_placeholder():
    by_key = {(2026, 7): _placeholder(2026, 7)}
    assert _heal_month_if_needed(by_key, 2026, 7) == ('no_data', 'brak danych')


def test_heal_month_if_needed_none_when_balanced():
    by_key = {(2026, 7): _balanced_rec(2026, 7)}
    assert _heal_month_if_needed(by_key, 2026, 7) is None


def test_heal_month_if_needed_flags_balance_breach():
    """A month whose two production-tracking families diverge well beyond
    the normal ~0.6-6.5% drift must be flagged for repair even though the
    row isn't a data-less placeholder."""
    broken = MonthlyRecord(year=2026, month=7, produced_kwh=500.0, exported_kwh=430.00,
                           self_consumed_kwh=70.0, consumed_kwh=154.32, purchased_kwh=84.32,
                           cross_family_produced_kwh=650.0)
    by_key = {(2026, 7): broken}
    reason = _heal_month_if_needed(by_key, 2026, 7)
    assert reason is not None
    code, detail = reason
    assert code == 'balance_breach'
    assert 'bilans' in detail


# ── _heal_action (0.35.2 — invoice-reconciled months are never auto-rebuilt) ──

def test_heal_action_ok_when_no_reason():
    assert _heal_action(None, reconciled=False) == 'ok'
    assert _heal_action(None, reconciled=True) == 'ok'


def test_heal_action_heals_no_data_even_when_reconciled():
    """An empty reconciled row has nothing final to lose — heal it either
    way; reconcile_pending_invoices() reapplies the billed fields right
    after, same startup sequence."""
    reason = ('no_data', 'brak danych')
    assert _heal_action(reason, reconciled=False) == 'heal'
    assert _heal_action(reason, reconciled=True) == 'heal'


def test_heal_action_heals_balance_breach_when_not_reconciled():
    reason = ('balance_breach', 'niespójny bilans')
    assert _heal_action(reason, reconciled=False) == 'heal'


def test_heal_action_skips_balance_breach_when_reconciled():
    """The actual regression this covers: 0.35.1's rebase populated
    cross_family_produced_kwh on invoice-reconciled months, which armed the
    pre-existing balance-breach healer to silently overwrite
    produced_kwh/battery_*/specific_yield on every restart — undoing the
    'invoice is always final' guarantee rebase.py just shipped. A reconciled
    month with a balance breach must be skipped, not rebuilt."""
    reason = ('balance_breach', 'niespójny bilans')
    assert _heal_action(reason, reconciled=True) == 'skip_reconciled'


# ── _format_heatpump_push_line (Etap 3: linia w pushu miesięcznym) ────────────

def _hp_month(**overrides):
    base = {'kwh_total': 151.6, 'kwh_heating': 70.7, 'kwh_dhw': 75.0,
            'cash_pln': 56.23, 'econ_pln': 67.87, 'pv_battery_coverage_pct': 53.3}
    base.update(overrides)
    return base


def test_format_heatpump_push_line_includes_all_parts():
    line = _format_heatpump_push_line(_hp_month())
    assert line == ('Pompa ciepła: 152 kWh (grzanie 71 / CWU 75), '
                    'z sieci 56 zł (ekon. 68 zł), PV+bateria pokryły 53%.')


def test_format_heatpump_push_line_handles_missing_coverage():
    line = _format_heatpump_push_line(_hp_month(pv_battery_coverage_pct=None))
    assert line.endswith('(ekon. 68 zł).')
    assert 'pokryły' not in line


def test_format_heatpump_push_line_rounds_to_whole_numbers():
    line = _format_heatpump_push_line(_hp_month(kwh_total=0.4, kwh_heating=0.0, kwh_dhw=0.4))
    assert 'Pompa ciepła: 0 kWh (grzanie 0 / CWU 0)' in line


# ── _ebok_missing_documents (bezpiecznik importu eBOK) ───────────────────────

class _Doc:
    def __init__(self, signature):
        self.signature = signature


def test_ebok_missing_documents_returns_unknown_only():
    from pv_roi_tracker.ebok_client import known_signatures
    known = known_signatures([{'invoice_number': 'T/K1/BN111111/0001/26'}])
    docs = [_Doc('T/K1/BN111111/0001/26'), _Doc('T/K1/BN111111/0002/26')]
    missing, over = _ebok_missing_documents(docs, known)
    assert [d.signature for d in missing] == ['T/K1/BN111111/0002/26'] and over is False


def test_ebok_missing_documents_at_limit_is_allowed():
    docs = [_Doc(f'T/K1/BN111111/{i:04d}/26') for i in range(MAX_NEW_PER_SYNC)]
    missing, over = _ebok_missing_documents(docs, set())
    assert len(missing) == MAX_NEW_PER_SYNC and over is False


def test_ebok_missing_documents_over_limit_flags_overflow():
    assert MAX_NEW_PER_SYNC == 5
    docs = [_Doc(f'T/K1/BN111111/{i:04d}/26') for i in range(MAX_NEW_PER_SYNC + 1)]
    missing, over = _ebok_missing_documents(docs, set())
    assert len(missing) == 6 and over is True


# ── wiring taryfy: _baseline_tariff / _periods_fns ──────────────────────────

def _periods_file(tmp_path, monkeypatch, periods, override=''):
    from pv_roi_tracker import main, tariff_history
    path = tmp_path / 'tariff_periods.json'
    if periods:
        tariff_history.save(periods, path)
    monkeypatch.setattr(main, 'TARIFF_PERIODS_PATH', path)
    monkeypatch.setattr(main, 'CURRENT_TARIFF_OVERRIDE', override)


def test_baseline_tariff_defaults_to_g12w_without_periods(tmp_path, monkeypatch):
    _periods_file(tmp_path, monkeypatch, [])
    assert _baseline_tariff() == 'G12w'


def test_baseline_tariff_uses_last_period(tmp_path, monkeypatch):
    _periods_file(tmp_path, monkeypatch, [{'tariff': 'G12W', 'from': None},
                                          {'tariff': 'G13', 'from': '2026-11-01'}])
    assert _baseline_tariff() == 'G13'


def test_baseline_tariff_override_wins(tmp_path, monkeypatch):
    _periods_file(tmp_path, monkeypatch, [{'tariff': 'G13', 'from': None}], override='G11')
    assert _baseline_tariff() == 'G11'


def test_periods_fns_none_without_periods(tmp_path, monkeypatch):
    _periods_file(tmp_path, monkeypatch, [])
    assert _periods_fns()[0] is None


def test_periods_fns_callable_with_periods(tmp_path, monkeypatch):
    from datetime import datetime
    _periods_file(tmp_path, monkeypatch, [{'tariff': 'G11', 'from': None}])
    fn = _periods_fns()[0]
    assert fn(datetime(2026, 11, 3, 3)) is True  # G11: jedna strefa = szczyt


# ── _refresh_payments (E7: wpłaty nie psują jobu płatności) ──────────────────

class _PayDoc:
    def __init__(self, signature, paid=True, gross=80.0):
        self.signature, self.paid, self.amount_gross_pln, self.due_date = signature, paid, gross, None


def _patch_pay_env(monkeypatch, tmp_path):
    from pv_roi_tracker import main as m
    monkeypatch.setattr(m, 'EBOK_PAYMENT_STATE_PATH', tmp_path / 'pay_state.json')
    monkeypatch.setattr(m, 'INVOICE_PATH', tmp_path / 'invoices.json')
    sent, jobs = [], []
    monkeypatch.setattr(m, '_notify_ha', lambda title, msg, target='family': sent.append((title, msg, target)))
    monkeypatch.setattr(m, '_record_job', lambda name, ok, detail='': jobs.append((name, ok, detail)))
    return m, sent, jobs


class _PayClient:
    def __init__(self, payments=None, exc=None):
        self._payments, self._exc, self.calls = payments or [], exc, []

    def list_payments(self, date_from, date_to):
        self.calls.append((date_from, date_to))
        if self._exc:
            raise self._exc
        return self._payments


def test_refresh_payments_error_is_swallowed_and_state_untouched(monkeypatch, tmp_path):
    m, sent, jobs = _patch_pay_env(monkeypatch, tmp_path)
    assert m._refresh_payments(_PayClient(exc=RuntimeError("boom")), [_PayDoc("S/1")], date(2026, 10, 27)) is False
    assert not m.EBOK_PAYMENT_STATE_PATH.exists() and sent == []
    assert jobs == [('ebok_payment', False, 'odczyt wpłat nie powiódł się')]


def test_refresh_payments_login_blocked_propagates(monkeypatch, tmp_path):
    import pytest
    from pv_roi_tracker.ebok_client import EbokLoginBlocked
    m, _, _ = _patch_pay_env(monkeypatch, tmp_path)
    with pytest.raises(EbokLoginBlocked):
        m._refresh_payments(_PayClient(exc=EbokLoginBlocked('x')), [], date(2026, 10, 27))


def test_refresh_payments_window_is_13_months(monkeypatch, tmp_path):
    m, _, _ = _patch_pay_env(monkeypatch, tmp_path)
    client = _PayClient()
    m._refresh_payments(client, [], date(2026, 10, 27))
    assert client.calls == [(date(2025, 9, 27), date(2026, 10, 27))]
    m._refresh_payments(client, [], date(2026, 3, 31))
    assert client.calls[1] == (date(2025, 2, 28), date(2026, 3, 31))


def test_refresh_payments_result_reaches_payment_status_and_mismatch_pushes_once(monkeypatch, tmp_path):
    from pv_roi_tracker import invoice_store
    from pv_roi_tracker.ebok_client import EbokPayment
    m, sent, jobs = _patch_pay_env(monkeypatch, tmp_path)
    sig = 'T/K1/BN111111/0015/26'
    pay = EbokPayment(date=date(2026, 8, 15), amount=60.5, type='Wpłata', doc_number='X',
                      settlements=[(sig, 100.5, 60.5)])
    monkeypatch.setattr(invoice_store, 'load',
                        lambda path: {'k': {'invoice_number': sig, 'amount_due_pln': 100.5}})
    client = _PayClient([pay])
    docs = [_PayDoc(sig, True, 100.5)]
    m._refresh_payments(client, docs, date(2026, 10, 27))
    m._refresh_payments(client, docs, date(2026, 10, 28))
    assert len(sent) == 1 and sent[0][0] == 'PV ROI Tracker — wpłaty' and sent[0][2] == 'kacper'
    status = m._payment_status_payload(date(2026, 10, 28))
    assert status['last_payment']['date'] == '2026-08-15'
    assert status['mismatches'][0]['signature'] == sig
    assert status['active'] is None and jobs == []


def test_payment_status_payload_without_payments_block(monkeypatch, tmp_path):
    m, _, _ = _patch_pay_env(monkeypatch, tmp_path)
    assert m._payment_status_payload(date(2026, 10, 27)) == {
        'active': None, 'last_payment': None, 'mismatches': []}


def test_periods_fns_override_g13_traktuje_szczyt_jak_szczyt(tmp_path, monkeypatch):
    from datetime import datetime
    from pv_roi_tracker import main as m

    class _FakeDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 10, 27)

    monkeypatch.setattr(m, 'date', _FakeDate)
    _periods_file(tmp_path, monkeypatch, [], override='G13')   # historia pusta + override G13 od dziś
    fn = _periods_fns()[0]
    assert fn is not None
    assert fn(datetime(2026, 11, 3, 8)) is True    # wtorek, zimowy szczyt poranny G13
    assert fn(datetime(2026, 11, 3, 14)) is False  # wtorek, pozasz. G13


# ── _ebok_missing_summary (diagnostyka brakujących dokumentów) ───────────────

def test_ebok_missing_summary_masks_digits_source_and_month():
    from pv_roi_tracker.main import _ebok_missing_summary

    class D:
        def __init__(self, signature, doc_name, issued_on, status):
            self.signature, self.doc_name = signature, doc_name
            self.issued_on, self.status = issued_on, status

    summary = _ebok_missing_summary([
        D('K1NXX000000/037', 'Faktura', '05.10.2026', 'Do zapłaty'),
        D('T/K1/XX000000/0020/26', 'Faktura rzeczywista', '', 'Opłacona'),
    ])
    assert summary == [
        {'month': '2026-10', 'sig': 'K<n>NXX<n>/<n>', 'name': 'Faktura', 'source': 'do_zapłaty'},
        {'month': '', 'sig': 'T/K<n>/XX<n>/<n>/<n>', 'name': 'Faktura rzeczywista', 'source': 'archiwum'},
    ]


# ── payment reminders ─────────────────────────────────────────────────────────

@pytest.mark.parametrize('enabled, expected', [(True, 1), (False, 0)])
def test_payment_reminders_option(monkeypatch, enabled, expected):
    pushed = []
    monkeypatch.setattr(main_module, 'PAYMENT_REMINDERS', enabled)
    monkeypatch.setattr(main_module, '_notify_ha', lambda *a, **kw: pushed.append(a))

    assert main_module._send_payment_notes([{'message': 'x'}]) == expected
    assert len(pushed) == expected


# ── Symulacja depozytu: wejścia z I/O (cena, daty faktur, eksport dzienny) ────

class _SimEnv:
    """Podmienia I/O pod _deposit_sim_inputs; kwoty i numery są zmyślone."""

    def __init__(self, monkeypatch, tmp_path):
        from pv_roi_tracker import live_reader, rce_hourly
        self.stats_calls = []
        self.stats = {'2026-11-30': 4.0, '2026-12-01': 2.5}
        self.estimate = 0.5
        docs = tmp_path / 'ebok_documents.json'
        docs.write_text(json.dumps([_ebok_row('T/K1/BN000000/0001/26', '14.11.2026'),
                                    _ebok_row('T/K1/BN000000/0002/26', '---')]), encoding='utf-8')
        monkeypatch.setattr(main_module, 'EBOK_DOCUMENTS_PATH', docs)
        monkeypatch.setattr(main_module, 'RCEM_HISTORY_PATH', tmp_path / 'rcem.json')
        monkeypatch.setattr(main_module, '_daily_export_cache', {})
        monkeypatch.setattr(live_reader, 'get_ha_tariff_stats', self._get_stats)
        monkeypatch.setattr(rce_hourly, 'estimate_current_month_feedin_price', self._estimate)

    def _get_stats(self, entity_ids, start, period='day', end=None):
        self.stats_calls.append((entity_ids, start, period))
        if isinstance(self.stats, Exception):
            raise self.stats
        return {entity_ids[0]: self.stats}

    def _estimate(self, rcem_history, cache_path=None, today=None):
        if isinstance(self.estimate, Exception):
            raise self.estimate
        return {'estimate': self.estimate}


def _ebok_row(signature, issued_on):
    return {'signature': signature, 'doc_name': 'Faktura', 'issued_on': issued_on,
            'amount_gross_pln': 10.0, 'due_date': None, 'paid': True}


def _sim_records():
    return [MonthlyRecord(year=2026, month=11, exported_kwh=100.0, feedin_price_pln_kwh=0.4),
            MonthlyRecord(year=2026, month=12, exported_kwh=20.0)]


_SIM_TODAY = date(2026, 12, 12)


def test_deposit_sim_inputs_sklada_wszystkie_czesci(monkeypatch, tmp_path):
    env = _SimEnv(monkeypatch, tmp_path)
    sim = main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)
    assert sim == {
        'price_by_month': {'2026-11': 0.4, '2026-12': 0.5},
        'current_accrual_est': 10.0,
        'issue_dates': {'T/K1/BN000000/0001/26': date(2026, 11, 14)},
        'daily_export': {date(2026, 11, 30): 4.0, date(2026, 12, 1): 2.5},
    }
    entity_ids, start, period = env.stats_calls[0]
    assert (start, period) == ('2025-09-01', 'day')


def test_deposit_sim_inputs_blad_statystyk_ha_degraduje_tylko_eksport(monkeypatch, tmp_path, caplog):
    env = _SimEnv(monkeypatch, tmp_path)
    env.stats = RuntimeError('ws down')
    sim = main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)
    assert sim['daily_export'] is None
    assert sim['current_accrual_est'] == 10.0
    assert sim['issue_dates']
    assert any(r.levelname == 'WARNING' for r in caplog.records)


def test_deposit_sim_inputs_puste_statystyki_to_none_i_warning(monkeypatch, tmp_path, caplog):
    env = _SimEnv(monkeypatch, tmp_path)
    env.stats = {}      # get_ha_tariff_stats sam połyka błędy i zwraca pustkę
    assert main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)['daily_export'] is None
    assert any(r.levelname == 'WARNING' for r in caplog.records)
    env.stats = {'2026-12-01': 1.0}     # pustki nie cache'ujemy
    sim = main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)
    assert sim['daily_export'] == {date(2026, 12, 1): 1.0}


def test_deposit_sim_inputs_cache_eksportu_na_godzine(monkeypatch, tmp_path):
    env = _SimEnv(monkeypatch, tmp_path)
    clock = [1000.0]
    monkeypatch.setattr(main_module.time, 'monotonic', lambda: clock[0])
    main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)
    clock[0] += 3599
    main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)
    assert len(env.stats_calls) == 1
    clock[0] += 2
    main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)
    assert len(env.stats_calls) == 2


def test_deposit_sim_inputs_blad_szacunku_ceny(monkeypatch, tmp_path, caplog):
    env = _SimEnv(monkeypatch, tmp_path)
    env.estimate = RuntimeError('pse down')
    sim = main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)
    assert sim['price_by_month'] == {'2026-11': 0.4}
    assert sim['current_accrual_est'] is None
    assert sim['daily_export']
    assert any(r.levelname == 'WARNING' for r in caplog.records)


def test_deposit_sim_inputs_bez_snapshotu_ebok(monkeypatch, tmp_path):
    _SimEnv(monkeypatch, tmp_path)
    monkeypatch.setattr(main_module, 'EBOK_DOCUMENTS_PATH', tmp_path / 'brak.json')
    assert main_module._deposit_sim_inputs(_sim_records(), _SIM_TODAY)['issue_dates'] is None


def test_deposit_sensor_values_znosi_brak_prognozy():
    from types import SimpleNamespace
    empty = {'deposit_next_invoice_use': None, 'deposit_after_next_invoice': None,
             'deposit_month_accrual_est': None, 'next_invoice_amount': None}
    assert main_module._deposit_sensor_values(None, None) == empty
    assert main_module._deposit_sensor_values(SimpleNamespace(next_invoice=None), None) == empty
    partial = SimpleNamespace(next_invoice={'used': None, 'after': None})
    assert main_module._deposit_sensor_values(partial, 7.5) == {**empty, 'deposit_month_accrual_est': 7.5}
    full = SimpleNamespace(next_invoice={'used': 3.0, 'after': 0.0, 'amount_due_proj': 550.53})
    assert main_module._deposit_sensor_values(full, 7.5) == {
        'deposit_next_invoice_use': 3.0, 'deposit_after_next_invoice': 0.0,
        'deposit_month_accrual_est': 7.5, 'next_invoice_amount': 550.53}


def test_attach_invoice_forecast_bierze_rekord_bazowy(monkeypatch):
    from types import SimpleNamespace
    from pv_roi_tracker import invoice_forecast
    seen = []
    monkeypatch.setattr(invoice_forecast, 'forecast_amount',
                        lambda ni, rec, mod: seen.append((rec, mod)) or {'amount_due_proj': 1.0})
    records = [SimpleNamespace(year=2026, month=1), SimpleNamespace(year=2026, month=2)]
    result = SimpleNamespace(next_invoice={'basis_ym': '2026-02'})
    main_module._attach_invoice_forecast(result, records, lambda: 'moduł')
    assert seen == [(records[1], 'moduł')]
    assert result.next_invoice['amount_due_proj'] == 1.0
    main_module._attach_invoice_forecast(None, records, lambda: 'moduł')
    main_module._attach_invoice_forecast(SimpleNamespace(next_invoice=None), records, lambda: 'moduł')
    assert len(seen) == 1


def test_attach_invoice_forecast_wyjatek_daje_none(caplog):
    from types import SimpleNamespace
    result = SimpleNamespace(next_invoice={'used': 3.0, 'basis_ym': None})

    def boom():
        raise RuntimeError('brak katalogu')

    main_module._attach_invoice_forecast(result, [], boom)
    assert result.next_invoice == {'used': 3.0, 'basis_ym': None, 'distribution_proj': None,
                                   'fixed_proj': None, 'amount_due_proj': None,
                                   'distribution_items': None, 'fixed_items': None}
    assert 'Prognoza faktury' in caplog.text


def test_deposit_sim_wynik_z_wejsciami_jest_serializowalny(monkeypatch, tmp_path):
    from pv_roi_tracker import deposit, web
    _SimEnv(monkeypatch, tmp_path)
    records = _sim_records()
    invoices = {'2026-11': {'invoice_number': 'T/K1/BN000000/0001/26', 'deposit_previous_pln': 30.0,
                            'deposit_used_pln': 10.0, 'energy_sale_gross_pln': 50.0,
                            'trade_fee_gross_pln': 5.0, 'deposit_capped': False, 'imported_kwh': 40.0,
                            'billing_period_raw': '01.11.2026 - 30.11.2026'}}
    result = deposit.calculate(records, invoices, today=_SIM_TODAY,
                               **main_module._deposit_sim_inputs(records, _SIM_TODAY))
    monkeypatch.setitem(web._state, 'deposit', None)
    web.update_deposit(result)
    payload = json.loads(json.dumps(web._state['deposit']))
    assert payload['shadow'] and payload['season'] and payload['daily']
    assert payload['next_invoice']['expected_issue'] == '2027-01-14'


# ── r/r miesiąca do dziś: efekt baterii po obu stronach tą samą metodą ──────

@pytest.mark.parametrize('cur,prev,expected', [
    (-2.5, 3.0, (-2.5, 3.0)),
    (0.0, 3.0, (0.0, 3.0)),
    (-2.5, None, (9.0, 8.0)),
    (None, 3.0, (9.0, 8.0)),
    (None, None, (9.0, 8.0)),
])
def test_mtd_battery_uses_one_method_for_both_years(cur, prev, expected):
    got = main_module._mtd_battery({'battery_effect': cur}, {'battery_effect': prev}, 9.0, 8.0)
    assert got == expected


# ── replacement_costs ─────────────────────────────────────────────────────────

def test_replacement_costs_complete_items():
    items = [('bateria', 8000.0, 2035), ('falownik', 4000.0, 2038)]
    assert main_module.replacement_costs(items) == [(2035, 8000.0), (2038, 4000.0)]


@pytest.mark.parametrize('cost,year', [(8000.0, 0), (0.0, 2035)])
def test_replacement_costs_half_configured_warns_and_skips(cost, year, caplog):
    assert main_module.replacement_costs([('bateria', cost, year)]) == []
    assert any('bateria' in r.getMessage() and r.levelname == 'WARNING' for r in caplog.records)


def test_replacement_costs_zeros_skip_silently(caplog):
    assert main_module.replacement_costs([('bateria', 0.0, 0)]) == []
    assert not caplog.records
    assert main_module.REPLACEMENTS == []


def test_replacement_options_reach_roi_kwargs():
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = {**os.environ, 'BATTERY_REPLACEMENT_COST': '8000', 'BATTERY_REPLACEMENT_YEAR': '2035',
           'INVERTER_REPLACEMENT_COST': '4000', 'INVERTER_REPLACEMENT_YEAR': '2038'}
    out = subprocess.run(
        [sys.executable, '-c',
         'from pv_roi_tracker import main; print("R=", main.roi_kwargs()["replacements"])'],
        env=env, cwd=Path(__file__).parents[1], capture_output=True, text=True, check=True).stdout
    assert 'R= [(2035, 8000.0), (2038, 4000.0)]' in out


def test_update_forecast_history_zapisuje_i_zamraza_po_fakturze(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from pv_roi_tracker import forecast_history, web

    path = tmp_path / 'h.json'
    pushed = []
    monkeypatch.setattr(main_module, 'FORECAST_HISTORY_PATH', path)
    monkeypatch.setattr(web, 'update_forecast_score', pushed.append)
    result = SimpleNamespace(next_invoice={'billing_ym': '2026-11', 'amount_due_proj': 50.0})
    module = lambda: SimpleNamespace(vat=1.23)

    main_module._update_forecast_history(result, {}, module, None, date(2026, 11, 30))
    assert forecast_history.load(path)['2026-11']['2026-11-30']['amount_due'] == 50.0

    invoiced = {'2026-11': {'amount_due_pln': 40.0}}
    main_module._update_forecast_history(result, invoiced, module, None, date(2026, 12, 9))
    assert list(forecast_history.load(path)['2026-11']) == ['2026-11-30']
    assert pushed[-1]['months'][0]['diff'] == 10.0


def test_update_forecast_history_blad_nie_wychodzi(monkeypatch, caplog):
    main_module._update_forecast_history(None, {}, lambda: (_ for _ in ()).throw(RuntimeError('x')),
                                         None, date(2026, 11, 30))
    assert 'nie powiodły się' in caplog.text
    assert main_module._job_health['forecast_score']['ok'] is False


def test_run_forecast_backfill_raz_i_ponawia_po_bledzie(monkeypatch, tmp_path):
    from pv_roi_tracker import forecast_backfill, forecast_history, historic_store, invoice_store, live_reader

    path = tmp_path / 'h.json'
    calls, hourly = [], {}
    monkeypatch.setattr(main_module, 'FORECAST_HISTORY_PATH', path)
    monkeypatch.setattr(main_module, '_issue_dates', lambda: None)
    monkeypatch.setattr(historic_store, 'load', lambda p: [])
    monkeypatch.setattr(invoice_store, 'load', lambda p: {})
    monkeypatch.setattr(live_reader, 'get_hourly_energy', lambda start: hourly)
    result = [([], {}, 1), ([], {}, 0)]
    monkeypatch.setattr(forecast_backfill, 'reconstruct',
                        lambda *a: calls.append(1) or result[len(calls) - 1])
    run = lambda: main_module._run_forecast_backfill(lambda: None, date(2026, 11, 30))

    run()                                   # brak statystyk
    assert not calls and main_module._job_health['forecast_backfill']['ok'] is False
    hourly['2026-11-01T00'] = (0.0, 1.0)
    run()                                   # dzień z błędem — bez znacznika
    assert forecast_history.backfill_version(path) is None
    run()
    run()                                   # już zrobione
    assert len(calls) == 2
    assert forecast_history.backfill_version(path) == forecast_backfill.VERSION


def test_api_forecast_score():
    from pv_roi_tracker import web

    web.update_forecast_score({'months': []})
    body = web.app.test_client().get('/api/forecast_score').get_json()
    assert body == {'ok': True, 'data': {'months': []}}
    web.update_forecast_score(None)


def test_apply_forecast_method_przelicza_i_opisuje(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from pv_roi_tracker import forecast_methods

    monkeypatch.setattr(main_module, 'FORECAST_HISTORY_PATH', tmp_path / 'h.json')
    monkeypatch.setattr(main_module, '_forecast_days', lambda today: {'x': []})
    monkeypatch.setattr(forecast_methods, 'evaluate', lambda *a: {'mode': a[3]})
    meta = {'methods': {'kwh': 'shape', 'price': 'last_invoice'}}
    monkeypatch.setattr(forecast_methods, 'overrides',
                        lambda *a, **kw: ({'kwh_projection': 7.0}, meta))
    base = SimpleNamespace(next_invoice={'kwh': 1.0, 'basis_ym': None})

    def recalc(**kw):
        return SimpleNamespace(next_invoice={'kwh': kw['kwh_projection']})

    result, report = main_module._apply_forecast_method(
        base, {}, lambda: None, [], date(2026, 11, 10), recalc)
    assert result.next_invoice == {'kwh': 7.0, **meta}
    assert report == {'mode': 'auto'}


def test_apply_forecast_method_blad_zostawia_dzisiejsza(monkeypatch, caplog):
    from types import SimpleNamespace

    base = SimpleNamespace(next_invoice={'kwh': 1.0})
    result, report = main_module._apply_forecast_method(
        base, {}, lambda: (_ for _ in ()).throw(RuntimeError('x')), [], date(2026, 11, 10), None)
    assert result is base and report is None
    assert 'Wybór metody' in caplog.text


def test_forecast_days_cache_i_ostatnie_dobre(monkeypatch):
    from pv_roi_tracker import live_reader

    calls = []

    def hourly(start):
        calls.append(start)
        return {'2026-11-01T03': (0.0, 1.0)} if len(calls) == 1 else {}

    monkeypatch.setattr(live_reader, 'get_hourly_energy', hourly)
    monkeypatch.setattr(main_module, '_forecast_days_cache', {})
    first = main_module._forecast_days(date(2026, 11, 10))
    assert main_module._forecast_days(date(2026, 11, 10)) == first and len(calls) == 1
    main_module._forecast_days_cache['at'] -= 10_000
    assert main_module._forecast_days(date(2026, 11, 10)) == first and len(calls) == 2
