"""Tests for roi.py — known-answer and guard-clause tests."""
import pytest
from datetime import date
from pv_roi_tracker.models import MonthlyRecord
from pv_roi_tracker.roi import (calculate, degradation_analysis, bill_comparison,
                                underperformance_analysis,
                                GROSS_INVESTMENT, SUBSIDY, SYSTEM_KWP)

_GROSS = GROSS_INVESTMENT   # 51_900.00
_SUB   = SUBSIDY            # 28_714.00


def month(year, month_num, savings=500.0, feedin=100.0, produced=600.0, exported=200.0):
    return MonthlyRecord(
        year=year, month=month_num,
        self_consumed_savings_pln=savings,
        feedin_revenue_pln=feedin,
        produced_kwh=produced,
        exported_kwh=exported,
    )


# ── Savings streams ──────────────────────────────────────────────────────────────────────────────────

def test_total_savings_is_sum_of_both_streams():
    records = [month(2023, 5, savings=400.0, feedin=100.0)]
    r = calculate(records, subsidy=0.0)
    assert r.self_consumption_savings == pytest.approx(400.0)
    assert r.feedin_revenue == pytest.approx(100.0)
    assert r.total_savings == pytest.approx(500.0)


def test_null_feedin_treated_as_zero():
    """Months written before RCEm is known have feedin_revenue_pln=None — must not crash."""
    rec = MonthlyRecord(year=2026, month=5,
                        self_consumed_savings_pln=300.0, feedin_revenue_pln=None)
    r = calculate([rec], subsidy=0.0)
    assert r.feedin_revenue == pytest.approx(0.0)
    assert r.total_savings == pytest.approx(300.0)


# ── Seasonal payback percentiles ────────────────────────────────────────────────────────────────

