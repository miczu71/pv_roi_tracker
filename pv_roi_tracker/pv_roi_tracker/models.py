from __future__ import annotations
from dataclasses import dataclass, asdict, field
from typing import Optional


def scale_zones(zones: Optional[dict], total: Optional[float]) -> Optional[dict]:
    """`{strefa: kWh}` tylko z niezerowych stref; przy `total` przeskalowane tak, by suma == total
    (reszta z zaokrągleń trafia do największej strefy). Bez danych → None."""
    used = {z: float(k) for z, k in (zones or {}).items() if k and k > 0}
    if not used:
        return None
    if total is None:
        return {z: round(k, 3) for z, k in used.items()}
    if total <= 0:
        return None
    ratio = total / sum(used.values())
    out = {z: round(k * ratio, 3) for z, k in used.items()}
    largest = max(out, key=out.get)
    out[largest] = round(out[largest] + total - sum(out.values()), 3)
    return out


@dataclass
class MonthlyRecord:
    year: int
    month: int  # 1-12

    produced_kwh: Optional[float] = None
    consumed_kwh: Optional[float] = None
    purchased_kwh: Optional[float] = None
    purchased_kwh_peak: Optional[float] = None
    purchased_kwh_offpeak: Optional[float] = None
    # Zakup per strefa {strefa: kWh}: peak/offpeak (liczniki G12W), morning_peak/evening_peak/other (G13).
    purchased_kwh_zones: Optional[dict] = None
    exported_kwh: Optional[float] = None
    self_consumed_kwh: Optional[float] = None
    buy_price_pln_kwh: Optional[float] = None
    feedin_price_pln_kwh: Optional[float] = None
    self_consumed_savings_pln: Optional[float] = None
    purchase_cost_pln: Optional[float] = None
    feedin_revenue_pln: Optional[float] = None
    specific_yield: Optional[float] = None
    # Efekt baterii (może być ujemny); sposób wyceny w battery_pricing.
    battery_arbitrage_savings_pln: Optional[float] = None
    rcem_status: str = 'confirmed'  # 'confirmed' | 'pending' | 'missing'
    projected_month_kwh: Optional[float] = None           # Solcast-based projection, current month only
    projected_month_savings_pln: Optional[float] = None   # Solcast × historical savings/kWh, current month only
    tariff: Optional[str] = None                           # 'G11' | 'G12W' | None (pre-invoice months)

    # v0.35.0 — schema_version 2. Added when the record's kWh basis moved from
    # monthly utility_meter snapshots to lifetime total_increasing meters,
    # dynamically resolved from HA's own Energy Dashboard configuration (see
    # live_reader.get_energy_dashboard_sources()). All Optional so v1 records
    # deserialize unchanged.
    #
    # self_consumed_kwh/consumed_kwh are ALWAYS derived here (produced-exported,
    # and self_consumed+imported respectively) — this installation has no
    # independent whole-house meter, so there is no "measured" alternative to
    # prefer. self_consumed_source is kept for provenance/future installs that
    # might have a real whole-house meter, not because this one does.
    self_consumed_source: Optional[str] = None   # 'derived' | 'sheet' (see note above)
    balance_residual_kwh: Optional[float] = None  # see balance.py — cross-family plausibility check, not a physical proof
    battery_charge_kwh: Optional[float] = None
    battery_discharge_kwh: Optional[float] = None
    source: Optional[str] = None                 # 'lts' | 'live' | 'invoice' | 'sheet'
    # The OTHER production-tracking family's own figure for the same month
    # (e.g. sensor.inverter_total_yield's own LTS change), fetched purely for
    # the balance.py cross-family plausibility check — never used to compute
    # produced_kwh itself. None if not computed (e.g. pre-0.35.0 records, or
    # the extra LTS fetch failed).
    cross_family_produced_kwh: Optional[float] = None
    # Sposób wyceny autokonsumpcji: 'hourly_zone' | 'monthly_avg' | 'manual' | None (brak wyceny).
    sc_pricing: Optional[str] = None
    # Wycena efektu baterii: 'hourly' | 'monthly_rate' | 'manual' | None (stare rekordy lub brak wartości).
    battery_pricing: Optional[str] = None
    # Składniki korzyści z baterii (sc_pricing.battery_parts); NIE wchodzą do oszczędności ani ROI.
    battery_discharge_value_pln: Optional[float] = None
    battery_grid_charge_pln: Optional[float] = None
    battery_forgone_export_kwh: Optional[float] = None

    def key(self) -> tuple[int, int]:
        return (self.year, self.month)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> MonthlyRecord:
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


BATTERY_PARTS_FIELDS = ('battery_discharge_value_pln', 'battery_grid_charge_pln', 'battery_forgone_export_kwh')


def battery_benefit(r: MonthlyRecord) -> Optional[float]:
    """Korzyść z baterii względem sprzedaży zmagazynowanej nadwyżki po RCEm; None gdy brak danych."""
    value, grid, forgone_kwh = (getattr(r, f) for f in BATTERY_PARTS_FIELDS)
    if None in (value, grid, forgone_kwh, r.feedin_price_pln_kwh):
        return None
    return round(value - grid - forgone_kwh * r.feedin_price_pln_kwh, 2)
