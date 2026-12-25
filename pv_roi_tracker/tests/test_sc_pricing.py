"""zone_priced_self_consumption: autokonsumpcja PV wyceniana godzina po godzinie ceną strefy."""
import pytest

from pv_roi_tracker.models import MonthlyRecord, battery_benefit
from pv_roi_tracker.sc_pricing import battery_effect, battery_parts, zone_priced_self_consumption


def _price_map(prices):
    calls = []

    def price_at(hour):
        calls.append(hour)
        return prices.get(hour)

    return price_at, calls


def test_two_hours_different_zones_sum_kwh_times_price():
    produced = {'2026-07-01T10': 2.0, '2026-07-01T20': 1.0}
    exported = {'2026-07-01T10': 0.5, '2026-07-01T20': 0.0}
    price_at, _ = _price_map({'2026-07-01T10': 0.80, '2026-07-01T20': 0.60})
    kwh, pln = zone_priced_self_consumption(produced, exported, price_at)
    # 10h: 1.5 kWh × 0.80 = 1.20 ; 20h: 1.0 kWh × 0.60 = 0.60
    assert kwh == 2.5
    assert pln == 1.8


def test_export_greater_than_production_gives_zero_for_hour():
    produced = {'2026-07-01T12': 1.0}
    exported = {'2026-07-01T12': 3.0}
    price_at, calls = _price_map({'2026-07-01T12': 0.5})
    assert zone_priced_self_consumption(produced, exported, price_at) == (0.0, 0.0)
    assert calls == []


def test_monotonic_over_hour_prefixes():
    hours = [f'2026-07-01T{h:02d}' for h in range(24)]
    produced = {h: (1.0 if 8 <= int(h[-2:]) <= 16 else 0.0) for h in hours}
    exported = {h: 0.2 for h in hours}
    price_at, _ = _price_map({h: 0.7 for h in hours})
    last = -1.0
    for i in range(1, len(hours) + 1):
        prefix = hours[:i]
        p = {h: produced[h] for h in prefix}
        e = {h: exported[h] for h in prefix}
        result = zone_priced_self_consumption(p, e, price_at)
        assert result is not None
        assert result[1] >= last
        last = result[1]


def test_missing_price_for_hour_with_self_consumption_returns_none():
    produced = {'2026-07-01T10': 2.0, '2026-07-01T11': 2.0}
    exported = {'2026-07-01T10': 0.0, '2026-07-01T11': 0.0}
    price_at, _ = _price_map({'2026-07-01T10': 0.8})
    assert zone_priced_self_consumption(produced, exported, price_at) is None


def test_empty_produced_or_exported_returns_none():
    price_at, _ = _price_map({'2026-07-01T10': 0.8})
    assert zone_priced_self_consumption({}, {'2026-07-01T10': 0.0}, price_at) is None
    assert zone_priced_self_consumption({'2026-07-01T10': 1.0}, {}, price_at) is None


def test_hour_missing_in_exported_counts_as_zero_export():
    produced = {'2026-07-01T10': 2.0}
    exported = {'2026-07-01T09': 0.0}
    price_at, _ = _price_map({'2026-07-01T10': 0.5})
    assert zone_priced_self_consumption(produced, exported, price_at) == (2.0, 1.0)


def test_hours_without_self_consumption_do_not_call_price_at():
    produced = {'2026-07-01T10': 1.0, '2026-07-01T11': 1.0}
    exported = {'2026-07-01T10': 1.0, '2026-07-01T11': 5.0}
    price_at, calls = _price_map({})
    assert zone_priced_self_consumption(produced, exported, price_at) == (0.0, 0.0)
    assert calls == []


# ── battery_effect: efekt baterii godzina po godzinie ────────────────────────

_C, _E = '2026-07-01T03', '2026-07-01T18'  # tania / droga godzina


def test_battery_cheap_charge_expensive_discharge_gain_reduced_by_losses():
    price_at, _ = _price_map({_C: 0.5, _E: 1.0})
    zero = {_C: 0.0, _E: 0.0}
    res = battery_effect(zero, zero, {_C: 10.0}, {_E: 9.0}, price_at)
    assert res == pytest.approx(9.0 * 1.0 - 10.0 * 0.5)


def test_battery_pv_charge_same_price_discharge_is_negative_loss():
    price_at, _ = _price_map({_C: 1.0, _E: 1.0})
    res = battery_effect({_C: 10.0}, {_C: 0.0}, {_C: 10.0}, {_E: 9.0}, price_at)
    assert res == pytest.approx(-1.0)