def test_payback_percentiles_ordered_p10_before_p90():
    """P10 (optimistic) must fall on or before P50 (seasonal), which must fall
    on or before P90 (pessimistic). Regression guard for the swapped z-signs bug."""
    today = date(2026, 7, 15)
    # 24 months of varied savings so residual_cv > 0 and the fan has width;
    # gross large enough that payback is still in the future (dates not None).
    records = []
    for i in range(24):
        y = 2024 + (i // 12)
        m = (i % 12) + 1
        sav = 400.0 + (i % 5) * 60.0   # variation → non-zero residual CV
        records.append(month(y, m, savings=sav, feedin=80.0))
    r = calculate(records, gross_investment=60_000.0, subsidy=0.0, today=today)
    assert r.payback_date_p10 is not None
    assert r.payback_date_seasonal is not None
    assert r.payback_date_p90 is not None
    assert r.payback_date_p10 <= r.payback_date_seasonal <= r.payback_date_p90


# ── ROI % ───────────────────────────────────────────────────────────────────────────────────────

def test_roi_pct_known_answer():
    # 3 months × (500 + 100) = 1800 total savings; subsidy=0 → roi = savings/gross
    records = [month(2023, m) for m in (5, 6, 7)]
    r = calculate(records, gross_investment=_GROSS, subsidy=0.0)
    assert r.total_savings == pytest.approx(1800.0)
    assert r.roi_pct == pytest.approx(1800.0 / _GROSS * 100, abs=0.01)


def test_roi_pct_includes_subsidy():
    """Spreadsheet formula: ROI = (subsidy + savings) / gross_investment × 100."""
    records = [month(2023, m) for m in (5, 6, 7)]
    r = calculate(records, gross_investment=_GROSS, subsidy=_SUB)
    expected = (_SUB + 1800.0) / _GROSS * 100
    assert r.total_return == pytest.approx(_SUB + 1800.0)
    assert r.roi_pct == pytest.approx(expected, abs=0.01)


def test_roi_pct_subsidy_only_when_no_savings():
    """With no data, ROI reflects subsidy contribution alone."""
    r = calculate([], gross_investment=_GROSS, subsidy=_SUB)
    assert r.roi_pct == pytest.approx(_SUB / _GROSS * 100, abs=0.01)
    assert r.total_return == pytest.approx(_SUB)


# ── Monthly average ──────────────────────────────────────────────────────────────────────────────────

def test_monthly_avg_savings():
    records = [month(2023, m, savings=400.0, feedin=200.0) for m in range(1, 13)]
    r = calculate(records)
    assert r.months_with_data == 12
    assert r.monthly_avg_savings == pytest.approx(600.0)


def test_monthly_avg_none_when_no_data():
    r = calculate([])
    assert r.monthly_avg_savings is None


# ── Payback ────────────────────────────────────────────────────────────────────────────────────────────

def test_payback_date_in_future():
    today = date(2026, 5, 1)
    # total_savings = 5 × 600 = 3000
    # remaining = 51900 − (28714 + 3000) = 20186; avg = 600
    records = [month(2023, m, savings=500.0, feedin=100.0) for m in range(1, 6)]
    r = calculate(records, today=today, gross_investment=_GROSS, subsidy=_SUB)
    assert r.remaining_to_recover == pytest.approx(20186.0)
    assert r.payback_date is not None
    assert r.payback_date > today


def test_already_paid_back():
    records = [month(2023, m, savings=5000.0, feedin=0.0) for m in range(1, 10)]
    # 9 × 5000 = 45000; total_return = 28714 + 45000 = 73714 > 51900
    r = calculate(records, today=date(2026, 5, 1), gross_investment=_GROSS, subsidy=_SUB)
    assert r.remaining_to_recover == pytest.approx(0.0)
    assert r.months_to_payback == pytest.approx(0.0)


def test_payback_none_when_no_avg():
    r = calculate([])
    assert r.months_to_payback is None
    assert r.years_to_payback is None
    assert r.payback_date is None


def test_months_to_payback_matches_seasonal_walk_not_flat_average():
    """Regression for docs/AUDIT_2026_08_10.md point E: months_to_payback used
    to come from a flat division (remaining / average monthly savings), while
    payback_date came from the seasonal walk that weights winter months lower
    than summer — the two sensors disagreed by ~2 months on real data. With
    strongly seasonal savings (low winter, high summer), months_to_payback
    must now match the calendar-month distance to payback_date_seasonal
    itself, not the flat-average figure."""
    today = date(2026, 7, 15)
    # Two full years of alternating low-winter/high-summer savings so the
    # seasonal factors deviate sharply from a flat average.
    records = []
    for i in range(24):
        y = 2024 + (i // 12)
        m = (i % 12) + 1
        sav = 100.0 if m in (11, 12, 1, 2) else 700.0
        records.append(month(y, m, savings=sav, feedin=0.0))
    r = calculate(records, today=today, gross_investment=52_000.0, subsidy=0.0)
    assert r.payback_date_seasonal is not None
    assert r.months_to_payback is not None
    expected_months = ((r.payback_date_seasonal.year - today.year) * 12
                       + (r.payback_date_seasonal.month - today.month))
    assert r.months_to_payback == pytest.approx(expected_months)
    assert r.years_to_payback == pytest.approx(round(expected_months / 12, 2))
    # The flat-average figure (what the old code returned) would come out
    # meaningfully different given how lopsided the seasonal split is here —
    # guard against silently falling back to it.
    flat_months = r.remaining_to_recover / r.monthly_avg_savings
    assert abs(r.months_to_payback - flat_months) > 1.0


# ── net_profit is not clamped to zero (docs/AUDIT_2026_08_10.md, point D) ───

def test_net_profit_negative_before_payback():
    records = [month(2023, m, savings=200.0, feedin=0.0) for m in range(1, 4)]
    r = calculate(records, today=date(2023, 6, 1), gross_investment=_GROSS, subsidy=_SUB)
    assert r.total_return < r.gross_investment
    assert r.net_profit == pytest.approx(r.total_return - r.gross_investment)
    assert r.net_profit < 0


def test_net_profit_positive_after_payback():
    records = [month(2023, m, savings=5000.0, feedin=0.0) for m in range(1, 10)]
    r = calculate(records, today=date(2026, 5, 1), gross_investment=_GROSS, subsidy=_SUB)
    assert r.total_return > r.gross_investment
    assert r.net_profit == pytest.approx(r.total_return - r.gross_investment)
    assert r.net_profit > 0


# ── Energy totals ─────────────────────────────────────────────────────────────────────────────────

def test_total_produced_kwh():
    records = [month(2023, m, produced=500.0) for m in range(1, 5)]
    r = calculate(records)
    assert r.total_produced_kwh == pytest.approx(2000.0)


def test_total_exported_kwh():
    records = [month(2023, m, exported=150.0) for m in range(1, 4)]
    r = calculate(records)
    assert r.total_exported_kwh == pytest.approx(450.0)


def test_specific_yield():
    records = [month(2023, 5, produced=672.0)]
    r = calculate(records, system_kwp=6.72)
    assert r.specific_yield_lifetime == pytest.approx(100.0)


# ── Autokonsumpcja / autarkia / CO2 ──────────────────────────────────────────

def test_self_consumption_rate_and_autarky():
    rec = MonthlyRecord(year=2025, month=5, produced_kwh=600.0,
                        consumed_kwh=400.0, self_consumed_kwh=240.0)
    r = calculate([rec])
    assert r.self_consumption_rate_pct == pytest.approx(40.0)   # 240/600
    assert r.autarky_pct == pytest.approx(60.0)                 # 240/400


def test_ratios_none_without_data():
    r = calculate([])
    assert r.self_consumption_rate_pct is None
    assert r.autarky_pct is None


def test_autarky_and_self_consumption_clamped_to_100pct():
    """self_consumed_kwh and consumed_kwh are independently measured
    (v0.35.0 — see live_reader.py), not one derived from the other, so a
    transient sensor glitch or an un-rebased legacy record could otherwise
    push either ratio above 100% with no indication anything was wrong."""
    rec = MonthlyRecord(year=2025, month=5, produced_kwh=600.0,
                        consumed_kwh=100.0, self_consumed_kwh=240.0)
    r = calculate([rec])
    assert r.autarky_pct == 100.0
    rec2 = MonthlyRecord(year=2025, month=6, produced_kwh=100.0,
                         consumed_kwh=400.0, self_consumed_kwh=240.0)
    r2 = calculate([rec2])
    assert r2.self_consumption_rate_pct == 100.0


def test_co2_avoided_uses_factor():
    records = [month(2023, 5, produced=1000.0)]
    r = calculate(records, co2_factor=0.6)
    assert r.co2_avoided_kg == pytest.approx(600.0)


# ── Degradacja ────────────────────────────────────────────────────────────────

def _prod(y, m, kwh):
    return MonthlyRecord(year=y, month=m, produced_kwh=kwh)


def test_degradation_yoy_paired_months():
    # 2025: 100/mies., 2026 (sty–maj): 95/mies. → r/r −5%
    records = ([_prod(2025, m, 100.0) for m in range(1, 13)]
               + [_prod(2026, m, 95.0) for m in range(1, 6)])
    out = degradation_analysis(records, system_kwp=1.0, today=date(2026, 6, 15))
    assert out['pairs_used'] == 5
    assert out['yoy_delta_pct'] == pytest.approx(-5.0)


def test_degradation_yoy_none_with_few_pairs():
    records = [_prod(2026, m, 100.0) for m in range(1, 6)]
    out = degradation_analysis(records, system_kwp=1.0, today=date(2026, 6, 15))
    assert out['yoy_delta_pct'] is None


def test_degradation_rolling_and_trend():
    # 24 mies. liniowego spadku 120→97 kWh/mies. → ujemny trend
    records = []
    y, m = 2024, 7
    for i in range(24):
        records.append(_prod(y, m, 120.0 - i))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    out = degradation_analysis(records, system_kwp=1.0, today=date(2026, 7, 15))
    assert len(out['rolling']) == 13   # okna 12-mies. od mies. 12 do 24
    assert out['trend_pct_per_year'] is not None
    assert out['trend_pct_per_year'] < -5.0


def test_degradation_rolling_flags_partial_commissioning_month():
    """Regression for docs/AUDIT_2026_08_10.md point F: on the real
    installation, commissioning landed on 27/06/2023, so the first data-month
    (2023-06) produced only a fraction of a normal June. That single
    artificially-low point sits at the start of the rolling series (maximum
    leverage for a least-squares slope), and pulled the real trend from
    +3.29%/yr to +4.24%/yr — worse, on a declining system, the same
    contamination could invert a real negative trend to a positive one and
    mask warranty_flag entirely. Only the very first rolling window (whose
    12-month sum can only be built from the very first data-month onward)
    should ever be flagged; the regression must skip it."""
    records = [_prod(2023, 6, 200.0)]  # partial: production started mid-June
    y, m = 2023, 7
    for _ in range(23):
        records.append(_prod(y, m, 1000.0))  # otherwise flat production
        m += 1
        if m > 12:
            y, m = y + 1, 1
    out = degradation_analysis(records, system_kwp=1.0, today=date(2025, 7, 15))

    assert out['rolling'][0]['ym'] == '2024-05'
    assert out['rolling'][0]['partial_start'] is True
    assert all(p['partial_start'] is False for p in out['rolling'][1:])
    # Flat production after the partial month means the TRUE trend is ~0%/yr;
    # if the contaminated point were still included in the regression, the
    # artificial jump from 11200 to 12000 kWh/kWp between the first two
    # rolling points would read as a strong positive trend instead.
    assert out['trend_pct_per_year'] == pytest.approx(0.0, abs=0.5)


def test_degradation_yearly_complete_flag():
    records = [_prod(2025, m, 100.0) for m in range(1, 13)] + [_prod(2026, 1, 100.0)]
    out = degradation_analysis(records, system_kwp=2.0, today=date(2026, 3, 1))
    yearly = {r['year']: r for r in out['yearly']}
    assert yearly[2025]['complete'] is True
    assert yearly[2025]['yield_kwh_kwp'] == pytest.approx(600.0)
    assert yearly[2026]['complete'] is False


def test_degradation_warranty_flag_uwaga_when_trend_exceeds_guarantee():
    # Ten sam szereg co test_degradation_rolling_and_trend — trend ok. -11%/rok,
    # znacznie szybciej niż typowa gwarancja producenta (domyślnie 0.5%/rok).
    records = []
    y, m = 2024, 7
    for i in range(24):
        records.append(_prod(y, m, 120.0 - i))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    out = degradation_analysis(records, system_kwp=1.0, today=date(2026, 7, 15))
    assert out['trend_pct_per_year'] < -0.5
    assert out['warranty_flag'] == 'uwaga'


def test_degradation_warranty_flag_ok_when_within_guarantee():
    # Płaski szereg (brak trendu spadkowego) — mieści się w gwarancji.
    records = [_prod(2024 + i // 12, (i % 12) + 1, 100.0) for i in range(24)]
    out = degradation_analysis(records, system_kwp=1.0, today=date(2026, 7, 15))
    assert out['warranty_flag'] == 'ok'


def test_degradation_warranty_flag_ok_when_trend_none():
    records = [_prod(2026, m, 100.0) for m in range(1, 6)]
    out = degradation_analysis(records, system_kwp=1.0, today=date(2026, 6, 15))
    assert out['trend_pct_per_year'] is None
    assert out['warranty_flag'] == 'ok'


def test_degradation_warranty_flag_respects_custom_threshold():
    # Ten sam trend co wyżej (ok. -11%/rok), ale luźniejszy próg (15%/rok) — nadal ok.
    records = []
    y, m = 2024, 7
    for i in range(24):
        records.append(_prod(y, m, 120.0 - i))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    out = degradation_analysis(records, system_kwp=1.0, today=date(2026, 7, 15),
                                panel_degradation_pct_year=15.0)
    assert out['warranty_flag'] == 'ok'


# ── bill_comparison ───────────────────────────────────────────────────────────


def _bill_month(year, month_num, consumed=400.0, purchased=100.0,
                buy_price=1.0, feedin_rev=50.0, self_sav=300.0):
    return MonthlyRecord(
        year=year, month=month_num,
        consumed_kwh=consumed,
        purchased_kwh=purchased,
        buy_price_pln_kwh=buy_price,
        feedin_revenue_pln=feedin_rev,
        self_consumed_savings_pln=self_sav,
    )


def test_bill_comparison_basic():
    # purchased=100, buy=1.0, feedin=50 → with_pv=100−50=50
    # oszczędności = 300 (autokonsumpcja) + 50 (sprzedaż) → without_pv = 50+350 = 400
    # saved = 350
    r = _bill_month(2025, 1, consumed=400.0, purchased=100.0, buy_price=1.0, feedin_rev=50.0)
    out = bill_comparison([r])
    assert len(out['months']) == 1
    m = out['months'][0]
    assert m['bill_without_pv'] == pytest.approx(400.0)
    assert m['bill_with_pv']    == pytest.approx(50.0)
    assert m['saved']           == pytest.approx(350.0)
    assert m['savings_pct']     == pytest.approx(87.5)
    assert out['total_saved']   == pytest.approx(350.0)


def test_bill_comparison_skips_missing_data():
    # Month without consumed_kwh or buy_price should be skipped
    no_consumed = MonthlyRecord(year=2025, month=2, purchased_kwh=100.0, buy_price_pln_kwh=1.0)
    no_price    = MonthlyRecord(year=2025, month=3, consumed_kwh=400.0)
    out = bill_comparison([no_consumed, no_price])
    assert out['months'] == []
    assert out['total_saved'] == pytest.approx(0.0)
    assert out['avg_savings_pct'] is None


def test_bill_comparison_multiple_months():
    records = [
        _bill_month(2025, m, consumed=400.0, purchased=100.0, buy_price=1.0, feedin_rev=50.0)
        for m in range(1, 4)
    ]
    out = bill_comparison(records)
    assert len(out['months']) == 3
    assert out['total_without_pv'] == pytest.approx(1200.0)
    assert out['total_with_pv']    == pytest.approx(150.0)
    assert out['total_saved']      == pytest.approx(1050.0)
    assert out['avg_savings_pct']  == pytest.approx(87.5)


def test_bill_comparison_sorted_chronologically():
    # Records in reverse order should come out sorted ym ascending
    records = [
        _bill_month(2025, 3),
        _bill_month(2025, 1),
        _bill_month(2025, 2),
    ]
    out = bill_comparison(records)
    yms = [m['ym'] for m in out['months']]
    assert yms == sorted(yms)


def test_bill_comparison_total_saved_equals_msav_of_months_with_data():
    a = _bill_month(2025, 1, consumed=400.0, self_sav=123.0, feedin_rev=45.0)
    a.battery_arbitrage_savings_pln = 7.0
    b = _bill_month(2025, 2, consumed=900.0, self_sav=10.0, feedin_rev=0.0)
    no_data = _bill_month(2025, 3, consumed=0.0, self_sav=999.0)
    out = bill_comparison([a, b, no_data])
    assert out['total_saved'] == pytest.approx(123.0 + 45.0 + 7.0 + 10.0)


def test_month_bills_none_without_data():
    from pv_roi_tracker.roi import month_bills
    assert month_bills(_bill_month(2025, 1, consumed=0.0)) is None
    assert month_bills(_bill_month(2025, 1, buy_price=0.0)) is None
    assert month_bills(_bill_month(2025, 1)) == pytest.approx((400.0, 50.0))


# ── ROI realny, obligacje, przepływy ──────────────────────────────────────────

def _cpi_index(monkeypatch, monthly):
    """Indeks CPI od 2023-12 do 2026-12 o stałym miesięcznym wzroście `monthly`."""
    from pv_roi_tracker import cpi_fetcher
    index, val = {'2023-12': 100.0}, 100.0
    for y in (2024, 2025, 2026):
        for m in range(1, 13):
            val *= 1.0 + monthly
            index[f'{y}-{m:02d}'] = val
    monkeypatch.setattr(cpi_fetcher, '_index', index)


def test_real_roi_equals_nominal_at_zero_inflation(monkeypatch):
    _cpi_index(monkeypatch, 0.0)
    records = [month(2024, m) for m in range(1, 7)]
    r = calculate(records, today=date(2024, 6, 15), inflation=0.0)
    assert r.real_total_savings == pytest.approx(r.total_savings)   # łącznie z bieżącym miesiącem
    assert r.real_roi_pct == r.roi_pct


def test_real_roi_below_nominal_and_subsidy_not_deflated(monkeypatch):
    _cpi_index(monkeypatch, 0.01)
    records = [month(2024, m) for m in range(1, 7)]
    r = calculate(records, today=date(2025, 6, 15))
    assert r.real_roi_pct < r.roi_pct
    assert r.real_total_return == pytest.approx(r.real_total_savings + r.subsidy)
    expected = sum(600.0 / 1.01 ** i for i in range(6))
    assert r.real_total_savings == pytest.approx(expected, abs=0.01)


def test_real_savings_weight_older_months_more(monkeypatch):
    _cpi_index(monkeypatch, 0.01)

    def real(rich_month):
        records = [month(2024, 1, savings=0.0, feedin=0.0),
                   month(2024, rich_month, savings=1000.0, feedin=0.0)]
        records[0].self_consumed_savings_pln = 1.0
        return calculate(records, today=date(2025, 6, 15)).real_total_savings

    assert real(2) > real(12)


def test_calculate_marks_estimated_inflation(monkeypatch):
    _cpi_index(monkeypatch, 0.01)
    r = calculate([month(2024, 1)], today=date(2027, 6, 15))
    assert 'szacunek od 2027-01' in r.inflation_source


def test_bond_delta_compares_savings_without_subsidy():
    records = [month(2024, m) for m in range(1, 7)]
    r = calculate(records, today=date(2025, 6, 15))
    assert r.counterfactual_delta == pytest.approx(
        r.total_savings - r.counterfactual_bond_value, abs=0.01)


def _cashflows(records, commissioning, today, avg=200.0, factors=None, **kw):
    from pv_roi_tracker.roi import _build_lifetime_cashflows
    return _build_lifetime_cashflows(
        records, commissioning, today, avg, factors or {}, 1000.0, 400.0, 2.0, 0.5, **kw)


def test_cashflows_include_commissioning_and_current_month():
    today = date(2026, 3, 15)
    records = [month(2026, 1, savings=100.0, feedin=0.0),
               month(2026, 2, savings=150.0, feedin=0.0)]
    cfs = _cashflows(records, date(2026, 1, 1), today, factors={3: 1.5}, z=1.0, cv=0.1)
    assert cfs[0] == pytest.approx(-600.0 + 100.0)
    assert cfs[1] == pytest.approx(150.0)
    assert cfs[2] == pytest.approx(200.0 * 1.5 * 1.1)   # bieżący: prognoza bez degradacji
    assert len(cfs) == 24


def test_cashflows_commissioned_in_current_month():
    cfs = _cashflows([], date(2026, 3, 1), date(2026, 3, 15))
    assert cfs[0] == pytest.approx(-600.0 + 200.0)
    assert len(cfs) == 24


def test_monthly_average_includes_negative_month():
    low = month(2024, 2, savings=5.0, feedin=0.0)
    low.battery_arbitrage_savings_pln = -25.0
    r = calculate([month(2024, 1, savings=100.0, feedin=0.0), low], today=date(2024, 3, 15))
    assert r.monthly_avg_savings == pytest.approx((100.0 - 20.0) / 2)


# ── underperformance_analysis ─────────────────────────────────────────────────


def _prod_month(year, month_num, kwh):
    return MonthlyRecord(year=year, month=month_num, produced_kwh=kwh)


def test_underperformance_ok_when_normal():
    # 3 years of June at 600 kWh, last June also 600 → ok
    records = ([_prod_month(y, 6, 600.0) for y in range(2023, 2026)]
               + [_prod_month(2026, 6, 600.0)])
    out = underperformance_analysis(records, today=date(2026, 7, 1))
    assert out['flag'] == 'ok'
    assert out['deviation_pct'] == pytest.approx(0.0)
    assert out['n_prior_years'] == 3


def test_underperformance_uwaga_when_below_threshold():
    # Prior years: 600 kWh in June; last year: 510 kWh → -15% → uwaga
    records = ([_prod_month(y, 6, 600.0) for y in range(2023, 2026)]
               + [_prod_month(2026, 6, 510.0)])
    out = underperformance_analysis(records, today=date(2026, 7, 1))
    assert out['flag'] == 'uwaga'
    assert out['deviation_pct'] == pytest.approx(-15.0)


def test_underperformance_ok_when_above_threshold():
    # -5% → below 10% threshold → ok
    records = ([_prod_month(y, 6, 600.0) for y in range(2023, 2026)]
               + [_prod_month(2026, 6, 570.0)])
    out = underperformance_analysis(records, today=date(2026, 7, 1))
    assert out['flag'] == 'ok'
    assert out['deviation_pct'] == pytest.approx(-5.0)


def test_underperformance_none_with_no_prior_year():
    # Only one June — no prior year → deviation_pct=None, flag='ok'
    records = [_prod_month(2026, 6, 500.0)]
    out = underperformance_analysis(records, today=date(2026, 7, 1))
    assert out['flag'] == 'ok'
    assert out['deviation_pct'] is None
    assert out['n_prior_years'] == 0


def test_underperformance_none_with_empty_records():
    out = underperformance_analysis([], today=date(2026, 7, 1))
    assert out['flag'] == 'ok'
    assert out['last_closed_ym'] is None


def test_underperformance_custom_threshold():
    # -8% below 15% threshold → ok
    records = ([_prod_month(y, 6, 600.0) for y in range(2024, 2026)]
               + [_prod_month(2026, 6, 552.0)])
    out = underperformance_analysis(records, today=date(2026, 7, 1), alert_threshold_pct=-15.0)
    assert out['flag'] == 'ok'


# ── NPV / IRR horizon (v0.31.0 fix) ───────────────────────────────────────────
#
# Truncating cashflows at nominal payback makes total inflows equal the
# outflow by construction: inflows = remaining_to_recover + total_savings
# = gross_investment − subsidy = outflow. NPV/IRR then land near zero no
# matter how well the system performs. The fix projects cashflows out to
# the asset's rated lifetime instead.

def _steady_history(n_months, today, savings=300.0, feedin=60.0):
    """n_months of steady savings ending the month before `today`."""
    records = []
    y, m = today.year, today.month
    for _ in range(n_months):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        records.append(month(y, m, savings=savings, feedin=feedin))
    return records


def test_npv_irr_not_pinned_to_zero_by_truncated_horizon():
    """Regression guard for the truncated-at-payback bug: with a system that's
    performing well (savings pace well above what's needed to hit payback),
    NPV over the rated lifetime must clear zero, not sit pinned near it."""
    today = date(2026, 7, 25)
    records = _steady_history(46, today, savings=250.0, feedin=60.0)
    r = calculate(records, today=today, gross_investment=51_900.0, subsidy=28_714.0,
                  system_kwp=6.72, discount_rate=0.04,
                  asset_lifetime_years=25.0, panel_degradation_pct_year=0.5)
    assert r.commissioning_date is not None
    assert r.npv is not None and r.npv > 10_000.0
    assert r.irr_pct is not None and r.irr_pct > 5.0


def test_npv_irr_horizon_is_asset_lifetime_not_payback():
    """Two systems with identical history but different remaining_to_recover
    (via gross_investment) must both get cashflows out to the full asset
    lifetime — the old code capped the forward walk once remaining hit zero,
    so a nearly-paid-off system got almost no forward cashflows at all."""
    today = date(2026, 7, 25)
    records = _steady_history(46, today, savings=250.0, feedin=60.0)
    # Case A: already paid back (remaining_to_recover == 0)
    r_paid = calculate(records, today=today, gross_investment=5_000.0, subsidy=0.0,
                       asset_lifetime_years=25.0, panel_degradation_pct_year=0.5)
    assert r_paid.remaining_to_recover == pytest.approx(0.0)
    # Even fully paid back, 25 years of future savings must swamp NPV positive.
    assert r_paid.npv is not None and r_paid.npv > 10_000.0


def test_npv_irr_default_horizon_is_25_years():
    from pv_roi_tracker.roi import ASSET_LIFETIME_YEARS, PANEL_DEGRADATION_PCT_YEAR
    assert ASSET_LIFETIME_YEARS == pytest.approx(25.0)
    assert PANEL_DEGRADATION_PCT_YEAR == pytest.approx(0.5)


def test_npv_shrinks_with_higher_panel_degradation():
    """A steeper assumed degradation rate must reduce projected future savings
    and therefore NPV — sanity check that the parameter actually does something."""
    today = date(2026, 7, 25)
    records = _steady_history(46, today, savings=250.0, feedin=60.0)
    r_low_degr = calculate(records, today=today, gross_investment=51_900.0, subsidy=28_714.0,
                           panel_degradation_pct_year=0.1)
    r_high_degr = calculate(records, today=today, gross_investment=51_900.0, subsidy=28_714.0,
                            panel_degradation_pct_year=3.0)
    assert r_high_degr.npv < r_low_degr.npv


def test_npv_irr_none_without_commissioning_date():
    r = calculate([])
    assert r.npv is None
    assert r.irr_pct is None


# ── forecast_lifetime (v0.33.0 — panel prognozy wieloletniej) ────────────────

def test_forecast_lifetime_empty_without_commissioning_date():
    from pv_roi_tracker.roi import forecast_lifetime
    out = forecast_lifetime([])
    assert out['years'] == []
    assert out['asset_lifetime_years'] == pytest.approx(25.0)


def test_forecast_lifetime_spans_full_asset_lifetime():
    """Horyzont lat kalendarzowych musi sięgać końca zakładanej żywotności,
    licząc od roku uruchomienia (nie od dziś)."""
    from pv_roi_tracker.roi import forecast_lifetime
    today = date(2026, 7, 25)
    records = _steady_history(46, today, savings=250.0, feedin=60.0)
    out = forecast_lifetime(records, today=today, gross_investment=51_900.0, subsidy=28_714.0,
                            asset_lifetime_years=25.0, panel_degradation_pct_year=0.5)
    years = [row['calendar_year'] for row in out['years']]
    commissioning_year = min(years)
    assert max(years) - commissioning_year in (24, 25)   # 25-year horizon, ±1 for partial edge years


def test_forecast_lifetime_bands_ordered_p10_before_p90():
    """Ta sama reguła co payback P10/P50/P90: P10 (optymistyczne) >= P50 >= P90
    (pesymistyczne) dla skumulowanego zwrotu w każdym roku prognozy."""
    from pv_roi_tracker.roi import forecast_lifetime
    today = date(2026, 7, 15)
    records = []
    for i in range(24):
        y = 2024 + (i // 12)
        m = (i % 12) + 1
        sav = 400.0 + (i % 5) * 60.0   # variation → non-zero residual CV
        records.append(month(y, m, savings=sav, feedin=80.0))
    out = forecast_lifetime(records, today=today, gross_investment=60_000.0, subsidy=0.0,
                            asset_lifetime_years=25.0, panel_degradation_pct_year=0.5)
    assert len(out['years']) > 0
    for row in out['years']:
        assert row['cumulative_return_p10'] >= row['cumulative_return_p50'] >= row['cumulative_return_p90']


def test_forecast_lifetime_cumulative_return_grows_monotonically():
    from pv_roi_tracker.roi import forecast_lifetime
    today = date(2026, 7, 25)
    records = _steady_history(46, today, savings=250.0, feedin=60.0)
    out = forecast_lifetime(records, today=today, gross_investment=51_900.0, subsidy=28_714.0,
                            asset_lifetime_years=25.0, panel_degradation_pct_year=0.5)
    p50 = [row['cumulative_return_p50'] for row in out['years']]
    assert all(p50[i] <= p50[i + 1] for i in range(len(p50) - 1))


def test_forecast_lifetime_roi_pct_matches_cumulative_return_over_gross():
    from pv_roi_tracker.roi import forecast_lifetime
    today = date(2026, 7, 25)
    records = _steady_history(46, today, savings=250.0, feedin=60.0)
    gross = 51_900.0
    out = forecast_lifetime(records, today=today, gross_investment=gross, subsidy=28_714.0,
                            asset_lifetime_years=25.0, panel_degradation_pct_year=0.5)
    last = out['years'][-1]
    assert last['cumulative_roi_pct_p50'] == pytest.approx(
        last['cumulative_return_p50'] / gross * 100.0, abs=0.01)


# ── Koszty wymiany baterii i falownika ───────────────────────────────────────

_RTODAY = date(2026, 7, 25)


def _rrecords():
    """46 miesięcy przed _RTODAY — uruchomienie 2022-09."""
    return _steady_history(46, _RTODAY, savings=250.0, feedin=60.0)


def _rcalc(**kw):
    return calculate(_rrecords(), today=_RTODAY, gross_investment=51_900.0,
                     subsidy=28_714.0, **kw)


def _rindex(year):
    return (year - 2022) * 12 + 1 - 9


def test_replacements_empty_identical_to_default():
    base = _rcalc()
    assert _rcalc(replacements=()) == base
    assert base.replacements_applied == [] and base.replacements_ignored == []


def test_replacement_lowers_npv_by_discounted_cost_and_irr():
    base = _rcalc(discount_rate=0.04)
    r = _rcalc(discount_rate=0.04, replacements=[(2035, 8000.0)])
    assert base.npv - r.npv == pytest.approx(8000.0 / (1 + 0.04 / 12) ** _rindex(2035), abs=0.02)
    assert r.irr_pct < base.irr_pct
    assert r.replacements_applied == [{'year': 2035, 'cost': 8000.0}]
    assert r.replacements_ignored == []
    for name in ('roi_pct', 'total_savings', 'total_return', 'payback_date',
                 'payback_date_p10', 'payback_date_p90', 'months_to_payback'):
        assert getattr(r, name) == getattr(base, name), name


def test_replacements_in_same_year_add_up():
    base = _rcalc()
    both = _rcalc(replacements=[(2035, 3000.0), (2035, 5000.0)])
    one = _rcalc(replacements=[(2035, 8000.0)])
    assert both.npv == pytest.approx(one.npv, abs=0.01)
    assert both.npv < base.npv
    assert len(both.replacements_applied) == 2


def test_replacement_in_past_year_after_commissioning_counts():
    base = _rcalc(discount_rate=0.04)
    r = _rcalc(discount_rate=0.04, replacements=[(2024, 1000.0)])
    assert base.npv - r.npv == pytest.approx(1000.0 / (1 + 0.04 / 12) ** _rindex(2024), abs=0.02)
    assert r.replacements_applied == [{'year': 2024, 'cost': 1000.0}]


@pytest.mark.parametrize('year', [2022, 2021, 2060])
def test_replacement_outside_horizon_is_ignored(year):
    base = _rcalc()
    r = _rcalc(replacements=[(year, 8000.0)])
    assert r.npv == base.npv and r.irr_pct == base.irr_pct
    assert r.replacements_applied == []
    assert r.replacements_ignored == [{'year': year, 'cost': 8000.0}]


def test_replacements_without_commissioning_date_are_empty():
    r = calculate([], replacements=[(2035, 8000.0)])
    assert r.replacements_applied == [] and r.replacements_ignored == []


@pytest.mark.parametrize('cost', [1e6, 1e9, 1e15, 1e300])
@pytest.mark.parametrize('year', [2023, 2030, 2047])
def test_huge_replacement_cost_never_raises(cost, year):
    r = _rcalc(replacements=[(year, cost)])
    assert r.irr_pct is None


@pytest.mark.parametrize('cashflows', [
    [-1.0, 1e300, -1e308],      # przepełnienie
    [-100.0, 1.0, -1e12],       # krok Newtona poza dziedzinę
    [-100.0, 200.0, -100.0],    # pochodna bliska zera
    [-20000.0] + [10.0] * 49 + [-9990.0] + [10.0] * 250,        # OverflowError w iteracji
    [-20000.0] + [300.0] * 149 + [-999999700.0] + [300.0] * 150,  # ZeroDivisionError w iteracji
])
def test_irr_degenerate_cashflows_return_number_or_none(cashflows):
    from pv_roi_tracker.roi import _irr
    r = _irr(cashflows)
    assert r is None or r > -1.0


@pytest.mark.parametrize('cashflows,rate', [
    ([-100.0, 110.0], 0.10), ([-100.0, 90.0], -0.10), ([-100.0, 0.0, 121.0], 0.10)])
def test_irr_known_values(cashflows, rate):
    from pv_roi_tracker.roi import _irr
    assert _irr(cashflows) == pytest.approx(rate, abs=1e-6)


def test_irr_pct_is_compounded_annual_rate(monkeypatch):
    from pv_roi_tracker import roi
    monkeypatch.setattr(roi, '_irr', lambda cfs: 0.01)
    assert _rcalc().irr_pct == pytest.approx(12.68)


def test_real_savings_subtract_month_with_loss():
    records = _rrecords()
    records[0].self_consumed_savings_pln = -20.0
    records[0].feedin_revenue_pln = 0.0
    records[0].battery_arbitrage_savings_pln = 0.0
    r = calculate(records, today=_RTODAY, gross_investment=51_900.0, subsidy=28_714.0, inflation=0.0)
    assert r.real_total_savings == pytest.approx(r.total_savings, abs=0.01)


def test_forecast_lifetime_replacement_lowers_all_bands_from_year():
    from pv_roi_tracker.roi import forecast_lifetime
    kw = dict(today=_RTODAY, gross_investment=51_900.0, subsidy=28_714.0)
    base = forecast_lifetime(_rrecords(), **kw)
    assert forecast_lifetime(_rrecords(), replacements=(), **kw) == base
    out = forecast_lifetime(_rrecords(), replacements=[(2035, 8000.0)], **kw)
    for before, after in zip(base['years'], out['years']):
        diff = 8000.0 if before['calendar_year'] >= 2035 else 0.0
        for k in ('cumulative_return_p10', 'cumulative_return_p50', 'cumulative_return_p90'):
            assert before[k] - after[k] == pytest.approx(diff, abs=0.02)
