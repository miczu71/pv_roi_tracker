"""
MQTT discovery publisher for PV ROI sensors.

Publishes the _SENSORS list (+ health) under a single 'PV ROI Tracker' device
using HA MQTT discovery.
Uses paho-mqtt with loop_start() so publishing runs from the main thread
while paho reconnects in the background automatically.
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any, NamedTuple, Optional

import paho.mqtt.client as mqtt

from .roi import RoiResult

logger = logging.getLogger(__name__)

_DEVICE_ID     = 'pv_roi_tracker'
_AVAIL_TOPIC   = 'pv_roi/availability'
_STATE_PREFIX  = 'pv_roi/sensors'
_DISC_PREFIX   = 'homeassistant'


class _Sensor(NamedTuple):
    slug: str
    name: str
    attr: Optional[str]        # RoiResult attribute, or None for special handling
    unit: Optional[str]
    device_class: Optional[str]
    state_class: Optional[str]
    icon: Optional[str]


_SENSORS: list[_Sensor] = [
    _Sensor('roi_pct',                  'PV ROI',                     'roi_pct',                  '%',       None,       'measurement',      'mdi:percent'),
    _Sensor('payback_years',            'PV Payback Remaining',        'years_to_payback',          'years',   None,       'measurement',      'mdi:calendar-clock'),
    _Sensor('payback_date',             'PV Payback Date',             'payback_date',              None,      'date',     None,               'mdi:calendar-check'),
    _Sensor('total_savings',            'PV Total Savings',            'total_savings',             'PLN',     'monetary', 'total', 'mdi:cash-plus'),
    _Sensor('self_consumption_savings', 'PV Self-Consumption Savings', 'self_consumption_savings',  'PLN',     'monetary', 'total', 'mdi:home-lightning-bolt'),
    _Sensor('feedin_revenue',           'PV Feed-in Revenue',          'feedin_revenue',            'PLN',     'monetary', 'total', 'mdi:transmission-tower-export'),
    _Sensor('net_investment',           'PV Net Investment',           None,                        'PLN',     'monetary', None,      'mdi:bank'),
    _Sensor('monthly_avg_savings',      'PV Monthly Avg Savings',      'monthly_avg_savings',       'PLN',     'monetary', None,      'mdi:chart-line'),
    _Sensor('total_produced_kwh',       'PV Total Produced',           'total_produced_kwh',        'kWh',     'energy',   'total_increasing', 'mdi:solar-power'),
    _Sensor('total_exported_kwh',       'PV Total Exported',           'total_exported_kwh',        'kWh',     'energy',   'total_increasing', 'mdi:transmission-tower'),
    _Sensor('specific_yield',           'PV Specific Yield',           'specific_yield_lifetime',   'kWh/kWp', None,       'total_increasing', 'mdi:chart-bar'),
    _Sensor('battery_arbitrage_savings', 'PV Battery Arbitrage Savings', 'battery_arbitrage_savings', 'PLN',    'monetary', 'total', 'mdi:battery-charging'),
    # 'total', not 'total_increasing': net_profit is legitimately negative
    # before payback and can move either direction month to month (see
    # docs/AUDIT_2026_08_10.md, point D) — total_increasing requires a
    # monotonically non-decreasing, non-negative series. HA also forbids
    # 'measurement' for device_class 'monetary' (only None or 'total' allowed),
    # and this isn't a running sum, so state_class is None.
    _Sensor('net_profit',              'PV Net Profit',               'net_profit',                'PLN',     'monetary', None,       'mdi:cash-multiple'),
    _Sensor('current_month_savings',      'PV Savings This Month',          None,                          'PLN',  'monetary', None,      'mdi:calendar-today'),
    _Sensor('rcem_scrape_status',         'RCEm Scrape Status',             None,                          None,   None,       None,               'mdi:cloud-sync'),
    # Solcast projection
    _Sensor('projected_month_kwh',        'PV Projected Month kWh',         None,                          'kWh',  'energy',   'measurement',      'mdi:solar-power-variant'),
    _Sensor('projected_month_savings',    'PV Projected Month Savings',     None,                          'PLN',  'monetary', None,      'mdi:chart-timeline-variant'),
    # Financial analysis
    _Sensor('real_total_savings',         'PV Real Total Savings',          'real_total_savings',          'PLN',  'monetary', 'total', 'mdi:cash-check'),
    _Sensor('real_roi_pct',               'PV Real ROI',                    'real_roi_pct',                '%',    None,       'measurement',      'mdi:percent-outline'),
    _Sensor('npv',                        'PV NPV',                         'npv',                         'PLN',  'monetary', None,      'mdi:bank-outline'),
    _Sensor('irr_pct',                    'PV IRR',                         'irr_pct',                     '%',    None,       'measurement',      'mdi:trending-up'),
    _Sensor('vs_bond_delta',              'PV vs Bond Delta',               'counterfactual_delta',        'PLN',  'monetary', None,      'mdi:scale-balance'),
    _Sensor('cumulative_inflation',       'PV Cumulative Inflation',        'cumulative_inflation_pct',    '%',    None,       'measurement',      'mdi:trending-up'),
    # Wskaźniki energetyczne (v0.17.0)
    _Sensor('self_consumption_rate',      'PV Self-Consumption Rate',       'self_consumption_rate_pct',   '%',    None,       'measurement',      'mdi:home-percent'),
    _Sensor('autarky',                    'PV Autarky',                     'autarky_pct',                 '%',    None,       'measurement',      'mdi:home-battery'),
    _Sensor('co2_avoided',                'PV CO2 Avoided',                 'co2_avoided_kg',              'kg',   None,       'total_increasing', 'mdi:molecule-co2'),
    _Sensor('yoy_yield_delta',            'PV YoY Yield Delta',             'yoy_yield_delta_pct',         '%',    None,       'measurement',      'mdi:sun-clock'),
    # Alert „poniżej oczekiwań" (v0.27.0)
    _Sensor('underperformance_pct',       'PV Underperformance',            'underperformance_pct',        '%',    None,       'measurement',      'mdi:solar-power-variant-outline'),
    _Sensor('underperformance_flag',      'PV Underperformance Flag',       'underperformance_flag',       None,   None,       None,               'mdi:alert-circle-outline'),
    # Depozyt prosumencki (v0.17.0)
    _Sensor('deposit_balance_est',        'PV Deposit Balance Est',         None,                          'PLN',  'monetary', None,      'mdi:piggy-bank'),
    _Sensor('deposit_expiring_30d',       'PV Deposit Expiring 30d',        None,                          'PLN',  'monetary', None,      'mdi:timer-sand'),
    # Symulacja depozytu w Tauronie (następna faktura, zasilenie bieżącego miesiąca)
    _Sensor('deposit_next_invoice_use',   'PV Deposit Next Invoice Use',    None,                          'PLN',  'monetary', None,      'mdi:invoice-text-minus-outline'),
    _Sensor('deposit_after_next_invoice', 'PV Deposit After Next Invoice',  None,                          'PLN',  'monetary', None,      'mdi:piggy-bank-outline'),
    _Sensor('deposit_month_accrual_est',  'PV Deposit Month Accrual Est',   None,                          'PLN',  'monetary', None,      'mdi:cash-clock'),
    _Sensor('next_invoice_amount',        'PV Next Invoice Amount',         None,                          'PLN',  'monetary', None,      'mdi:invoice-text-clock-outline'),
    # Rozbudowa magazynu — symulacja drugiego modułu (v0.30.0)
    _Sensor('battery_expansion_savings',  'PV Battery Expansion Avg Savings', None,                        'PLN',  'monetary', None,      'mdi:battery-plus'),
    _Sensor('battery_expansion_payback',  'PV Battery Expansion Payback',   None,                          'years', None,      'measurement',      'mdi:battery-clock'),
    # Symulacja taryf (wariant A): koszt brutto bieżącego miesiąca, suma 12 mies., najtańsza
    _Sensor('tariffsim_month_g11', 'PV Tariff Sim Month G11', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_month_g12', 'PV Tariff Sim Month G12', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_month_g12w', 'PV Tariff Sim Month G12w', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_month_g13', 'PV Tariff Sim Month G13', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_month_g13s', 'PV Tariff Sim Month G13s', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_month_dyn_a', 'PV Tariff Sim Month Dyn A', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_month_dyn_b', 'PV Tariff Sim Month Dyn B', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_12m_g11', 'PV Tariff Sim 12M G11', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_g12', 'PV Tariff Sim 12M G12', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_g12w', 'PV Tariff Sim 12M G12w', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_g13', 'PV Tariff Sim 12M G13', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_g13s', 'PV Tariff Sim 12M G13s', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_dyn_a', 'PV Tariff Sim 12M Dyn A', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_dyn_b', 'PV Tariff Sim 12M Dyn B', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_c_g12', 'PV Tariff Sim 12M C G12', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_c_g12w', 'PV Tariff Sim 12M C G12w', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_c_g13', 'PV Tariff Sim 12M C G13', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_c_g13s', 'PV Tariff Sim 12M C G13s', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_best_variant', 'PV Tariff Sim Best Variant', None, None, None, None, 'mdi:trophy-outline'),
    _Sensor('tariffsim_best_cost', 'PV Tariff Sim Best Cost', None, 'PLN', 'monetary', None, 'mdi:cash'),
    _Sensor('tariffsim_best_saving', 'PV Tariff Sim Best Saving', None, 'PLN', 'monetary', None, 'mdi:piggy-bank-outline'),
    _Sensor('tariffsim_cheapest', 'PV Tariff Sim Cheapest', None, None, None, None, 'mdi:medal'),
    _Sensor('tariffsim_baseline_tariff', 'PV Tariff Sim Baseline Tariff', None, None, None, None, 'mdi:flash'),
    _Sensor('tariffsim_month_baseline', 'PV Tariff Sim Month Baseline', None, 'PLN', 'monetary', None, 'mdi:calendar-month'),
    _Sensor('tariffsim_12m_baseline', 'PV Tariff Sim 12M Baseline', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_12m_c_baseline', 'PV Tariff Sim 12M C Baseline', None, 'PLN', 'monetary', None, 'mdi:calendar-range'),
    _Sensor('tariffsim_saving_vs_baseline', 'PV Tariff Sim Saving vs Baseline', None, 'PLN', 'monetary', None, 'mdi:piggy-bank-outline'),
    _Sensor('current_tariff', 'PV Current Tariff', None, None, None, None, 'mdi:flash'),
    # Latest-invoice rates (v0.20.0) — single source of truth for energy_simulation.yaml
    # and the tariff UI; values come from invoice_rates (see _render_value), not RoiResult.
    # NOTE: per-kWh rates are NOT device_class 'monetary' — HA's monetary class requires a
    # currency unit (PLN), and 'PLN/kWh' triggers warnings + blocks long-term stats.
    # Only the whole-PLN/month fixed_* charges keep device_class 'monetary'.
    _Sensor('rate_energy_peak_net',       'PV Rate Energy Peak',            None,                          'PLN/kWh', None,       'measurement', 'mdi:flash'),
    _Sensor('rate_energy_offpeak_net',    'PV Rate Energy Offpeak',         None,                          'PLN/kWh', None,       'measurement', 'mdi:flash-outline'),
    _Sensor('rate_dist_var_peak_net',     'PV Rate Dist Var Peak',          None,                          'PLN/kWh', None,       'measurement', 'mdi:transmission-tower'),
    _Sensor('rate_dist_var_offpeak_net',  'PV Rate Dist Var Offpeak',       None,                          'PLN/kWh', None,       'measurement', 'mdi:transmission-tower'),
    _Sensor('rate_jakosciowa_net',        'PV Rate Jakościowa',             None,                          'PLN/kWh', None,       'measurement', 'mdi:certificate'),
    _Sensor('rate_oze_net',               'PV Rate OZE',                    None,                          'PLN/kWh', None,       'measurement', 'mdi:leaf'),
    _Sensor('rate_kogeneracja_net',       'PV Rate Kogeneracja',            None,                          'PLN/kWh', None,       'measurement', 'mdi:factory'),
    _Sensor('fixed_mocowa_net',           'PV Fixed Mocowa',                None,                          'PLN',     'monetary', None, 'mdi:gauge'),
    _Sensor('fixed_abonament_net',        'PV Fixed Abonament',             None,                          'PLN',     'monetary', None, 'mdi:receipt'),
    _Sensor('fixed_stalysieciowy_net',    'PV Fixed Stały Sieciowy',        None,                          'PLN',     'monetary', None, 'mdi:transmission-tower'),
    _Sensor('fixed_total_net',            'PV Fixed Total Net',             None,                          'PLN',     'monetary', None, 'mdi:sigma'),
    _Sensor('rate_peak_gross',            'PV Rate Peak Gross',             None,                          'PLN/kWh', None,       'measurement', 'mdi:cash'),
    _Sensor('rate_offpeak_gross',         'PV Rate Offpeak Gross',          None,                          'PLN/kWh', None,       'measurement', 'mdi:cash-outline'),
    _Sensor('rate_morning_gross',         'PV Rate Morning Gross',          None,                          'PLN/kWh', None,       'measurement', 'mdi:weather-sunset-up'),
    _Sensor('rate_evening_gross',         'PV Rate Evening Gross',          None,                          'PLN/kWh', None,       'measurement', 'mdi:weather-sunset-down'),
    _Sensor('rate_other_gross',           'PV Rate Other Gross',            None,                          'PLN/kWh', None,       'measurement', 'mdi:cash-multiple'),
]

# slug → key in the invoice_rates dict (web.latest_invoice_rates()) for the
# sensors above. Kept separate from _SENSORS so the table stays scannable.
_INVOICE_RATE_SENSORS: dict[str, str] = {
    'rate_energy_peak_net':      'energy_peak_net',
    'rate_energy_offpeak_net':   'energy_offpeak_net',
    'rate_dist_var_peak_net':    'dist_var_peak_net',
    'rate_dist_var_offpeak_net': 'dist_var_offpeak_net',
    'rate_jakosciowa_net':       'dist_jakosciowa_net',
    'rate_oze_net':              'dist_oze_net',
    'rate_kogeneracja_net':      'dist_kogeneracja_net',
    'fixed_mocowa_net':          'fixed_mocowa_net',
    'fixed_abonament_net':       'fixed_abonament_net',
    'fixed_stalysieciowy_net':   'fixed_stalysieciowy_net',
    'fixed_total_net':           'fixed_total_net',
    'rate_peak_gross':           'peak_gross',
    'rate_offpeak_gross':        'offpeak_gross',
    'rate_morning_gross':        'morning_gross',
    'rate_evening_gross':        'evening_gross',
    'rate_other_gross':          'other_gross',
}

# Sensors removed in previous versions — clear their retained discovery messages on connect.
_TOMBSTONED_SLUGS: list[str] = ['rcem_current_month', 'tariffsim_saving_vs_g12w']

# Health sensor — publikowany osobno (stan + atrybuty JSON z detalami zadań).
_HEALTH_SLUG = 'health'

# Harmonogram mostów JIT (taryfy strefowe) — stan = bieżąca taryfa, atrybuty = JSON.
_JIT_SLUG = 'jit_schedule'

# Moduł taryf — strefa (atrybuty JSON z harmonogramem 48 h) i cena brutto bieżącej godziny.
_TARIFF_ZONE_SLUG = 'tariff_zone'
_TARIFF_PRICE_SLUG = 'tariff_price'

# Ceny dynamiczne (tariff_dynamic) — cena brutto bieżącej godziny + atrybuty JSON (harmonogram, składniki).
_DYN_A_PRICE_SLUG = 'dyn_a_price'
_DYN_B_PRICE_SLUG = 'dyn_b_price'


def _state_topic(slug: str) -> str:
    return f'{_STATE_PREFIX}/{slug}/state'


def _disc_topic(slug: str) -> str:
    return f'{_DISC_PREFIX}/sensor/{_DEVICE_ID}/{slug}/config'


def _tariff_sim_value(slug: str, tariff_sim: Optional[dict]) -> Any:
    """Wartość sensora `tariffsim_*` z payloadu tariff_job; brak danych → None."""
    sim = tariff_sim or {}
    if slug == 'tariffsim_cheapest':
        return (sim.get('last12') or {}).get('cheapest')
    baseline = sim.get('baseline_tariff') or 'G12w'
    if slug == 'tariffsim_baseline_tariff':
        return sim.get('baseline_tariff')
    if slug == 'tariffsim_saving_vs_baseline':
        return (sim.get('last12') or {}).get('saving_vs_baseline')
    if slug.startswith('tariffsim_best_'):
        best = (sim.get('best_year') or {}).get('best') or {}
        if slug == 'tariffsim_best_variant':
            return f"{best['tariff']} {best['variant']}" if best else None
        return best.get('gross' if slug == 'tariffsim_best_cost' else 'saving_pln')
    if slug.startswith('tariffsim_month_'):
        gross = (sim.get('current_month') or {}).get('gross') or {}
        part = slug[len('tariffsim_month_'):]
    elif slug.startswith('tariffsim_12m_c_'):
        gross = (sim.get('last12') or {}).get('gross_c') or {}
        part = slug[len('tariffsim_12m_c_'):]
    else:
        gross = (sim.get('last12') or {}).get('gross') or {}
        part = slug[len('tariffsim_12m_'):]
    if part == 'baseline':
        part = baseline.lower()
    for name, val in gross.items():          # klucze w payloadzie: G12w, dyn_a; slug małymi
        if name.lower() == part:
            return val
    return None


_DEPOSIT_SIM_SLUGS = ('deposit_next_invoice_use', 'deposit_after_next_invoice',
                      'deposit_month_accrual_est', 'next_invoice_amount')


def _render_value(sensor: _Sensor, result: RoiResult,
                  current_month_savings: Optional[float] = None,
                  rcem_scrape_status: Optional[str] = None,
                  projected_month_kwh: Optional[float] = None,
                  projected_month_savings: Optional[float] = None,
                  deposit_balance: Optional[float] = None,
                  deposit_expiring_30d: Optional[float] = None,
                  invoice_rates: Optional[dict] = None,
                  battery_expansion: Optional[dict] = None,
                  tariff_sim: Optional[dict] = None,
                  current_tariff: Optional[str] = None,
                  extra_values: Optional[dict] = None) -> str:
    if sensor.slug == 'net_investment':
        v: Any = round(result.gross_investment - result.subsidy, 2)
    elif sensor.slug == 'current_month_savings':
        v = current_month_savings
    elif sensor.slug == 'rcem_scrape_status':
        v = rcem_scrape_status
    elif sensor.slug == 'projected_month_kwh':
        v = projected_month_kwh
    elif sensor.slug == 'projected_month_savings':
        v = projected_month_savings
    elif sensor.slug == 'deposit_balance_est':
        v = deposit_balance
    elif sensor.slug == 'deposit_expiring_30d':
        v = deposit_expiring_30d
    elif sensor.slug in _DEPOSIT_SIM_SLUGS:
        v = (extra_values or {}).get(sensor.slug)
        if v is None:
            return 'None'
    elif sensor.slug == 'battery_expansion_savings':
        v = (battery_expansion or {}).get('monthly_avg_savings')
    elif sensor.slug == 'battery_expansion_payback':
        v = (battery_expansion or {}).get('payback_years')
    elif sensor.slug.startswith('tariffsim_'):
        v = _tariff_sim_value(sensor.slug, tariff_sim)
    elif sensor.slug == 'current_tariff':
        v = current_tariff
    elif sensor.slug in _INVOICE_RATE_SENSORS:
        v = (invoice_rates or {}).get(_INVOICE_RATE_SENSORS[sensor.slug])
    else:
        v = getattr(result, sensor.attr) if sensor.attr else None

    if v is None:
        return 'unknown'
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return str(round(v, 4))
    return str(v)


class MQTTPublisher:
    def __init__(self, host: str, port: int, user: str, password: str, version: str = '0.2.0') -> None:
        self._host = host
        self._port = port
        self._version = version
        self._connected = False

        # Callback API v1 is deprecated in paho-mqtt 2.x and gone entirely in 3.x
        # (see requirements.txt note) — v2 callback signatures below.
        self._client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                                   client_id=_DEVICE_ID, clean_session=True)
        if user:
            self._client.username_pw_set(user, password)
        self._client.will_set(_AVAIL_TOPIC, 'offline', retain=True)
        self._client.on_connect    = self._on_connect
        self._client.on_disconnect = self._on_disconnect

    # ── Connection lifecycle ──────────────────────────────────────────────────

    def connect(self) -> None:
        self._client.connect_async(self._host, self._port, keepalive=60)
        self._client.loop_start()

    def disconnect(self) -> None:
        self._client.publish(_AVAIL_TOPIC, 'offline', retain=True)
        self._client.loop_stop()
        self._client.disconnect()

    def _on_connect(self, client, userdata, connect_flags, reason_code, properties=None) -> None:
        if reason_code == 0:
            self._connected = True
            logger.info('MQTT connected to %s:%d', self._host, self._port)
            self._publish_discovery()
            client.publish(_AVAIL_TOPIC, 'online', retain=True)
        else:
            logger.error('MQTT connect failed (reason_code=%s)', reason_code)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None) -> None:
        self._connected = False
        if reason_code != 0:
            logger.warning('MQTT unexpectedly disconnected (reason_code=%s) — paho will reconnect',
                           reason_code)

    # ── Discovery ─────────────────────────────────────────────────────────────

    def _publish_discovery(self) -> None:
        device = {
            'identifiers': [_DEVICE_ID],
            'name': 'PV ROI Tracker',
            'manufacturer': 'Custom',
            'model': 'pv_roi_tracker',
            'sw_version': self._version,
        }
        for s in _SENSORS:
            payload: dict = {
                'name':               s.name,
                'unique_id':          f'{_DEVICE_ID}_{s.slug}',
                'state_topic':        _state_topic(s.slug),
                'availability_topic': _AVAIL_TOPIC,
                'device':             device,
            }
            if s.unit:         payload['unit_of_measurement'] = s.unit
            if s.device_class: payload['device_class']        = s.device_class
            if s.state_class:  payload['state_class']         = s.state_class
            if s.icon:         payload['icon']                 = s.icon
            self._client.publish(_disc_topic(s.slug), json.dumps(payload), retain=True)
        health_payload = {
            'name':                  'PV ROI Tracker Health',
            'unique_id':             f'{_DEVICE_ID}_{_HEALTH_SLUG}',
            'state_topic':           _state_topic(_HEALTH_SLUG),
            'json_attributes_topic': f'{_STATE_PREFIX}/{_HEALTH_SLUG}/attributes',
            'availability_topic':    _AVAIL_TOPIC,
            'device':                device,
            'icon':                  'mdi:heart-pulse',
        }
        self._client.publish(_disc_topic(_HEALTH_SLUG), json.dumps(health_payload), retain=True)
        jit_payload = {
            'name':                  'PV JIT Schedule',
            'unique_id':             f'{_DEVICE_ID}_{_JIT_SLUG}',
            'state_topic':           _state_topic(_JIT_SLUG),
            'json_attributes_topic': f'{_STATE_PREFIX}/{_JIT_SLUG}/attributes',
            'availability_topic':    _AVAIL_TOPIC,
            'device':                device,
            'icon':                  'mdi:battery-clock',
        }
        self._client.publish(_disc_topic(_JIT_SLUG), json.dumps(jit_payload), retain=True)
        tariff_zone_payload = {
            'name':                  'PV Tariff Zone',
            'unique_id':             f'{_DEVICE_ID}_{_TARIFF_ZONE_SLUG}',
            'state_topic':           _state_topic(_TARIFF_ZONE_SLUG),
            'json_attributes_topic': f'{_STATE_PREFIX}/{_TARIFF_ZONE_SLUG}/attributes',
            'availability_topic':    _AVAIL_TOPIC,
            'device':                device,
            'icon':                  'mdi:clock-time-four-outline',
        }
        self._client.publish(_disc_topic(_TARIFF_ZONE_SLUG), json.dumps(tariff_zone_payload), retain=True)
        tariff_price_payload = {
            'name':                  'PV Tariff Price',
            'unique_id':             f'{_DEVICE_ID}_{_TARIFF_PRICE_SLUG}',
            'state_topic':           _state_topic(_TARIFF_PRICE_SLUG),
            'availability_topic':    _AVAIL_TOPIC,
            'device':                device,
            'unit_of_measurement':   'PLN/kWh',
            'state_class':           'measurement',
            'icon':                  'mdi:cash-clock',
        }
        self._client.publish(_disc_topic(_TARIFF_PRICE_SLUG), json.dumps(tariff_price_payload), retain=True)
        for slug, name in ((_DYN_A_PRICE_SLUG, 'PV Dyn A Price'), (_DYN_B_PRICE_SLUG, 'PV Dyn B Price')):
            dyn_price_payload = {
                'name':                  name,
                'unique_id':             f'{_DEVICE_ID}_{slug}',
                'state_topic':           _state_topic(slug),
                'json_attributes_topic': f'{_STATE_PREFIX}/{slug}/attributes',
                'availability_topic':    _AVAIL_TOPIC,
                'device':                device,
                'unit_of_measurement':   'PLN/kWh',
                'state_class':           'measurement',
                'icon':                  'mdi:cash-clock',
            }
            self._client.publish(_disc_topic(slug), json.dumps(dyn_price_payload), retain=True)
        for slug in _TOMBSTONED_SLUGS:
            self._client.publish(_disc_topic(slug), '', retain=True)
        logger.info('MQTT discovery published for %d sensors', len(_SENSORS) + 6)

    # ── State publishing ──────────────────────────────────────────────────────

    def publish_roi(self, result: RoiResult,
                    current_month_savings: Optional[float] = None,
                    rcem_scrape_status: Optional[str] = None,
                    projected_month_kwh: Optional[float] = None,
                    projected_month_savings: Optional[float] = None,
                    deposit_balance: Optional[float] = None,
                    deposit_expiring_30d: Optional[float] = None,
                    invoice_rates: Optional[dict] = None,
                    battery_expansion: Optional[dict] = None,
                    tariff_sim: Optional[dict] = None,
                    current_tariff: Optional[str] = None,
                    extra_values: Optional[dict] = None) -> None:
        if not self._connected:
            logger.debug('MQTT not connected — skipping publish')
            return
        for s in _SENSORS:
            payload = _render_value(s, result, current_month_savings, rcem_scrape_status,
                                    projected_month_kwh, projected_month_savings,
                                    deposit_balance, deposit_expiring_30d, invoice_rates,
                                    battery_expansion, tariff_sim, current_tariff,
                                    extra_values)
            self._client.publish(_state_topic(s.slug), payload, retain=True)
        logger.debug('Published ROI state to MQTT (roi_pct=%.2f%%)', result.roi_pct)

    def publish_health(self, state: str, attributes: dict) -> None:
        """Publikuje stan zdrowia add-onu: 'ok' | 'degraded' | 'error' + atrybuty zadań."""
        if not self._connected:
            return
        self._client.publish(_state_topic(_HEALTH_SLUG), state, retain=True)
        self._client.publish(f'{_STATE_PREFIX}/{_HEALTH_SLUG}/attributes',
                             json.dumps(attributes, ensure_ascii=False), retain=True)

    def publish_jit_schedule(self, state: str, attributes: dict) -> bool:
        """Publikuje harmonogram mostów JIT: stan = bieżąca taryfa lub 'unknown' + atrybuty JSON.
        Zwraca False, gdy klient jest rozłączony (nic nie publikuje), True po publikacji."""
        if not self._connected:
            return False
        self._client.publish(_state_topic(_JIT_SLUG), state, retain=True)
        self._client.publish(f'{_STATE_PREFIX}/{_JIT_SLUG}/attributes',
                             json.dumps(attributes, ensure_ascii=False), retain=True)
        return True

    def publish_tariff(self, payload: dict) -> bool:
        """Publikuje encje modułu taryf (`feed_payload`): strefa + atrybuty JSON oraz cena brutto.
        Zwraca False, gdy klient jest rozłączony (nic nie publikuje), True po publikacji."""
        if not self._connected:
            return False
        self._client.publish(_state_topic(_TARIFF_ZONE_SLUG), payload['state'], retain=True)
        self._client.publish(f'{_STATE_PREFIX}/{_TARIFF_ZONE_SLUG}/attributes',
                             json.dumps(payload['attributes'], ensure_ascii=False), retain=True)
        self._client.publish(_state_topic(_TARIFF_PRICE_SLUG), str(payload['price']), retain=True)
        return True

    def publish_tariff_dynamic(self, payloads: dict) -> bool:
        """Publikuje encje cen dynamicznych (`tariff_dynamic.dynamic_feed_payload`): stan = cena brutto
        bieżącej godziny ('None' bez ceny) + atrybuty JSON. Zwraca False, gdy rozłączony."""
        if not self._connected:
            return False
        for name, slug in (('dyn_a', _DYN_A_PRICE_SLUG), ('dyn_b', _DYN_B_PRICE_SLUG)):
            p = payloads[name]
            # atrybuty przed stanem: przerwane połączenie nie zostawi nowej ceny ze starym harmonogramem
            self._client.publish(f'{_STATE_PREFIX}/{slug}/attributes',
                                 json.dumps(p['attributes'], ensure_ascii=False), retain=True)
            self._client.publish(_state_topic(slug), str(p['price']), retain=True)
        return True