def test_self_consumption_plus_battery_equals_house_minus_import():
    prices = {_C: 0.5, '2026-07-01T12': 0.8, _E: 1.2}
    produced = {_C: 0.0, '2026-07-01T12': 6.0, _E: 1.0}
    exported = {_C: 0.0, '2026-07-01T12': 2.0, _E: 0.0}
    charge = {_C: 3.0, '2026-07-01T12': 2.5}
    discharge = {_E: 4.0}
    house = {_C: 1.0, '2026-07-01T12': 2.0, _E: 6.0}
    imported = {h: house[h] - (produced[h] - exported[h] + discharge.get(h, 0.0) - charge.get(h, 0.0))
                for h in prices}
    price_at, _ = _price_map(prices)
    sc = zone_priced_self_consumption(produced, exported, price_at)[1]
    effect = battery_effect(produced, exported, charge, discharge, price_at)
    expected = sum((house[h] - imported[h]) * prices[h] for h in prices)
    assert sc + effect == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize('empty_role', [0, 1, 2, 3])
def test_battery_none_when_any_role_empty(empty_role):
    roles = [{_C: 1.0}, {_C: 0.0}, {_C: 1.0}, {_E: 1.0}]
    roles[empty_role] = {}
    price_at, _ = _price_map({_C: 0.5, _E: 1.0})
    assert battery_effect(*roles, price_at) is None


def test_battery_none_when_price_missing_for_nonzero_hour():
    price_at, _ = _price_map({_C: 0.5})
    assert battery_effect({_C: 0.0}, {_C: 0.0}, {_C: 1.0}, {_E: 1.0}, price_at) is None


def test_battery_zero_balance_hour_needs_no_price():
    price_at, calls = _price_map({_E: 1.0})
    res = battery_effect({_C: 2.0}, {_C: 0.0}, {_C: 0.0}, {_E: 1.0}, price_at)
    assert res == 1.0
    assert calls == [_E]


def _month_role(first_day, value, hour=12, days=30):
    return {f'2026-11-{d:02d}T{hour:02d}': value for d in range(first_day, days + 1)}


@pytest.mark.parametrize('first_day,priced', [(1, True), (2, True), (21, False)])
def test_battery_effect_rejects_role_covering_part_of_month(first_day, priced):
    full = _month_role(1, 1.0)
    got = battery_effect(full, full, full, _month_role(first_day, 1.0, hour=18), lambda h: 1.0)
    assert (got is not None) is priced


def test_battery_effect_allows_role_silent_on_last_day():
    full = _month_role(1, 1.0, days=3)
    assert battery_effect(_month_role(1, 1.0, days=2), full, full, full, lambda h: 1.0) is not None


def test_battery_effect_ignores_battery_export_to_grid():
    # rozładowanie oddane do sieci to przychód ze sprzedaży, nie oszczędność
    roles = {_C: 0.0, _E: 0.0}, {_C: 0.0, _E: 3.0}, {_C: 0.0}, {_E: 3.0}
    assert battery_effect(*roles, lambda h: 1.0) == 0.0


# ── battery_parts / battery_benefit: korzyść względem sprzedaży nadwyżki ────

def test_battery_parts_pv_charge_counted_before_grid():
    price_at, _ = _price_map({_C: 0.5, _E: 1.0})
    # nadwyżka PV 4 kWh w godzinie ładowania 10 kWh -> 4 z PV, 6 z sieci
    value, grid, pv = battery_parts({_C: 5.0, _E: 0.0}, {_C: 1.0, _E: 0.0},
                                    {_C: 10.0}, {_E: 9.0}, price_at)
    assert (value, grid, pv) == (9.0, 3.0, 4.0)


def test_battery_parts_none_on_missing_role_or_price():
    price_at, _ = _price_map({_C: 0.5})
    assert battery_parts({_C: 1.0}, {_C: 0.0}, {}, {_E: 1.0}, price_at) is None
    assert battery_parts({_C: 0.0}, {_C: 0.0}, {_C: 1.0}, {_E: 1.0}, price_at) is None


def test_battery_benefit_subtracts_forgone_export_revenue():
    rec = MonthlyRecord(2026, 6, battery_discharge_value_pln=100.0, battery_grid_charge_pln=5.0,
                        battery_forgone_export_kwh=150.0, feedin_price_pln_kwh=0.3)
    assert battery_benefit(rec) == 50.0


@pytest.mark.parametrize('missing', ['battery_discharge_value_pln', 'battery_grid_charge_pln',
                                     'battery_forgone_export_kwh', 'feedin_price_pln_kwh'])
def test_battery_benefit_none_without_any_input(missing):
    fields = dict(battery_discharge_value_pln=100.0, battery_grid_charge_pln=5.0,
                  battery_forgone_export_kwh=150.0, feedin_price_pln_kwh=0.3)
    fields[missing] = None
    assert battery_benefit(MonthlyRecord(2026, 6, **fields)) is None


def test_battery_parts_export_from_battery_not_valued_at_purchase_price():
    price_at, _ = _price_map({_C: 1.0, _E: 1.0})
    value, grid, forgone = battery_parts({_C: 5.0, _E: 0.0}, {_C: 0.0, _E: 2.0},
                                         {_C: 5.0}, {_E: 3.0}, price_at)
    assert (value, grid, forgone) == (1.0, 0.0, 3.0)
