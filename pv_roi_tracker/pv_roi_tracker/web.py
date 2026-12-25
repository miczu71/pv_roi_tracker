"""Flask web UI — serves the ROI dashboard on the add-on ingress port."""
from __future__ import annotations

import calendar
import csv
import io
import logging
import re
import threading
from collections import OrderedDict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from flask import Flask, Response, jsonify, request

from . import __version__
from .invoice_parser import _G13_ZONE_FIELDS
from .models import battery_benefit, MonthlyRecord
from .tariff_invoice_check import G13_ZONES
from .tariff_zones import THREE_ZONE_TARIFFS
from .roi import RoiResult, _msav, bill_comparison as _bill_comparison, month_bills as _month_bills, underperformance_analysis as _underperformance_analysis
from .tariff_analysis import _month_label

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50 MB per request — bounds batch PDF uploads
log = logging.getLogger(__name__)

_lock = threading.Lock()
_rcem_override_callback = None
_historic_patch_callback = None
_reread_month_callback = None
_invoice_reconcile_callback = None
_invoice_remove_callback = None
_invoice_train_callback = None
_simulate_rebase_callback = None
_apply_rebase_callback = None
_simulate_sc_reprice_callback = None
_apply_sc_reprice_callback = None
_invoice_path = None
_layouts_path = None
_tariff_overrides_path = None
_tariff_guard_path = None
_ebok_sync_callback = None
_ebok_status_callback = None
_ebok_diag_callback = None
_ebok_payment_status_callback = None
_ebok_payment_dismiss_callback = None


def set_rcem_override_callback(fn) -> None:
    global _rcem_override_callback
    _rcem_override_callback = fn


def set_historic_patch_callback(fn) -> None:
    global _historic_patch_callback
    _historic_patch_callback = fn


def set_reread_month_callback(fn) -> None:
    global _reread_month_callback
    _reread_month_callback = fn


def set_simulate_rebase_callback(fn) -> None:
    global _simulate_rebase_callback
    _simulate_rebase_callback = fn


def set_apply_rebase_callback(fn) -> None:
    global _apply_rebase_callback
    _apply_rebase_callback = fn


def set_simulate_sc_reprice_callback(fn) -> None:
    global _simulate_sc_reprice_callback
    _simulate_sc_reprice_callback = fn


def set_apply_sc_reprice_callback(fn) -> None:
    global _apply_sc_reprice_callback
    _apply_sc_reprice_callback = fn


def set_invoice_reconcile_callback(fn) -> None:
    global _invoice_reconcile_callback
    _invoice_reconcile_callback = fn


def set_invoice_path(path) -> None:
    global _invoice_path
    _invoice_path = path


def set_invoice_remove_callback(fn) -> None:
    global _invoice_remove_callback
    _invoice_remove_callback = fn


def set_invoice_train_callback(fn) -> None:
    global _invoice_train_callback
    _invoice_train_callback = fn


def set_ebok_sync_callback(fn) -> None:
    """fn() -> dict — runs one eBOK sync (missing-invoice pull) synchronously and
    returns a JSON-able summary. See main.py `ebok_job`."""
    global _ebok_sync_callback
    _ebok_sync_callback = fn


def set_ebok_diag_callback(fn) -> None:
    """fn() -> dict — read-only probe of the eBOK document list and what a sync would import."""
    global _ebok_diag_callback
    _ebok_diag_callback = fn


def set_ebok_status_callback(fn) -> None:
    """fn() -> dict — last-sync/blocked-until state for the UI, without triggering a sync."""
    global _ebok_status_callback
    _ebok_status_callback = fn


def set_ebok_payment_status_callback(fn) -> None:
    """fn() -> dict — cached nearest-unpaid-invoice status for the top-of-page bar
    (docs/ROADMAP_EBOK_PAYMENT_STATUS.md Etap 3). Never triggers a live eBOK call."""
    global _ebok_payment_status_callback
    _ebok_payment_status_callback = fn


def set_ebok_payment_dismiss_callback(fn) -> None:
    """fn(signature) -> bool — zignoruj bieżącą rozbieżność wpłat; False, gdy takiej nie ma."""
    global _ebok_payment_dismiss_callback
    _ebok_payment_dismiss_callback = fn


def set_layouts_path(path) -> None:
    global _layouts_path
    _layouts_path = path


def set_tariff_overrides_path(path) -> None:
    global _tariff_overrides_path
    _tariff_overrides_path = path


def set_tariff_guard_path(path) -> None:
    global _tariff_guard_path
    _tariff_guard_path = path


_battery_config_path = None
_battery_config_callback = None


def set_battery_config_path(path) -> None:
    global _battery_config_path
    _battery_config_path = path


def set_battery_config_callback(fn) -> None:
    """fn(BatteryConfig) — zapisuje konfigurację i przelicza symulację magazynu."""
    global _battery_config_callback
    _battery_config_callback = fn


_tariff_settings_path = None
_tariff_settings_callback = None


def set_tariff_settings_path(path) -> None:
    global _tariff_settings_path
    _tariff_settings_path = path


def set_tariff_settings_callback(fn) -> None:
    """fn(settings: dict) — zapisuje ustawienia i przelicza symulację taryf."""
    global _tariff_settings_callback
    _tariff_settings_callback = fn


_tariff_periods_path = None
_tariff_periods_callback = None
_tariff_override = ''


def set_tariff_periods_path(path) -> None:
    global _tariff_periods_path
    _tariff_periods_path = path


def set_tariff_override(value) -> None:
    """Ręczny override bieżącej taryfy (opcja add-onu), tylko do odczytu w GET /api/tariff_periods."""
    global _tariff_override
    _tariff_override = value or ''


def set_tariff_periods_callback(fn) -> None:
    """fn(periods: list) — zapisuje historię taryf i przelicza symulację."""
    global _tariff_periods_callback
    _tariff_periods_callback = fn


def _tariff_module():
    """Moduł taryf złożony z plików add-onu (historia, korekty ręczne, ustawienia)."""
    from . import tariff_module as _tm
    with _lock:
        invoice_ok = set((_state.get('tariff_sim') or {}).get('invoice_confirmed_periods', []))
    return _tm.build(_tariff_periods_path, _tariff_override, _tariff_overrides_path,
                     _tariff_settings_path, invoice_ok=invoice_ok)


def _base_module(module):
    """Ten sam moduł bez ręcznych korekt (stawki samego katalogu)."""
    from .tariff_module import TariffModule
    return TariffModule(module.catalog, module.periods, [], module.default_tariff, module.settings,
                        invoice_ok=module.invoice_ok)


def _single_override_module(module, ov: dict):
    from .tariff_module import TariffModule
    return TariffModule(module.catalog, module.periods, [ov], module.default_tariff, module.settings,
                        invoice_ok=module.invoice_ok)


def _active_override(module, today):
    """Najnowsza (po `from`) ręczna korekta obowiązująca w dniu `today`; None gdy brak."""
    iso = today.isoformat()
    active = [o for o in module.overrides
              if o['from'] <= iso and (o.get('to') is None or iso <= o['to'])]
    return max(active, key=lambda o: o['from']) if active else None


def _three_zone_tariff(module, today):
    """Taryfa dnia, gdy trójstrefowa (G13/G13s); inaczej None. Błąd katalogu → ostrzeżenie, nie cisza."""
    try:
        tariff = module.tariff_on(today)
    except (LookupError, ValueError) as exc:
        log.warning('Moduł taryf: brak taryfy na %s (%s) — strefy G13 pominięte', today, exc)
        return None
    return tariff if tariff in THREE_ZONE_TARIFFS else None


def _g13_catalog_rates(module, today) -> dict:
    """Stawki brutto stref G13 z katalogu (`zone_rates`, ta sama ścieżka co `price_at`);
    {} gdy taryfa dnia nie jest trójstrefowa."""
    tariff = _three_zone_tariff(module, today)
    if tariff is None:
        return {}
    try:
        rates = module.zone_rates(today, tariff)
    except (LookupError, ValueError, KeyError) as exc:
        log.warning('Moduł taryf: brak stawek stref na %s (%s)', today, exc)
        return {}
    return {f'{z}_gross': rates[cz] for z, cz in G13_ZONES.items() if cz in rates}


def _catalog_layer_rates(module, today) -> dict:
    """Warstwa 1: stawki modułu (katalog + korekty) w dniu `today`; {} gdy dzień poza katalogiem.
    Dla taryf trójstrefowych dokłada `{morning,evening,other}_gross`."""
    try:
        rates = dict(module.legacy_rates(today))
    except (LookupError, ValueError) as exc:
        log.warning('Moduł taryf: brak stawek na %s (%s) — warstwa katalogu pusta', today, exc)
        rates = {}
    rates.update(_g13_catalog_rates(module, today))
    return rates


def _override_layer_rates(module, real: dict, today) -> dict:
    """Warstwa 3: pola aktywnej korekty ręcznej, GDY jej miesiąc `from` jest NOWSZY niż najnowsza
    faktura (ogłoszona taryfa wypełnia lukę, zanim faktura nadejdzie). {} gdy faktura nadgoniła."""
    from . import tariff_overrides as _to
    ov = _active_override(module, today)
    if ov is None:
        return {}
    if real and ov['from'][:7] <= max(real):
        return {}
    try:
        return _to.patch_to_rates(_single_override_module(module, ov), _base_module(module), today)
    except (LookupError, ValueError):
        return {}


def _load_real_billing() -> dict:
    if _invoice_path is None:
        return {}
    try:
        from . import invoice_store as _is
        return _is.filter_billing(_is.load_real(_invoice_path))
    except Exception:
        return {}


_state: dict = {
    'result': None,
    'records': [],
    'rcem_price': None,
    'month_closed': False,
    'rcem_scrape_status': None,
    'updated_at': None,
    'rce_comparison': None,
    'deposit': None,
    'battery_sim': None,
    'tariff_sim': None,
    'lifetime_forecast': None,
    'yoy': None,
    'heatpump': None,
}

def update_state(result: RoiResult, records: list[MonthlyRecord],
                 rcem_price: Optional[float], month_closed: bool = False,
                 rcem_scrape_status: Optional[str] = None) -> None:
    with _lock:
        _state['result'] = result
        _state['records'] = list(records)
        _state['rcem_price'] = rcem_price
        _state['month_closed'] = month_closed
        _state['rcem_scrape_status'] = rcem_scrape_status
        _state['updated_at'] = datetime.now().isoformat(timespec='seconds')


def update_rce_comparison(rce_data: dict) -> None:
    """Store the RCEm-vs-hourly-RCE payload (called from main.py poll loop)."""
    with _lock:
        _state['rce_comparison'] = rce_data


def update_deposit(deposit_result) -> None:
    """Store the DepositResult (called from main.py poll loop); None clears it."""
    from dataclasses import asdict
    with _lock:
        _state['deposit'] = asdict(deposit_result) if deposit_result is not None else None


def update_battery_sim(payload: Optional[dict]) -> None:
    """Store the battery expansion simulation payload (called from main.py)."""
    with _lock:
        _state['battery_sim'] = payload


def update_tariff_sim(payload: Optional[dict]) -> None:
    """Store the tariff simulation payload (called from main.py tariff_sim_job)."""
    with _lock:
        _state['tariff_sim'] = payload


def update_lifetime_forecast(payload: Optional[dict]) -> None:
    """Store the forecast_lifetime() payload (called from main.py poll loop)."""
    with _lock:
        _state['lifetime_forecast'] = payload


def update_heatpump(payload: Optional[dict]) -> None:
    """Store the heatpump.compute() payload (called from main.py's heatpump_job)."""
    with _lock:
        _state['heatpump'] = payload


def update_yoy(payload: Optional[dict]) -> None:
    """Store the yoy.build_yoy_payload() result (called from main.py poll loop);
    None on the 1st of the month, when the MTD window is empty."""
    with _lock:
        _state['yoy'] = payload


def _build_predictions(result: RoiResult) -> list[dict]:
    avg = result.monthly_avg_savings
    if not avg or avg <= 0:
        return []
    today = date.today()
    cursor = today.replace(day=1) + relativedelta(months=1)
    rows: list[dict] = []

    if result.remaining_to_recover <= 0:
        cumulative_profit = result.net_profit
        total_return = result.total_return
        for _ in range(24):
            cumulative_profit += avg
            total_return += avg
            rows.append({
                'month_label': _month_label(cursor.year, cursor.month),
                'projected_savings': round(avg, 2),
                'net_profit': round(cumulative_profit, 2),
                'roi_pct': round(total_return / result.gross_investment * 100, 2),
                'post_payback': True,
            })
            cursor += relativedelta(months=1)
        return rows

    # Ścieżka sezonowa (P50) + wachlarz P10/P90 z residual_cv (jak w roi._walk_payback)
    factors = result.seasonal_factors or {}
    cv = result.residual_cv or 0.0
    remaining = result.remaining_to_recover
    cumulative = result.total_return
    cum_fast = cum_slow = result.total_return
    while remaining > 0 and len(rows) < 120:
        f = factors.get(cursor.month, 1.0)
        m_sav = avg * f
        cumulative += m_sav
        remaining -= m_sav
        cum_fast += max(avg * f * (1.0 + 1.28 * cv), 0.01)  # górna krawędź wachlarza
        cum_slow += max(avg * f * (1.0 - 1.28 * cv), 0.01)  # dolna krawędź
        rows.append({
            'month_label': _month_label(cursor.year, cursor.month),
            'projected_savings': round(m_sav, 2),
            'cumulative_return': round(cumulative, 2),
            'cumulative_fast': round(cum_fast, 2),
            'cumulative_slow': round(cum_slow, 2),
            'remaining': round(max(0.0, remaining), 2),
            'roi_pct': round(cumulative / result.gross_investment * 100, 2),
        })
        cursor += relativedelta(months=1)
    return rows



@app.route('/api/data')
def api_data():
    with _lock:
        result = _state['result']
        records = list(_state['records'])
        rcem_price = _state['rcem_price']
        month_closed = _state['month_closed']
        rcem_scrape_status = _state['rcem_scrape_status']
        updated_at = _state['updated_at']
        deposit_payload = _state['deposit']

    if result is None:
        return jsonify({'status': 'loading'}), 202

    today = date.today()
    current_ym = (today.year, today.month)

    complete = [
        r for r in records
        if (r.year, r.month) != current_ym
        and ((r.self_consumed_savings_pln or 0) + (r.feedin_revenue_pln or 0)) > 0
    ]

    best_month = worst_month = None
    if complete:
        best = max(complete, key=_msav)
        worst = min(complete, key=_msav)
        best_month = {'label': _month_label(best.year, best.month), 'savings': round(_msav(best), 2)}
        worst_month = {'label': _month_label(worst.year, worst.month), 'savings': round(_msav(worst), 2)}

    # Lifetime self-sufficiency (autarkia)
    sc_total = sum(r.self_consumed_kwh or 0 for r in records if (r.year, r.month) <= current_ym)
    consumed_total = sum(r.consumed_kwh or 0 for r in records if (r.year, r.month) <= current_ym)
    self_sufficiency_avg = round(sc_total / consumed_total * 100, 1) if consumed_total > 0 else None

    # Net grid cost total: what was paid to the grid after netting feed-in revenue
    net_grid_cost_total = round(sum(
        (r.purchased_kwh or 0) * (r.buy_price_pln_kwh or 0) - (r.feedin_revenue_pln or 0)
        for r in records if (r.year, r.month) <= current_ym
    ), 2)

    from . import rcem_scraper as _rs
    corrections = _rs._load_corrections()

    # Deflatory CPI do wykresu oszczędności realnych (zł z miesiąca uruchomienia)
    import os as _os
    from . import cpi_fetcher as _cpi
    _infl = float(_os.environ.get('INFLATION_RATE', '0.05'))
    comm = result.commissioning_date

    # Rozjazd rodzin produkcji (balance.py) — tylko do wyświetlenia w
    # diagnostyce zakładki Historia, patrz docs/BLUEPRINT.md 0.35.3. Zbiór
    # rozliczonych miesięcy liczony tak samo jak main.py's _reconciled_months(),
    # żeby oznaczyć w UI, dla których miesięcy rozjazd jest wyłącznie
    # diagnostyką (faktura ostateczna, nigdy nienaprawiane).
    _reconciled_ym: set = set()
    if _invoice_path is not None:
        try:
            from . import invoice_store as _istore_reconciled
            for _inv in _istore_reconciled.load(_invoice_path).values():
                if _inv.get('reconciled', False) and _inv.get('doc_type', 'rozliczeniowa') == 'rozliczeniowa':
                    _y, _m = _inv.get('year'), _inv.get('month')
                    if _y is not None and _m is not None:
                        _reconciled_ym.add((_y, _m))
        except Exception:
            pass

    cumulative = result.subsidy
    records_out = []
    for r in sorted(records, key=lambda x: (x.year, x.month)):
        if (r.year, r.month) > current_ym:
            continue
        month_savings = (r.self_consumed_savings_pln or 0.0) + (r.feedin_revenue_pln or 0.0) + (r.battery_arbitrage_savings_pln or 0.0)
        cumulative += month_savings
        month_key = f'{r.year}-{r.month:02d}'
        rcem_status = r.rcem_status
        if rcem_status == 'confirmed' and r.feedin_price_pln_kwh is None:
            rcem_status = 'pending'
        elif rcem_status == 'confirmed' and len(corrections.get(month_key) or []) >= 2:
            rcem_status = 'updated'
        purchased = r.purchased_kwh or 0.0
        buy_px = r.buy_price_pln_kwh or 0.0
        feedin_rev = r.feedin_revenue_pln or 0.0
        purchase_cost = round(purchased * buy_px, 2)
        net_grid = round(purchase_cost - feedin_rev, 2)
        consumed = r.consumed_kwh or 0.0
        sc_kwh = r.self_consumed_kwh or 0.0
        self_suff = round(sc_kwh / consumed * 100, 1) if consumed > 0 else None
        bills = _month_bills(r)
        records_out.append({
            'month_label': _month_label(r.year, r.month),
            'month_key': month_key,
            'is_current': (r.year, r.month) == current_ym,
            'produced_kwh': r.produced_kwh,
            'exported_kwh': r.exported_kwh,
            'self_consumed_kwh': r.self_consumed_kwh,
            'consumed_kwh': r.consumed_kwh,
            'purchased_kwh': r.purchased_kwh,
            'buy_price': r.buy_price_pln_kwh,
            'feedin_price': r.feedin_price_pln_kwh,
            'self_savings': r.self_consumed_savings_pln,
            'feedin_revenue': r.feedin_revenue_pln,
            'battery_arbitrage_savings': r.battery_arbitrage_savings_pln,
            'battery_benefit': battery_benefit(r),
            'month_savings': round(month_savings, 2),
            'cumulative_return': round(cumulative, 2),
            'roi_pct': round(cumulative / result.gross_investment * 100, 2),
            'rcem_status': rcem_status,
            'projected_month_kwh': r.projected_month_kwh if (r.year, r.month) == current_ym else None,
            'purchase_cost_pln': purchase_cost,
            'net_grid_cost': net_grid,
            'self_sufficiency_pct': self_suff,
            'purchased_kwh_peak': r.purchased_kwh_peak,
            'purchased_kwh_offpeak': r.purchased_kwh_offpeak,
            'purchased_kwh_zones': r.purchased_kwh_zones,
            'tariff': r.tariff,
            'feedin_corrections': corrections.get(month_key) or None,
            'cpi_deflator': round(_cpi.get_deflator((comm.year, comm.month), (r.year, r.month), _infl), 4) if comm else 1.0,
            # v0.27.0: rachunek „bez PV vs z PV"
            'bill_without_pv': round(bills[0], 2) if bills else None,
            'bill_with_pv': round(bills[1], 2) if bills else None,
            # 0.35.3: diagnostyka rozjazdu rodzin produkcji — patrz balance.py.
            # Informacyjne, nie wpływa na health/roi; None jeśli LTS-fetch
            # dla tego miesiąca nie zebrał drugiej rodziny.
            'cross_family_produced_kwh': r.cross_family_produced_kwh,
            'balance_residual_kwh': r.balance_residual_kwh,
            'balance_reconciled': (r.year, r.month) in _reconciled_ym,
        })

    current_rec = next((r for r in records if (r.year, r.month) == current_ym), None)
    solcast_projected_kwh = current_rec.projected_month_kwh if current_rec else None
    projected_month_savings_pln = current_rec.projected_month_savings_pln if current_rec else None

    # Month progress
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    days_elapsed  = today.day
    curr_sav = 0.0
    if current_rec:
        curr_sav = (current_rec.self_consumed_savings_pln or 0.0) + (current_rec.feedin_revenue_pln or 0.0)
    _avg = result.monthly_avg_savings
    pace_proj     = round(curr_sav / days_elapsed * days_in_month, 2) if days_elapsed > 0 and curr_sav > 0 else None
    vs_avg_pct    = round(curr_sav / _avg * 100, 1)    if _avg and _avg > 0 else None
    pace_vs_avg   = round(pace_proj / _avg * 100, 1)   if pace_proj and _avg and _avg > 0 else None
    month_progress = {
        'days_elapsed': days_elapsed,
        'days_in_month': days_in_month,
        'savings_so_far': round(curr_sav, 2),
        'pace_projected': pace_proj,
        'vs_avg_pct': vs_avg_pct,
        'pace_vs_avg_pct': pace_vs_avg,
    }

    # Loaded once and shared by _build_invoices_data / _build_tariff_drift /
    # _build_cost_breakdown below — each previously re-read invoices.json
    # independently within this same request.
    _stored_invoices: dict = {}
    _real_invoices: dict = {}
    if _invoice_path is not None:
        try:
            from . import invoice_store as _istore
            _stored_invoices = _istore.load(_invoice_path)
            # filter_billing (after filter_real) gives only rozliczeniowa records —
            # korekty/noty share the same rates/kWh so they must not pollute
            # tariff-drift, cost-breakdown, or the max()-based latest-invoice logic.
            _real_invoices = _istore.filter_billing(_istore.filter_real(_stored_invoices))
        except Exception:
            pass

    benefits = [x['battery_benefit'] for x in records_out if x['battery_benefit'] is not None]
    benefits_12m = [x['battery_benefit'] for x in records_out[-12:] if x['battery_benefit'] is not None]

    return jsonify({
        'status': 'ok',
        'updated_at': updated_at,
        'summary': {
            'battery_benefit': round(sum(benefits), 2) if benefits else None,
            'battery_benefit_months': len(benefits),
            'battery_benefit_12m': round(sum(benefits_12m), 2) if benefits_12m else None,
            'roi_pct': result.roi_pct,
            'total_savings': result.total_savings,
            'total_return': result.total_return,
            'self_consumption_savings': result.self_consumption_savings,
            'feedin_revenue': result.feedin_revenue,
            'battery_arbitrage_savings': result.battery_arbitrage_savings,
            'gross_investment': result.gross_investment,
            'subsidy': result.subsidy,
            'net_investment': round(result.gross_investment - result.subsidy, 2),
            'remaining_to_recover': result.remaining_to_recover,
            'monthly_avg_savings': result.monthly_avg_savings,
            'avg_window': result.monthly_avg_window,
            'months_to_payback': result.months_to_payback,
            'years_to_payback': result.years_to_payback,
            'payback_date': result.payback_date.isoformat() if result.payback_date else None,
            'total_produced_kwh': result.total_produced_kwh,
            'total_exported_kwh': result.total_exported_kwh,
            'specific_yield': result.specific_yield_lifetime,
            'rcem_price': rcem_price,
            'rcem_scrape_status': rcem_scrape_status,
            'best_month': best_month,
            'worst_month': worst_month,
            'month_closed': month_closed,
            'solcast_projected_kwh': solcast_projected_kwh,
            'net_profit': result.net_profit,
            'self_sufficiency_avg': self_sufficiency_avg,
            'net_grid_cost_total': net_grid_cost_total,
            'month_progress': month_progress,
            # Seasonal forecast
            'payback_date_seasonal': result.payback_date_seasonal.isoformat() if result.payback_date_seasonal else None,
            'payback_date_p10': result.payback_date_p10.isoformat() if result.payback_date_p10 else None,
            'payback_date_p90': result.payback_date_p90.isoformat() if result.payback_date_p90 else None,
            # Solcast savings projection
            'projected_month_savings_pln': projected_month_savings_pln,
            # Financial analysis
            'real_total_savings': result.real_total_savings,
            'real_total_return': result.real_total_return,
            'real_roi_pct': result.real_roi_pct,
            'npv': result.npv,
            'irr_pct': result.irr_pct,
            'replacements_applied': result.replacements_applied,
            'replacements_ignored': result.replacements_ignored,
            'counterfactual_bond_value': result.counterfactual_bond_value,
            'counterfactual_delta': result.counterfactual_delta,
            'inflation_source': result.inflation_source,
            'cumulative_inflation_pct': result.cumulative_inflation_pct,
            # v0.17.0: wskaźniki energetyczne
            'self_consumption_rate_pct': result.self_consumption_rate_pct,
            'autarky_pct': result.autarky_pct,
            'co2_avoided_kg': result.co2_avoided_kg,
            'yoy_yield_delta_pct': result.yoy_yield_delta_pct,
            # v0.27.0: alert „poniżej oczekiwań"
            'underperformance_pct': result.underperformance_pct,
            'underperformance_flag': result.underperformance_flag,
            'underperformance_last_closed_ym': _underperformance_analysis(records, today).get('last_closed_ym'),
            # v0.27.0: współczynnik CO₂ (dla wykresu skumulowanego po stronie frontu)
            'co2_factor_kg_kwh': float(__import__('os').environ.get('CO2_FACTOR_KG_KWH', '0.597')),
            # v0.27.0: rachunek bez PV vs z PV (sumy + avg%)
            'bill_comparison': _bill_comparison(records),
        },
        'records': records_out,
        'predictions': _build_predictions(result),
        'invoices': _build_invoices_data(records, _stored_invoices),
        'tariff_drift': _build_tariff_drift(_real_invoices),
        'cost_breakdown': _build_cost_breakdown(_real_invoices),
        'rate_trend': _build_rate_trend(_real_invoices),
        'layouts_summary': _build_layouts_summary(),
        'rce_comparison': _state.get('rce_comparison'),
        'deposit': deposit_payload,
        'battery_sim': _state.get('battery_sim'),
        'lifetime_forecast': _state.get('lifetime_forecast'),
        'degradation': _build_degradation(records, today),
        'yoy': _state.get('yoy'),
        'heatpump': _state.get('heatpump'),
        # Odróżnia "funkcja wyłączona" (brak encji w opcjach) od "jeszcze
        # trwa pierwszy przebieg" — oba dają heatpump=None w payloadzie.
        'heatpump_enabled': bool(__import__('os').environ.get('HEATPUMP_ENERGY_ENTITY')),
        'version': __version__,
    })


def _build_degradation(records, today):
    import os as _os
    from .roi import degradation_analysis
    try:
        kwp = float(_os.environ.get('SYSTEM_KWP', '6.72'))
        degradation_pct_year = float(_os.environ.get('PANEL_DEGRADATION_PCT_YEAR', '0.5'))
        return degradation_analysis(records, system_kwp=kwp, today=today,
                                     panel_degradation_pct_year=degradation_pct_year)
    except Exception:
        log.exception('degradation analysis failed')
        return None


# Taryfa G13 (trzy strefy): pola stref przekazywane do UI (stawki brutto → kolumna tabeli faktur).
_G13_RATE_FIELDS = tuple(f for f in _G13_ZONE_FIELDS if f.endswith('_gross'))

# Pola panelu szczegółów faktury (wspólne dla faktury głównej i jej części)
_INVOICE_DETAIL_FIELDS = (
    'energy_peak_net', 'energy_offpeak_net', 'dist_var_peak_net', 'dist_var_offpeak_net',
    'dist_jakosciowa_net', 'dist_oze_net', 'dist_kogeneracja_net',
    'fixed_mocowa_net', 'fixed_abonament_net', 'fixed_stalysieciowy_net',
)


def _build_invoices_data(records, stored: dict):
    from . import invoice_store as _istore
    out = []
    # Only iterate billing records and stubs — corrections/notas are attached
    # as nested sub-rows via the 'corrections' list on each billing row.
    billing_and_stubs = {k: v for k, v in stored.items() if not _istore.is_extra_key(k)}
    for key, inv in sorted(billing_and_stubs.items(), key=lambda kv: kv[0]):
        try:
            # Synthetic keys like "unparsed-<ts>-<name>" — month unknown yet
            is_stub = key.startswith('unparsed-')
            diff_imp = diff_exp = None
            if not is_stub:
                try:
                    iy, im = int(key[:4]), int(key[5:7])
                    hist_rec = next((r for r in records if r.year == iy and r.month == im), None)
                    if hist_rec:
                        # Miesiąc rozliczony dwiema fakturami: porównujemy sumę kWh części
                        total = _istore.combined_kwh(stored, key)
                        if hist_rec.purchased_kwh is not None and total['imported_kwh'] is not None:
                            diff_imp = round(total['imported_kwh'] - hist_rec.purchased_kwh, 2)
                        if hist_rec.exported_kwh is not None and total['exported_kwh'] is not None:
                            diff_exp = round(total['exported_kwh'] - hist_rec.exported_kwh, 2)
                except (ValueError, TypeError):
                    pass

            # Gather corrections/notas nested under this billing month
            corrections = []
            if not is_stub:
                for cor_key in sorted(stored):
                    if not (cor_key.startswith(f'{key}~kor~')
                            or cor_key.startswith(f'{key}~nota~')):
                        continue
                    cor = stored[cor_key]
                    cor_type = 'korekta' if '~kor~' in cor_key else 'nota'
                    corrections.append({
                        'key': cor_key,
                        'doc_type': cor.get('doc_type', cor_type),
                        'invoice_number': cor.get('invoice_number'),
                        'corrects_number': cor.get('corrects_number'),
                        'correction_reason': cor.get('correction_reason'),
                        'correction_delta_pln': cor.get('correction_delta_pln'),
                        'requires_payment': cor.get('requires_payment'),
                        'prev_deposit_previous': cor.get('prev_deposit_previous_pln'),
                        'deposit_previous': cor.get('deposit_previous_pln'),
                        'deposit_used': cor.get('deposit_used_pln'),
                        'amount_due': cor.get('amount_due_pln'),
                        'billing_period_raw': cor.get('billing_period_raw'),
                        'filename': cor.get('filename'),
                        'has_pdf': bool(cor.get('pdf_path')),
                        'warnings': cor.get('warnings', []),
                    })

            # Części miesiąca (druga faktura rozliczeniowa, zmiana taryfy) — jak korekty, pod-wiersze
            parts = []
            if not is_stub:
                for part_key in _istore.part_keys(stored, key):
                    part = stored[part_key]
                    parts.append({
                        'key': part_key,
                        'invoice_number': part.get('invoice_number'),
                        'billing_period_raw': part.get('billing_period_raw'),
                        'tariff': part.get('tariff'),
                        'imported_kwh': part.get('imported_kwh'),
                        'exported_kwh': part.get('exported_kwh'),
                        'amount_due': part.get('amount_due_pln'),
                        'deposit_used': part.get('deposit_used_pln'),
                        'peak_gross': part.get('peak_gross'),
                        'offpeak_gross': part.get('offpeak_gross'),
                        **{f: part.get(f) for f in _G13_RATE_FIELDS},
                        'filename': part.get('filename'),
                        'has_pdf': bool(part.get('pdf_path')),
                        'warnings': part.get('warnings', []),
                        'warnings_count': len(part.get('warnings', [])),
                        'doc_type': part.get('doc_type', 'rozliczeniowa'),
                        'has_raw_text': bool(part.get('raw_text')),
                        'deposit_current': part.get('deposit_current_pln'),
                        'deposit_previous': part.get('deposit_previous_pln'),
                        'imported_kwh_peak': part.get('imported_kwh_peak'),
                        'imported_kwh_offpeak': part.get('imported_kwh_offpeak'),
                        'blended_gross': part.get('blended_gross'),
                        'fixed_total_net': part.get('fixed_total_net'),
                        'avg_price': part.get('avg_price_pln_kwh'),
                        **{f: part.get(f) for f in _INVOICE_DETAIL_FIELDS},
                        **{f: part.get(f) for f in _G13_ZONE_FIELDS},
                    })

            # Miesiąc rozliczony kilkoma fakturami: sumy nagłówka (faktura główna + części)
            month_total = None
            if parts:
                recs = [inv] + [stored[pt['key']] for pt in parts]
                def _sum(field):
                    vals = [r.get(field) for r in recs if r.get(field) is not None]
                    return round(sum(vals), 2) if vals else None
                month_total = {'invoices': len(recs), 'imported_kwh': _sum('imported_kwh'),
                               'exported_kwh': _sum('exported_kwh'), 'amount_due': _sum('amount_due_pln'),
                               'deposit_used': _sum('deposit_used_pln')}

            inv_warnings = inv.get('warnings', [])
            out.append({
                'key': key,
                'month': key if not is_stub else None,
                'is_stub': is_stub,
                'doc_type': inv.get('doc_type', 'rozliczeniowa'),
                'needs_training': inv.get('needs_training', False),
                'parse_error': inv.get('parse_error'),
                'has_raw_text': bool(inv.get('raw_text')),
                'has_pdf': bool(inv.get('pdf_path')),
                'amount_due': inv.get('amount_due_pln'),
                'deposit_current': inv.get('deposit_current_pln'),
                'deposit_previous': inv.get('deposit_previous_pln'),
                'deposit_used': inv.get('deposit_used_pln'),
                'imported_kwh': inv.get('imported_kwh'),
                'exported_kwh': inv.get('exported_kwh'),
                'imported_kwh_peak': inv.get('imported_kwh_peak'),
                'imported_kwh_offpeak': inv.get('imported_kwh_offpeak'),
                'diff_imported_kwh': diff_imp,
                'diff_exported_kwh': diff_exp,
                'peak_gross': inv.get('peak_gross'),
                'offpeak_gross': inv.get('offpeak_gross'),
                'blended_gross': inv.get('blended_gross'),
                'fixed_total_net': inv.get('fixed_total_net'),
                'avg_price': inv.get('avg_price_pln_kwh'),
                'reconciled': inv.get('reconciled', False),
                'invoice_number': inv.get('invoice_number'),
                'filename': inv.get('filename'),
                'billing_period_raw': inv.get('billing_period_raw'),
                'tariff': inv.get('tariff'),
                'month_total': month_total,
                'warnings': inv_warnings,
                'warnings_count': len(inv_warnings),
                # Detail fields for expand panel
                **{f: inv.get(f) for f in _INVOICE_DETAIL_FIELDS},
                **{f: inv.get(f) for f in _G13_ZONE_FIELDS},
                'corrections': corrections,
                'parts': parts,
            })
        except Exception:
            log.exception('Invoice row %s skipped', key)
    return out


def _latest_real_invoice(real: dict) -> Optional[dict]:
    """Return the record for the chronologically latest billing month in an
    already stub-filtered dict (see invoice_store.filter_real/load_real —
    stub keys sort after every real "YYYY-MM" key under plain max(), so
    filtering must happen before this is called, not here)."""
    return real[max(real)] if real else None


# Rate + fixed-charge + computed-gross fields exposed by latest_invoice_rates().
_RATE_FIELDS = [
    'energy_peak_net', 'energy_offpeak_net',
    'dist_var_peak_net', 'dist_var_offpeak_net',
    'dist_jakosciowa_net', 'dist_oze_net', 'dist_kogeneracja_net',
    'fixed_mocowa_net', 'fixed_abonament_net', 'fixed_stalysieciowy_net',
    'peak_gross', 'offpeak_gross', 'fixed_total_net',
    'morning_gross', 'evening_gross', 'other_gross',
]


def _invoice_period_end(key: str, invoice: dict):
    """Ostatni dzień okresu faktury; bez czytelnego okresu — koniec miesiąca z klucza 'YYYY-MM'."""
    from .invoice_store import period_bounds
    return period_bounds(invoice.get('billing_period_raw'), int(key[:4]), int(key[5:7]))[1]


def _catalog_newer_than_invoice(module, today, invoice_end) -> bool:
    """Czy cennik obowiązujący w dniu `today` zaczął się po okresie faktury. Dzień poza katalogiem → False."""
    try:
        return module.period_start_on(today) > invoice_end
    except LookupError:
        return False


def _with_month_fixed(key: str, invoice: dict) -> dict:
    """Kopia rekordu miesiąca z opłatami stałymi zsumowanymi z częściami ('YYYY-MM~cz~…').
    Pole, którego nie podaje żaden rekord, zostaje None; bez części rekord bez zmian."""
    if _invoice_path is None:
        return invoice
    try:
        from . import invoice_store as _is
        stored = _is.load_real(_invoice_path)
        parts = [stored[k] for k in _is.part_keys(stored, key)]
    except Exception:
        log.warning('Nie można odczytać części faktury %s — opłaty stałe z rekordu głównego',
                    key, exc_info=True)
        return invoice
    if not parts:
        return invoice
    return {**invoice, **_is.sum_parts([invoice, *parts], _FIXED_RATE_FIELDS, 2)}


def latest_invoice_rates(real: Optional[dict] = None, _today=None) -> dict:
    """Canonical rate provider — jedno źródło prawdy dla stawek taryfy.

    Priorytet (rosnący, każdy poziom nadpisuje poprzedni):
      1. Stawki modułu taryf (katalog + ręczne korekty, `legacy_rates`)
      2. Najnowsza faktura rozliczeniowa — nadpisuje warstwę 1, chyba że cennik obowiązujący dziś
         zaczął się po końcu okresu faktury (wtedy wygrywa nowszy cennik)
      3. Pola ręcznej korekty z `tariff_overrides.json` — gdy jej miesiąc `from` jest nowszy
         niż faktura (wypełnia lukę styczeń→luty przy zmianie roku taryfowego); wygasa, gdy
         faktura za dany okres dotrze.

    `real` może być przekazane z zewnątrz (załadowane raz w tym samym cyklu) —
    pomija wtedy zbędny odczyt dysku. Gdy None, ładuje samodzielnie.
    `_today` jest wyłącznie dla testów; normalnie None → date.today().
    Zwraca {} tylko gdy dzień jest poza katalogiem i brak faktur.
    """
    from datetime import date as _date
    today = _today or _date.today()

    module = _tariff_module()

    if real is None:
        real = _load_real_billing()

    # 1. Moduł taryf
    rates: dict = _catalog_layer_rates(module, today)

    # 2. Faktura nadpisuje warstwę 1 (dla pól, które faktycznie sparsowała)
    latest = _latest_real_invoice(real)
    # pusta warstwa katalogu (G13s nie ma widoku stawek) → faktura zostaje jedynym źródłem
    if latest is not None and not (rates and _catalog_newer_than_invoice(
            module, today, _invoice_period_end(max(real), latest))):
        three_zone = _three_zone_tariff(module, today) is not None
        latest = _with_month_fixed(max(real), latest)
        rates.update({k: latest[k] for k in _RATE_FIELDS
                      if latest.get(k) is not None and (three_zone or k not in _G13_RATE_FIELDS)})

    # 3. Korekta ręczna wygrywa w oknie luki (ogłoszona taryfa nowsza niż faktura)
    ov = _override_layer_rates(module, real, today)
    if ov:
        rates.update(ov)

    return rates


def _build_tariff_drift(real: dict):
    """`real` is an already stub-filtered billing invoices dict.
    Porównuje najnowszą fakturę do stawek modułu taryf z ostatniego dnia jej okresu.
    Zwraca None gdy brak dryftu lub brak faktury."""
    try:
        latest = _latest_real_invoice(real)
        if latest is None:
            return None
        day = _invoice_period_end(max(real), latest)
        latest = _with_month_fixed(max(real), latest)
        module = _tariff_module()
        try:
            baseline_rates = module.legacy_rates(day)
        except (LookupError, ValueError):
            baseline_rates = {}
        baseline_peak = baseline_rates.get('peak_gross', 1.23)
        baseline_offpeak = baseline_rates.get('offpeak_gross', 0.63)
        baseline_fixed = baseline_rates.get('fixed_total_net', 39.47)
        drift = {}
        zone_baseline = _g13_catalog_rates(module, day)
        for z in G13_ZONES:
            zv = latest.get(f'{z}_gross')
            zb = zone_baseline.get(f'{z}_gross')
            if zv is not None and zb is not None and abs(zv - zb) > 0.02:
                drift[z] = {'configured': round(zb, 4), 'invoice': round(zv, 4)}
        pk = latest.get('peak_gross')
        op = latest.get('offpeak_gross')
        if pk is not None and abs(pk - baseline_peak) > 0.02:
            drift['peak'] = {'configured': round(baseline_peak, 4), 'invoice': round(pk, 4)}
        if op is not None and abs(op - baseline_offpeak) > 0.02:
            drift['offpeak'] = {'configured': round(baseline_offpeak, 4), 'invoice': round(op, 4)}
        ft = latest.get('fixed_total_net')
        if ft is not None and abs(ft - baseline_fixed) > 0.50:
            drift['fixed_net'] = {'expected': round(baseline_fixed, 2), 'invoice': round(ft, 2)}
        return drift or None
    except Exception:
        return None


_FIXED_RATE_FIELDS = {'fixed_mocowa_net', 'fixed_abonament_net', 'fixed_stalysieciowy_net', 'fixed_total_net'}


def _derive_tariff_changes(real: dict) -> list:
    """Odtwórz oś zmian stawek taryfy na podstawie historii faktur billing.

    Iteruje faktury YYYY-MM rosnąco; emituje wiersz gdy którekolwiek pole z
    _RATE_FIELDS zmienia się vs poprzednia faktura (lub jako wiersz bazowy dla
    pierwszej faktury).  Epsilon: 1e-4 dla stawek PLN/kWh, 0.01 dla fixed PLN/mc.

    Zwraca listę dicts (najstarszy → najnowszy):
      { effective_from, changed: [{field, from, to}], rates, source_invoice }
    """
    if not real:
        return []
    prev: dict = {}
    changes = []
    for key in sorted(real):
        inv = real[key]
        snapshot = {k: inv.get(k) for k in _RATE_FIELDS if inv.get(k) is not None}
        if not snapshot:
            continue
        if not prev:
            # Punkt bazowy — pierwsza faktura z danymi
            changes.append({
                'effective_from': key,
                'changed': [],  # brak poprzedniego = punkt startowy, nie "zmiana"
                'rates': snapshot,
                'source_invoice': key,
            })
        else:
            delta = []
            for field, val in snapshot.items():
                old = prev.get(field)
                if old is None:
                    continue
                eps = 0.01 if field in _FIXED_RATE_FIELDS else 1e-4
                if abs(val - old) > eps:
                    delta.append({'field': field, 'from': round(old, 5), 'to': round(val, 5)})
            if delta:
                changes.append({
                    'effective_from': key,
                    'changed': delta,
                    'rates': snapshot,
                    'source_invoice': key,
                })
        # Carry forward: update only fields present in this invoice
        prev = {**prev, **snapshot}
    return changes


def _recon_zoned(inv: dict, peak_field: str, offpeak_field: str) -> Optional[float]:
    """Reconstruct a variable component's monthly amount from rate × kWh when
    the parser didn't capture the 'wartość netto' column directly."""
    rp, ro = inv.get(peak_field), inv.get(offpeak_field)
    if rp is None and ro is None:
        return None
    ip = inv.get('imported_kwh_peak') or 0.0
    io = inv.get('imported_kwh_offpeak') or 0.0
    return round((rp or 0.0) * ip + (ro or 0.0) * io, 2)


def _recon_flat(inv: dict, rate_field: str) -> Optional[float]:
    """Reconstruct a component whose rate is identical across zones (OZE,
    jakościowa, kogeneracja) — rate × total imported kWh."""
    rate = inv.get(rate_field)
    kwh = inv.get('imported_kwh')
    if rate is None or kwh is None:
        return None
    return round(rate * kwh, 2)


# A stored 'wartość netto' amount is treated as unusable — not just missing —
# when a rate×kWh reconstruction is available and the stored figure is far
# below what the rate implies. Confirmed real case (docs/AUDIT_2026_08_10.md,
# caught during 0.35.4's own post-release verification): 2023-12's
# energy_amount_net parsed to ~1.0 PLN net on a 1703 kWh month whose own
# energy_peak_net rate (0.698 PLN/kWh) implies ~1189 PLN — a parser artifact
# for that specific old-format invoice, not a genuine near-zero energy
# charge (energy is never a rounding error on a bill this size). 0.2 leaves
# ample room for legitimately small amounts in low-import months, which
# _build_rate_trend separately flags via _LOW_VOLUME_KWH rather than
# excluding here.
_IMPLAUSIBLE_STORED_RATIO = 0.2


def _pick_amount(inv: dict, amount_field: str, fallback) -> tuple[Optional[float], bool]:
    """Pick the best-known monthly amount for a cost component.

    Returns (amount, reconstructed). Prefers the stored amount field unless a
    rate×kWh reconstruction is available AND the stored figure is below
    _IMPLAUSIBLE_STORED_RATIO of it — see the constant's docstring above.
    fallback=None (fixed fees, which ARE the amount — there's no per-kWh rate
    to reconstruct from) always returns the stored value as-is.
    """
    stored = inv.get(amount_field)
    if fallback is None:
        return stored, False
    recon = fallback(inv)
    if stored is None:
        return recon, recon is not None
    if recon is not None and recon > 0 and stored < _IMPLAUSIBLE_STORED_RATIO * recon:
        return recon, True
    return stored, False


# Below this many imported kWh in a billing month, fixed fees (~15-30 PLN
# historically) dominate effective_gross_per_kwh — e.g. 9 kWh in 2024-06
# produced 5.26 PLN/kWh. Mathematically correct, but not a usable "current
# rate" for the headline sensor or a r/r comparison — see _build_rate_trend.
_LOW_VOLUME_KWH = 30.0


# Ordered energia → dystrybucja zmienna → opłaty stałe → opłaty dodatkowe, so the
# breakdown table/chart reads as a natural cost narrative top-to-bottom.
# (key, polish label, amount field on the stored invoice record, fallback fn or None)
_COST_COMPONENTS = [
    ('energia', 'Energia', 'energy_amount_net',
     lambda inv: _recon_zoned(inv, 'energy_peak_net', 'energy_offpeak_net')),
    ('dist_var', 'Składnik zmienny sieciowy', 'dist_var_amount_net',
     lambda inv: _recon_zoned(inv, 'dist_var_peak_net', 'dist_var_offpeak_net')),
    ('jakosciowa', 'Stawka jakościowa', 'dist_jakosciowa_amount_net',
     lambda inv: _recon_flat(inv, 'dist_jakosciowa_net')),
    ('oze', 'Opłata OZE', 'dist_oze_amount_net',
     lambda inv: _recon_flat(inv, 'dist_oze_net')),
    ('kogeneracja', 'Opłata kogeneracyjna', 'dist_kogeneracja_amount_net',
     lambda inv: _recon_flat(inv, 'dist_kogeneracja_net')),
    ('mocowa', 'Opłata mocowa', 'fixed_mocowa_net', None),
    ('abonament', 'Abonament', 'fixed_abonament_net', None),
    ('staly_sieciowy', 'Składnik stały sieciowy', 'fixed_stalysieciowy_net', None),
    ('przejsciowa', 'Opłata przejściowa', 'oplata_przejsciowa_net', None),
    ('handlowa', 'Opłata handlowa', 'oplata_handlowa_net', None),
    ('akcyza', 'Akcyza', 'akcyza_net', None),
]


def _build_cost_breakdown(real: dict) -> Optional[dict]:
    """Aggregate per-component grid-purchase costs across all parsed invoices,
    for the Faktury tab's "gdzie idą pieniądze" table + stacked chart.
    Falls back to rate × kWh reconstruction for invoices parsed before the
    monetary-amount fields existed (or where the value column wasn't found).

    `real` is an already stub-filtered invoices dict (see
    invoice_store.filter_real/load_real)."""
    months = real
    if not months:
        return None

    labels = sorted(months.keys())
    series: dict = {key: [] for key, *_rest in _COST_COMPONENTS}
    totals: dict = {key: 0.0 for key, *_rest in _COST_COMPONENTS}
    ever_observed: dict = {key: False for key, *_rest in _COST_COMPONENTS}
    any_reconstructed = False

    for month_key in labels:
        inv = months[month_key]
        for key, _label, amount_field, fallback in _COST_COMPONENTS:
            val, was_reconstructed = _pick_amount(inv, amount_field, fallback)
            if was_reconstructed:
                any_reconstructed = True
            series[key].append(val)
            if val is not None:
                totals[key] += val
                ever_observed[key] = True

    grand_total = round(sum(totals.values()), 2)
    components = []
    for key, label, *_rest in _COST_COMPONENTS:
        if not ever_observed[key]:
            continue  # never observed on any invoice (e.g. an absent optional fee)
        total = round(totals[key], 2)
        components.append({
            'key': key,
            'label': label,
            'total_net': total,
            'share_pct': round(total / grand_total * 100, 1) if grand_total > 0 else 0.0,
        })
    components.sort(key=lambda c: c['total_net'], reverse=True)

    return {
        'components': components,
        'per_month': {'labels': labels, 'series': series},
        'grand_total_net': grand_total,
        'any_reconstructed': any_reconstructed,
    }


def _build_rate_trend(real: dict) -> Optional[dict]:
    """Buduje serię stawek jednostkowych per faktura rozliczeniowa.

    Zwraca:
      labels:               lista 'YYYY-MM' (chronologicznie)
      rates_per_month:      [{ym, energy_peak_net, energy_offpeak_net,
                               dist_var_peak_net, dist_var_offpeak_net,
                               jakosciowa_net, oze_net, kogeneracja_net,
                               effective_gross_per_kwh, low_volume}]
      latest_effective_gross_per_kwh: stawka z ostatniej faktury o miarodajnym
                                       wolumenie (lub None)
      yoy_effective_gross_pct:        r/r efektywnej ceny all-in, tylko wśród
                                       miesięcy o miarodajnym wolumenie (lub None)

    effective_gross_per_kwh = (wszystkie składniki netto, zmienne + stałe) ×
    1.23 / imported_kwh — czyli PEŁNY koszt miesiąca na kWh, nie sama stawka
    zmienna. Poniżej _LOW_VOLUME_KWH ta miara jest matematycznie poprawna,
    ale zdominowana przez opłaty stałe rozłożone na garstkę kWh (np. 9 kWh w
    2024-06 → 5.26 PLN/kWh) i nie nadaje się do porównań r/r ani jako
    nagłówkowa "aktualna stawka" — stąd low_volume flaguje, nie usuwa, te
    miesiące (patrz docs/AUDIT_2026_08_10.md, punkt C).

    Składniki zmienne (energia/dist_var/jakościowa/OZE/kogeneracja) są
    rekonstruowane z rate × kWh dokładnie tym samym _pick_amount() co
    _build_cost_breakdown — brakujący LUB niewiarygodnie mały składnik
    (patrz _IMPLAUSIBLE_STORED_RATIO) jest zastępowany rekonstrukcją zamiast
    liczyć się jako 0/wartość-artefakt i zaniżać eff (np. 2023-12: parser
    zapisał energy_amount_net≈1,0 PLN na 1703 kWh importu przy stawce
    energy_peak_net=0,698 implikującej ~1189 PLN — 0,39 PLN/kWh zamiast ~1,25).
    """
    if not real:
        return None

    labels = sorted(k for k in real.keys() if not k.startswith('unparsed-'))
    months_out = []
    for ym in labels:
        inv = real[ym]
        kwh = inv.get('imported_kwh') or 0.0

        eff = None
        if kwh > 0:
            comps_net = [
                _pick_amount(inv, 'energy_amount_net',
                            lambda i: _recon_zoned(i, 'energy_peak_net', 'energy_offpeak_net'))[0],
                _pick_amount(inv, 'dist_var_amount_net',
                            lambda i: _recon_zoned(i, 'dist_var_peak_net', 'dist_var_offpeak_net'))[0],
                _pick_amount(inv, 'dist_jakosciowa_amount_net', lambda i: _recon_flat(i, 'dist_jakosciowa_net'))[0],
                _pick_amount(inv, 'dist_oze_amount_net', lambda i: _recon_flat(i, 'dist_oze_net'))[0],
                _pick_amount(inv, 'dist_kogeneracja_amount_net', lambda i: _recon_flat(i, 'dist_kogeneracja_net'))[0],
                inv.get('fixed_mocowa_net'),
                inv.get('fixed_abonament_net'),
                inv.get('fixed_stalysieciowy_net'),
            ]
            # The energy component dominates the bill — without it, "total
            # netto" is not a usable stand-in for the invoice total, so
            # leave eff as None rather than silently under-reporting it.
            if comps_net[0] is not None:
                total_netto = sum(c for c in comps_net if c is not None)
                eff = round(total_netto * 1.23 / kwh, 4)

        months_out.append({
            'ym':                    ym,
            'energy_peak_net':       inv.get('energy_peak_net'),
            'energy_offpeak_net':    inv.get('energy_offpeak_net'),
            'dist_var_peak_net':     inv.get('dist_var_peak_net'),
            'dist_var_offpeak_net':  inv.get('dist_var_offpeak_net'),
            'jakosciowa_net':        inv.get('dist_jakosciowa_net'),
            'oze_net':               inv.get('dist_oze_net'),
            'kogeneracja_net':       inv.get('dist_kogeneracja_net'),
            'effective_gross_per_kwh': eff,
            'imported_kwh':          kwh if kwh > 0 else None,
            'low_volume':            0 < kwh < _LOW_VOLUME_KWH,
        })

    def _representative(m: dict) -> bool:
        return m['effective_gross_per_kwh'] is not None and not m['low_volume']

    latest_eff = next((m['effective_gross_per_kwh'] for m in reversed(months_out)
                       if _representative(m)), None)
    # r/r efektywnej ceny — porównaj ostatni miarodajny miesiąc z tym samym
    # miesiącem rok wcześniej (też miarodajnym)
    yoy_eff_pct = None
    last_representative = next((m for m in reversed(months_out) if _representative(m)), None)
    if last_representative:
        last_ym = last_representative['ym']
        try:
            ly, lm = int(last_ym[:4]), int(last_ym[5:7])
            prev_ym = f'{ly - 1}-{lm:02d}'
            prev = next((m for m in months_out if m['ym'] == prev_ym), None)
            if prev and _representative(prev) and prev['effective_gross_per_kwh'] > 0:
                yoy_eff_pct = round(
                    (last_representative['effective_gross_per_kwh']
                     / prev['effective_gross_per_kwh'] - 1) * 100, 1
                )
        except (ValueError, TypeError):
            pass

    return {
        'labels':                         labels,
        'rates_per_month':                months_out,
        'latest_effective_gross_per_kwh': latest_eff,
        'yoy_effective_gross_pct':        yoy_eff_pct,
    }


@app.route('/api/tariff_sim')
def api_tariff_sim():
    with _lock:
        payload = _state.get('tariff_sim')
    if payload is None:
        return jsonify({'ok': True, 'data': None})
    from . import tariff_job as _tj, tariff_settings_store as _tss
    settings = _tss.load(_tariff_settings_path) if _tariff_settings_path else dict(_tss.DEFAULTS)
    return jsonify({'ok': True, 'data': payload,
                    'recommendation': _tj.recommend(payload, settings['recommend_threshold_pln']),
                    'settings': settings})


@app.route('/api/tariff_settings')
def api_tariff_settings_get():
    from . import tariff_settings_store as _tss
    if not _tariff_settings_path:
        return jsonify({'ok': False, 'error': 'tariff_settings_path not configured'}), 500
    return jsonify({'ok': True, 'settings': _tss.load(_tariff_settings_path)})


@app.route('/api/tariff_settings', methods=['POST'])
def api_tariff_settings_post():
    """Zapisz ustawienia symulacji taryf i przelicz w tle (callback z main.py)."""
    from . import tariff_settings_store as _tss
    if not _tariff_settings_path or _tariff_settings_callback is None:
        return jsonify({'ok': False, 'error': 'tariff settings not wired'}), 500
    try:
        raw = request.get_json(force=True, silent=True)
        if not isinstance(raw, dict):
            raise ValueError('oczekiwano obiektu JSON z ustawieniami')
        settings = _tss.validate({**_tss.load(_tariff_settings_path), **raw})
        _tariff_settings_callback(settings)
        return jsonify({'ok': True, 'settings': settings, 'recomputing': True})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        log.exception('tariff_settings POST failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/tariff_periods')
def api_tariff_periods_get():
    from . import tariff_history as _th
    if not _tariff_periods_path:
        return jsonify({'ok': False, 'error': 'tariff_periods_path not configured'}), 500
    periods = _th.load(_tariff_periods_path)
    return jsonify({'ok': True, 'periods': periods,
                    'current_tariff': _th.current(periods, _tariff_override),
                    'override': _th.normalize(_tariff_override)})


@app.route('/api/tariff_periods', methods=['PUT'])
def api_tariff_periods_put():
    """Zapisz historię taryf (walidacja) i przelicz symulację w tle (callback z main.py)."""
    from . import tariff_history as _th
    if not _tariff_periods_path or _tariff_periods_callback is None:
        return _tariff_error('tariff periods not wired', 500)
    try:
        raw = request.get_json(force=True, silent=True)
        if not isinstance(raw, dict):
            raise ValueError('oczekiwano obiektu JSON z kluczem periods')
        periods = _th.validate_periods(raw.get('periods'))
        _tariff_periods_callback(periods)
        return jsonify({'ok': True, 'periods': periods})
    except ValueError as exc:
        return _tariff_error(str(exc))
    except Exception as exc:
        log.exception('tariff_periods PUT failed')
        return _tariff_error(str(exc), 500)


_tariff_inputs_callback = None
_tariff_hourly_cache: 'OrderedDict' = OrderedDict()
_TARIFF_HOURLY_CACHE_MAX = 32
_TARIFF_HOURLY_MAX_DAYS = 400
_TARIFF_HOURLY_RAW_MAX_DAYS = 31
_WARSAW = ZoneInfo('Europe/Warsaw')
_TARIFF_AHEAD_DAYS = 2      # ile dni do przodu (od jutra) dociągamy z fetch_ahead


def set_tariff_inputs_callback(fn) -> None:
    """fn() -> dict: import_by_hour, catalog, settings, rdn, kompas, overrides, price_cache (per request)."""
    global _tariff_inputs_callback
    _tariff_inputs_callback = fn


def _today() -> date:
    return date.today()


def _now() -> datetime:
    return datetime.now(_WARSAW).replace(tzinfo=None)


def _tariff_error(msg: str, code: int = 400):
    return jsonify({'ok': False, 'error': msg}), code


def _parse_tariff_range():
    """(from, to, tariffs) z query string; ValueError (po polsku) przy błędnych parametrach."""
    from .tariff_sim import ALL_TARIFFS
    try:
        a = date.fromisoformat(request.args.get('from', ''))
        b = date.fromisoformat(request.args.get('to', ''))
    except ValueError:
        raise ValueError('parametry from/to muszą mieć format YYYY-MM-DD')
    if a > b:
        raise ValueError('from musi być nie późniejsze niż to')
    if (b - a).days + 1 > _TARIFF_HOURLY_MAX_DAYS:
        raise ValueError(f'zakres nie może przekraczać {_TARIFF_HOURLY_MAX_DAYS} dni')
    raw = request.args.get('tariffs')
    tariffs = tuple(t.strip() for t in raw.split(',') if t.strip()) if raw else ALL_TARIFFS
    unknown = [t for t in tariffs if t not in ALL_TARIFFS]
    if unknown or not tariffs:
        raise ValueError(f'nieznana taryfa: {", ".join(unknown) or raw}')
    return a, b, tariffs


@app.route('/api/tariff_hourly')
def api_tariff_hourly():
    """Strefy, ceny i koszty godzinowe wybranych taryf dla zakresu dat (E1)."""
    if _tariff_inputs_callback is None:
        return _tariff_error('tariff inputs not wired', 503)
    try:
        a, b, tariffs = _parse_tariff_range()
    except ValueError as exc:
        return _tariff_error(str(exc))
    from . import price_sources as _ps, tariff_sim as _ts
    inp = _tariff_inputs_callback()
    today = _today()
    future = b > today
    # zakres z dniem bieżącym/przyszłym: ceny RDN i pobór się zmieniają → cache tylko w 10-min kubełku
    bucket = _now().strftime('%Y%m%d%H%M')[:-1] if b >= today else None
    key = (a.isoformat(), b.isoformat(), tariffs, len(inp['rdn']), len(inp['kompas']),
           len(inp['import_by_hour']), repr(inp['settings']), inp['baseline'], bucket)
    cached = _tariff_hourly_cache.get(key)
    if cached is not None:
        return jsonify(cached)
    try:
        rdn, kompas = dict(inp['rdn']), dict(inp['kompas'])
        tomorrow = None
        ahead: dict = {}
        if b >= today:
            # PriceCache.ensure nie cache'uje dnia bieżącego, więc jego RDN też dociągamy tu
            for i in range(0, _TARIFF_AHEAD_DAYS + 1):
                day = today + timedelta(days=i)
                if not (a <= day <= b) and not (future and i == 1):
                    continue
                res = _ps.fetch_ahead(day, inp['price_cache'])
                ahead[day] = res
                rdn.update(res['rdn'])
                kompas.update(res['kompas'])
        if future:
            t = ahead[today + timedelta(days=1)]
            tomorrow = {'day': (today + timedelta(days=1)).isoformat(),
                        **{k: t[k] for k in ('rdn_available', 'reason', 'eurpln_fallback', 'eurpln_used')}}
        series = _ts.hourly_series(a, b, inp['import_by_hour'], inp['catalog'], tariffs,
                                   inp['settings'], rdn, kompas, inp['overrides'],
                                   dist_tariff=inp['baseline'])
        if a > today and 'dyn_a' in series and series['dyn_a']['available']:
            dayres = [ahead[d] for d in ahead if a <= d <= b]
            if dayres and not any(r['rdn_available'] for r in dayres):
                series['dyn_a'] = {'available': False, 'hours': [],
                                   'reason': next(r['reason'] for r in dayres if r['reason'])}
        past = {n: {**s, 'hours': [r for r in s['hours'] if r['key'][:10] <= today.isoformat()]}
                for n, s in series.items()}
        resp = {'ok': True, 'from': a.isoformat(), 'to': b.isoformat(),
                'zone_map': _ts.zone_map(series),
                'cost_by_zone': _ts.cost_by_zone(past, inp['catalog'], inp['settings'],
                                                 inp['overrides'])}
        if len(tariffs) >= 2:
            resp['cumulative_diff'] = _ts.cumulative_diff(past, tariffs[0], tariffs[1])
        resp['hours'] = ({n: s['hours'] for n, s in series.items()}
                         if (b - a).days + 1 <= _TARIFF_HOURLY_RAW_MAX_DAYS else None)
        if tomorrow is not None:
            resp['tomorrow'] = tomorrow
    except (ValueError, LookupError) as exc:
        return _tariff_error(str(exc))
    except Exception as exc:
        log.exception('tariff_hourly failed')
        return _tariff_error(str(exc), 500)
    if all(r['rdn_available'] for r in ahead.values()):      # brak RDN/sieci nie jest cache'owany
        _tariff_hourly_cache[key] = resp
        while len(_tariff_hourly_cache) > _TARIFF_HOURLY_CACHE_MAX:
            _tariff_hourly_cache.popitem(last=False)
    return jsonify(resp)


@app.route('/api/tariff_now')
def api_tariff_now():
    """Bieżąca strefa i cena taryfy użytkownika (baza porównań) + najbliższa zmiana strefy."""
    if _tariff_inputs_callback is None:
        return _tariff_error('tariff inputs not wired', 503)
    inp = _tariff_inputs_callback()
    tariff = inp.get('baseline') or 'G12w'
    now = _now().replace(minute=0, second=0, microsecond=0)
    try:
        module = _tariff_module()
        pt = module.price_at(now, tariff)
        nxt = module.next_change(now, tariff=tariff)
    except (ValueError, LookupError) as exc:
        return _tariff_error(str(exc))
    return jsonify({'ok': True, 'now': now.strftime('%Y-%m-%dT%H'), 'tariff': tariff,
                    'zone': pt.zone, 'net_per_kwh': pt.net, 'gross_per_kwh': pt.gross,
                    'next_change': nxt, 'level': pt.level, 'confidence': pt.confidence,
                    'period_from': pt.period_from})


@app.route('/api/tariff/schedule')
def api_tariff_schedule():
    """Harmonogram stref i cen od `start` (`YYYY-MM-DDTHH`, domyślnie bieżąca pełna godzina;
    może być w przeszłości), `hours` 1–168, domyślnie 48."""
    import re
    from .tariff_catalog import load_catalog
    try:
        hours = int(request.args.get('hours', 48))
    except ValueError:
        return _tariff_error('hours musi być liczbą całkowitą 1–168')
    if not 1 <= hours <= 168:
        return _tariff_error('hours musi być w zakresie 1–168')
    tariff = request.args.get('tariff') or None
    if tariff is not None and (tariff == 'dynamic_distribution_zones'
                               or tariff not in load_catalog()['zones']):
        return _tariff_error(f'nieznana taryfa: {tariff}')
    now = _now()
    start = now
    raw_start = request.args.get('start')
    if raw_start is not None:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}', raw_start):
            return _tariff_error('start musi mieć format YYYY-MM-DDTHH')
        try:
            start = datetime.strptime(raw_start, '%Y-%m-%dT%H')
        except ValueError:
            return _tariff_error('start: nieprawidłowa data lub godzina')
    try:
        pts = _tariff_module().schedule(start, hours, tariff)
    except (ValueError, LookupError) as exc:
        return _tariff_error(str(exc))
    return jsonify({'ok': True, 'generated_at': now.isoformat(timespec='seconds'),
                    'tariff': pts[0].tariff, 'hours': hours,
                    'schedule': [{'hour': p.hour, 'tariff': p.tariff, 'zone': p.zone, 'is_peak': p.is_peak,
                                  'level': p.level, 'gross': round(p.gross, 5), 'net': round(p.net, 5),
                                  'confidence': p.confidence} for p in pts]})


@app.route('/api/tariff_catalog')
def api_tariff_catalog():
    """Katalog taryf (tylko odczyt): meta, strefy i rozwinięte okresy cennika."""
    if _tariff_inputs_callback is None:
        return _tariff_error('tariff inputs not wired', 503)
    from .tariff_catalog import _expand
    cat = _tariff_inputs_callback()['catalog']
    try:
        periods = [_expand(cat, e) for e in cat['periods']]
    except (ValueError, LookupError) as exc:
        return _tariff_error(f'błędny katalog taryf: {exc}', 500)
    return jsonify({'ok': True, 'meta': cat['_meta'], 'zones': cat['zones'], 'periods': periods})


def _explain_invoices() -> dict:
    """Faktury z invoice_store do rozbicia/porównań (puste, gdy brak ścieżki albo błąd odczytu)."""
    if _invoice_path is None:
        return {}
    try:
        from . import invoice_store as _is
        return _is.filter_real(_is.load(_invoice_path))
    except Exception:
        log.exception('tariff explain: odczyt faktur nieudany')
        return {}


def _explain_import() -> Optional[dict]:
    if _tariff_inputs_callback is None:
        return None
    return _tariff_inputs_callback().get('import_by_hour') or {}


@app.route('/api/tariff/rates')
def api_tariff_rates():
    """Cennik wierszami (katalog + korekty ręczne) z filtrami; tylko odczyt."""
    from . import tariff_explain as _te
    a = request.args.get
    try:
        return jsonify(_te.rates_rows(
            _tariff_module(), _explain_invoices(), tariff=a('tariff') or None, zone=a('zone') or None,
            component=a('component') or None, date_from=a('from') or None, date_to=a('to') or None,
            source=a('source') or None, confidence=a('confidence') or None, q=a('q')))
    except (ValueError, LookupError) as exc:
        return _tariff_error(str(exc))
    except Exception as exc:
        log.exception('tariff rates failed')
        return _tariff_error(str(exc), 500)


@app.route('/api/tariff/breakdown')
def api_tariff_breakdown():
    """Rozbicie ceny/kosztu na składniki dla godziny, doby, miesiąca albo faktury."""
    from . import tariff_explain as _te
    a = request.args.get
    imports = _explain_import()
    if imports is None and not a('at'):
        return _tariff_error('tariff inputs not wired', 503)
    try:
        return jsonify(_te.breakdown(
            _tariff_module(), imports, _explain_invoices(), tariff=a('tariff') or None, at=a('at'),
            day=a('day'), month=a('month'), invoice=a('invoice'), include=a('include'), basis=a('basis')))
    except (ValueError, LookupError) as exc:
        return _tariff_error(str(exc))
    except Exception as exc:
        log.exception('tariff breakdown failed')
        return _tariff_error(str(exc), 500)


@app.route('/api/tariff/compare')
def api_tariff_compare():
    """Porównania: taryfa↔taryfa, oś czasu okresów, dokument↔faktura."""
    from . import tariff_explain as _te
    a = request.args.get
    mode = a('mode')
    if mode not in ('tariff', 'period', 'invoice'):
        return _tariff_error('mode musi być tariff, period albo invoice')
    imports = _explain_import() if mode == 'tariff' else {}
    if imports is None:
        return _tariff_error('tariff inputs not wired', 503)
    try:
        module = _tariff_module()
        if mode == 'tariff':
            res = _te.compare_tariff(module, imports, a=a('a'), b=a('b'), scope=a('scope') or 'month',
                                     at=a('at'), include=a('include'), basis=a('basis'))
        elif mode == 'period':
            res = _te.compare_period(module, tariff=a('tariff') or None, zone=a('zone') or None,
                                     date_from=a('from') or None, date_to=a('to') or None,
                                     include=a('include'), basis=a('basis'))
        else:
            res = _te.compare_invoice(module, _explain_invoices(), month=a('month'))
        return jsonify(res)
    except (ValueError, LookupError) as exc:
        return _tariff_error(str(exc))
    except Exception as exc:
        log.exception('tariff compare failed')
        return _tariff_error(str(exc), 500)


@app.route('/api/invoice/upload', methods=['POST'])
def invoice_upload():
    if _invoice_reconcile_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    files = request.files.getlist('files') or request.files.getlist('file')
    if not files:
        return jsonify({'ok': False, 'error': 'no file(s) attached (field name: files)'}), 400
    from .invoice_ingest import ingest_pdfs
    ingested = ingest_pdfs([(f.filename or 'upload', f.read()) for f in files], _invoice_path)
    if ingested['parsed_list']:
        try:
            _invoice_reconcile_callback(ingested['parsed_list'], ingested['raw_texts'],
                                        ingested['pdf_bytes_map'])
        except Exception as exc:
            log.exception('Invoice reconcile callback failed')
            return jsonify({'ok': False, 'error': str(exc), 'results': ingested['results']}), 500
    return jsonify({'ok': True, 'results': ingested['results']})


@app.route('/api/ebok/sync', methods=['POST'])
def ebok_sync():
    """Trigger one eBOK sync (download+ingest missing invoices/corrections)."""
    if _ebok_sync_callback is None:
        return jsonify({'ok': False, 'error': 'eBOK nie skonfigurowany (brak danych logowania)'}), 503
    try:
        summary = _ebok_sync_callback()
        return jsonify(summary)
    except Exception as exc:
        log.exception('eBOK sync failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/ebok/diag')
def ebok_diag():
    """Read-only: stan listy dokumentów eBOK i co zaimportowałby sync."""
    if _ebok_diag_callback is None:
        return jsonify({'ok': False, 'error': 'eBOK nie skonfigurowany (brak danych logowania)'}), 503
    return jsonify(_ebok_diag_callback())


@app.route('/api/ebok/status')
def ebok_status():
    if _ebok_status_callback is None:
        return jsonify({'configured': False})
    return jsonify(_ebok_status_callback())


@app.route('/api/ebok/payment-status')
def ebok_payment_status():
    if _ebok_payment_status_callback is None:
        return jsonify({'active': None})
    return jsonify(_ebok_payment_status_callback())


@app.route('/api/ebok/payment-status/dismiss', methods=['POST'])
def ebok_payment_dismiss():
    if _ebok_payment_dismiss_callback is None:
        return jsonify({'ok': False, 'error': 'niedostępne'}), 503
    body = request.get_json(silent=True)
    signature = body.get('signature') if isinstance(body, dict) else None
    signature = signature.strip() if isinstance(signature, str) else ''
    if not signature:
        return jsonify({'ok': False, 'error': 'brak sygnatury'}), 400
    if not _ebok_payment_dismiss_callback(signature):
        return jsonify({'ok': False, 'error': 'nie ma takiej rozbieżności'}), 404
    return jsonify({'ok': True})


@app.route('/api/invoice/debug', methods=['POST'])
def invoice_debug():
    """Parse a PDF and return raw extracted text + fields, without saving."""
    files = request.files.getlist('files') or request.files.getlist('file')
    if not files:
        return jsonify({'ok': False, 'error': 'no file attached'}), 400
    from .invoice_parser import parse_invoice_debug
    f = files[0]
    result = parse_invoice_debug(f.read())
    return jsonify(result)


@app.route('/api/invoice/remove', methods=['POST'])
def invoice_remove():
    """Remove an invoice (and revert its historic.json snapshot)."""
    if _invoice_remove_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    data = request.get_json(silent=True) or {}
    key = str(data.get('key', ''))
    if not key:
        return jsonify({'ok': False, 'error': 'key required'}), 400
    try:
        record = _invoice_remove_callback(key)
        return jsonify({'ok': True, 'removed_key': key, 'had_snapshot': bool((record or {}).get('pre_reconcile'))})
    except Exception as exc:
        log.exception('Invoice remove failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/invoice/pdf')
def invoice_pdf():
    """Serve the originally uploaded PDF for an invoice, if it was persisted."""
    key = request.args.get('key', '')
    if not key or _invoice_path is None:
        return jsonify({'ok': False, 'error': 'key required'}), 400
    from . import invoice_store as _istore
    pdf_bytes = _istore.load_pdf(key, _invoice_path)
    if pdf_bytes is None:
        return jsonify({'ok': False, 'error': 'no stored PDF for this invoice'}), 404
    rec = _istore.get(key, _invoice_path) or {}
    download_name = (rec.get('filename') or f'{key}.pdf').replace('"', '')
    return Response(pdf_bytes, mimetype='application/pdf', headers={
        'Content-Disposition': f'inline; filename="{download_name}"',
    })


@app.route('/api/invoice/reparse', methods=['POST'])
def invoice_reparse():
    """Re-run the parser over a stored PDF — e.g. after a parser/layout
    improvement — without asking the user to find and re-upload the file."""
    if _invoice_reconcile_callback is None or _invoice_path is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    data = request.get_json(silent=True) or {}
    key = str(data.get('key', ''))
    if not key:
        return jsonify({'ok': False, 'error': 'key required'}), 400
    try:
        from . import invoice_store as _istore
        pdf_bytes = _istore.load_pdf(key, _invoice_path)
        if pdf_bytes is None:
            return jsonify({'ok': False, 'error': 'no stored PDF for this invoice'}), 404
        rec = _istore.get(key, _invoice_path) or {}
        fname = rec.get('filename') or key
        from .invoice_parser import parse_invoice, parse_invoice_debug, InvoiceParseError
        try:
            parsed = parse_invoice(pdf_bytes)
        except InvoiceParseError as exc:
            return jsonify({'ok': False, 'error': str(exc)}), 400
        parsed._filename = fname  # type: ignore[attr-defined]
        raw_texts = {}
        if parsed.warnings:
            raw_texts[fname] = parse_invoice_debug(pdf_bytes).get('text', '')
        _invoice_reconcile_callback([parsed], raw_texts, {fname: pdf_bytes})
        return jsonify({'ok': True, 'key': f'{parsed.year}-{parsed.month:02d}',
                        'warnings': parsed.warnings})
    except Exception as exc:
        log.exception('Invoice reparse failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/invoice/train_form')
def invoice_train_form():
    """Return raw_text + best-effort field values for a given invoice key."""
    key = request.args.get('key', '')
    if not key or _invoice_path is None:
        return jsonify({'ok': False, 'error': 'key required'}), 400
    try:
        from . import invoice_store as _istore
        rec = _istore.get(key, _invoice_path)
        if rec is None:
            return jsonify({'ok': False, 'error': 'invoice not found'}), 404
        raw_text = rec.get('raw_text', '')
        # Re-parse from stored raw_text if available (to apply any newly learned patterns)
        fields: dict = {}
        spans: dict = {}
        if raw_text:
            try:
                from .invoice_parser import _parse_text, find_field_spans, InvoiceParseError
                from dataclasses import asdict
                parsed = _parse_text(raw_text)
                fields = asdict(parsed)
                spans = find_field_spans(raw_text, fields)
            except Exception:
                # Even if parse failed entirely, try to get spans for whatever was extracted
                try:
                    from .invoice_parser import find_field_spans
                    spans = find_field_spans(raw_text, fields)
                except Exception:
                    pass
        # Fall back to stored values for any field not parsed
        for fk in ['year', 'month', 'imported_kwh', 'exported_kwh', 'imported_kwh_peak',
                   'imported_kwh_offpeak', 'energy_peak_net', 'energy_offpeak_net',
                   'amount_due_pln', 'avg_price_pln_kwh', 'deposit_current_pln',
                   'deposit_previous_pln', 'deposit_used_pln', 'fixed_mocowa_net',
                   'fixed_abonament_net', 'fixed_stalysieciowy_net', 'invoice_number']:
            if fields.get(fk) is None and rec.get(fk) is not None:
                fields[fk] = rec[fk]
        return jsonify({'ok': True, 'key': key, 'raw_text': raw_text,
                        'filename': rec.get('filename', ''), 'fields': fields,
                        'spans': spans})
    except Exception as exc:
        log.exception('train_form failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/invoice/train', methods=['POST'])
def invoice_train():
    """Accept corrected field values, derive layout patterns, and reconcile the invoice."""
    if _invoice_train_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    data = request.get_json(silent=True) or {}
    key = str(data.get('key', ''))
    try:
        year  = int(data.get('year', 0))
        month = int(data.get('month', 0))
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'year and month must be integers'}), 400
    if not key or not (1 <= month <= 12) or year < 2000:
        return jsonify({'ok': False, 'error': 'key, valid year and month required'}), 400
    fields = data.get('fields', {})
    raw_text = data.get('raw_text', '')
    filename = data.get('filename', '')
    try:
        result = _invoice_train_callback(key, year, month, fields, raw_text, filename)
        return jsonify(result)
    except Exception as exc:
        log.exception('Invoice train failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/invoice/layouts/clear', methods=['POST'])
def invoice_layouts_clear():
    """Reset all learned layout patterns."""
    if _layouts_path is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    try:
        from . import invoice_layouts as _il
        _il.clear(_layouts_path)
        return jsonify({'ok': True})
    except Exception as exc:
        log.exception('Layouts clear failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


def _build_layouts_summary() -> Optional[dict]:
    if _layouts_path is None:
        return None
    try:
        from . import invoice_layouts as _il
        return _il.summary(_layouts_path)
    except Exception:
        return None


@app.route('/api/rcem/override', methods=['POST'])
def rcem_override():
    if _rcem_override_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    data = request.get_json(silent=True) or {}
    month = str(data.get('month', ''))
    price = data.get('price')
    if not re.match(r'^\d{4}-\d{2}$', month):
        return jsonify({'ok': False, 'error': 'invalid month (YYYY-MM)'}), 400
    try:
        price = float(price)
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'invalid price'}), 400
    if not (0 < price <= 2.0):
        return jsonify({'ok': False, 'error': 'price out of range (0, 2.0]'}), 400
    try:
        _rcem_override_callback(month, price)
        return jsonify({'ok': True, 'month': month, 'price': price})
    except Exception as exc:
        log.exception('RCEm override failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/historic/patch', methods=['POST'])
def historic_patch():
    if _historic_patch_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    data = request.get_json(silent=True) or {}
    try:
        year = int(data['year'])
        month = int(data['month'])
    except (KeyError, TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'year and month (integers) required'}), 400
    field = str(data.get('field', ''))
    value = data.get('value')
    if not field:
        return jsonify({'ok': False, 'error': 'field required'}), 400
    try:
        value = float(value)
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'value must be numeric'}), 400
    try:
        ok = _historic_patch_callback(year, month, field, value)
        if not ok:
            return jsonify({'ok': False, 'error': f'{year}-{month:02d} not found in historic.json'}), 404
        return jsonify({'ok': True, 'year': year, 'month': month, 'field': field, 'value': value})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        log.exception('Historic patch failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/historic/reread-month', methods=['POST'])
def historic_reread_month():
    """
    Backfill miesiąca ze statystyk długoterminowych HA i nadpisz rekord w historic.json.

    Używane jednorazowo po błędzie strefy czasowej (month_close strzelił po resecie
    utility_meter i zapisał zera). Statystyki HA przeżywają reset liczników.

    Body: {"year": 2026, "month": 6}
    """
    if _reread_month_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    data = request.get_json(silent=True) or {}
    try:
        year = int(data['year'])
        month = int(data['month'])
    except (KeyError, TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'year and month (integers) required'}), 400
    try:
        result = _reread_month_callback(year, month)
        if result is None:
            return jsonify({'ok': False,
                            'error': f'Brak danych w statystykach HA dla {year}-{month:02d}. '
                                     'Sprawdź czy recorder ma statystyki dla encji produkcji.'}), 404
        return jsonify({'ok': True, 'year': year, 'month': month,
                        'produced_kwh': result.produced_kwh,
                        'exported_kwh': result.exported_kwh,
                        'self_consumed_savings_pln': result.self_consumed_savings_pln,
                        'feedin_revenue_pln': result.feedin_revenue_pln,
                        'rcem_status': result.rcem_status})
    except Exception as exc:
        log.exception('Reread-month failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/historic/simulate-rebase', methods=['POST'])
def historic_simulate_rebase():
    """
    v0.35.0 dry run: re-fetch every historic month from HA's lifetime
    (never-resetting) meters, dynamically resolved from the HA Energy
    Dashboard's own configuration (see live_reader.get_energy_dashboard_sources),
    and diff every kWh field + the ROI headline figures against what's
    currently stored — WITHOUT writing anything.

    See docs/pv_roi_energy_rebase (plan) for why: the monthly utility_meter
    sensors this add-on read before 0.35.0 disagree with the Energy
    Dashboard's own configured production source by several percent some
    months, and consumed_kwh (previously read from
    sensor.house_consumption_energy_monthly) is now computed from
    produced/exported/imported directly — that sensor measured +82% high for
    July 2026 due to a utility_meter/non-monotonic-source interaction (see
    balance.py). Review the report, then call /api/historic/apply-rebase to
    actually rewrite historic.json.
    """
    if _simulate_rebase_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    try:
        report = _simulate_rebase_callback()
        return jsonify({'ok': True, **report})
    except Exception as exc:
        log.exception('Simulate-rebase failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/historic/apply-rebase', methods=['POST'])
def historic_apply_rebase():
    """
    Write the v0.35.0 kWh rebase to historic.json. Snapshots the pre-rebase
    file first (historic.pre-rebase-<timestamp>.json) and keeps any
    invoice-reconciled month's billed fields authoritative — see rebase.py.
    Always run /api/historic/simulate-rebase first and review the diff.
    """
    if _apply_rebase_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    try:
        report = _apply_rebase_callback()
        return jsonify({'ok': True, **report})
    except Exception as exc:
        log.exception('Apply-rebase failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/historic/simulate-sc-reprice', methods=['POST'])
def historic_simulate_sc_reprice():
    """Dry run: wycena autokonsumpcji i efektu baterii ceną strefy godziny dla całej historii (bez zapisu)."""
    if _simulate_sc_reprice_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    try:
        report = _simulate_sc_reprice_callback()
        return jsonify({'ok': True, **report})
    except Exception as exc:
        log.exception('Simulate-sc-reprice failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


@app.route('/api/historic/apply-sc-reprice', methods=['POST'])
def historic_apply_sc_reprice():
    """Zapisuje przeliczoną wycenę autokonsumpcji i efektu baterii; przed zapisem kopia historic.json.bak-<UTC>."""
    if _apply_sc_reprice_callback is None:
        return jsonify({'ok': False, 'error': 'not initialized'}), 503
    try:
        report = _apply_sc_reprice_callback()
        return jsonify({'ok': True, **report})
    except Exception as exc:
        log.exception('Apply-sc-reprice failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500




def _purchase_zone_cols(record) -> list:
    """Zakup z sieci w 3 kolumnach CSV [szczyt przedpoł., szczyt popoł., poza szczytem].

    Ten sam podział co `_purchaseCols` w static/app.js: gdy `purchased_kwh_zones` ma
    którykolwiek klucz G13 z wartością nie-None → [peak+morning_peak, evening_peak,
    offpeak+other] (brakujące = 0, wynik zaokrąglony do 3 miejsc). Inaczej
    [purchased_kwh_peak, None, purchased_kwh_offpeak]; None to pusta komórka, nie 0.
    """
    from .historic_store import THREE_ZONE_NAMES
    zones = record.purchased_kwh_zones
    if zones and any(zones.get(k) is not None for k in THREE_ZONE_NAMES):
        def v(k):
            return zones.get(k) or 0
        cols = [v('peak') + v('morning_peak'), v('evening_peak'), v('offpeak') + v('other')]
        return [round(x, 3) for x in cols]
    return [record.purchased_kwh_peak, None, record.purchased_kwh_offpeak]


@app.route('/api/export/csv')
def export_csv():
    with _lock:
        records = list(_state['records'])
        result  = _state['result']
    if result is None:
        return Response('Brak danych', status=202)

    today = date.today()
    current_ym = (today.year, today.month)

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        'Rok', 'Miesiac',
        'Wyprodukowane kWh', 'Sprzedane kWh', 'Autokons. kWh', 'Zuzycie kWh',
        'Zakup lacznie kWh', 'Zakup szczyt przedpol. kWh', 'Zakup szczyt popol. kWh', 'Zakup poza szczytem kWh',
        'Cena zakupu PLN/kWh', 'RCEm PLN/kWh',
        'Oszcz. autokons. PLN', 'Przychod sprzedazy PLN', 'Oszczednosci lacznie PLN',
        'Autarkia %', 'Koszt netto sieci PLN', 'Status RCEm',
    ])
    for r in sorted(records, key=lambda x: (x.year, x.month)):
        if (r.year, r.month) > current_ym:
            continue
        consumed = r.consumed_kwh or 0.0
        sc       = r.self_consumed_kwh or 0.0
        suff     = round(sc / consumed * 100, 1) if consumed > 0 else ''
        purchased = r.purchased_kwh or 0.0
        buy_px    = r.buy_price_pln_kwh or 0.0
        net_grid  = round(purchased * buy_px - (r.feedin_revenue_pln or 0.0), 2)
        savings   = round((r.self_consumed_savings_pln or 0.0) + (r.feedin_revenue_pln or 0.0), 2)
        w.writerow([
            r.year, r.month,
            r.produced_kwh, r.exported_kwh, r.self_consumed_kwh, r.consumed_kwh,
            r.purchased_kwh, *_purchase_zone_cols(r),
            r.buy_price_pln_kwh, r.feedin_price_pln_kwh,
            r.self_consumed_savings_pln, r.feedin_revenue_pln, savings,
            suff, net_grid, r.rcem_status,
        ])

    filename = f'pv_roi_{today.strftime("%Y%m%d")}.csv'
    return Response(
        '﻿' + buf.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename={filename}'},
    )


@app.route('/api/tariff_config')
def api_tariff_config_get():
    """GET — lista wpisów taryfowych (okres katalogu + korekty ręczne) + status aktywnej korekty."""
    from . import tariff_overrides as _to
    from datetime import date as _date
    module = _tariff_module()
    today = _date.today()
    tariffs: list = []
    cat_ef = None
    try:
        cat_ef = module._period_info(today)[1][:7]
        tariffs.append({'effective_from': cat_ef, 'note': 'Katalog (dokument URE/TD)',
                        'rates': module.legacy_rates(today), 'source': 'catalog'})
    except (LookupError, ValueError):
        pass
    base = _base_module(module)
    for ov in module.overrides:
        try:
            rates = _to.patch_to_rates(_single_override_module(module, ov), base,
                                       _date.fromisoformat(ov['from']))
        except (LookupError, ValueError):
            rates = {}
        tariffs.append({'effective_from': ov['from'][:7], 'note': ov.get('note') or '',
                        'rates': rates, 'source': 'manual'})
    active = _active_override(module, today)
    cur_ef = active['from'][:7] if active else cat_ef
    real = _load_real_billing()
    is_override = bool(_override_layer_rates(module, real, today))
    max_inv = max(real) if real else None
    if is_override:
        reason = (f'Faktura nie nadeszła (ostatnia: {max_inv or "brak"}, '
                  f'ogłoszona taryfa od: {cur_ef})')
    elif max_inv and _catalog_newer_than_invoice(
            module, today, _invoice_period_end(max_inv, real[max_inv])):
        reason = f'Cennik katalogu nowszy niż ostatnia faktura ({max_inv})'
    elif cur_ef:
        reason = (f'Faktura pokrywa okres (ostatnia: {max_inv}, baseline: {cur_ef})'
                  if max_inv else f'Baseline (brak faktur, current: {cur_ef})')
    else:
        reason = 'Brak wpisów taryfowych — używane litery fallback w kodzie'
    corrupt = _to.load_status(_tariff_overrides_path)[1] if _tariff_overrides_path else False
    return jsonify({
        'tariffs': tariffs,
        'corrupt': corrupt,
        'current_effective_from': cur_ef,
        'is_override_active': is_override,
        'active_reason': reason,
    })


@app.route('/api/tariff_config', methods=['POST'])
def api_tariff_config_upsert():
    """POST — upsert korekty ręcznej. Body JSON: {effective_from, note?, rates{}} (stary kształt)."""
    from . import tariff_overrides as _to
    from .tariff_module import _TWO_ZONE_VIEW
    from datetime import date as _date
    if not _tariff_overrides_path:
        return jsonify({'ok': False, 'error': 'tariff_config_path not configured'}), 500
    data = request.get_json(silent=True) or {}
    try:
        _to.validate_rates_entry(data)
        ef = data['effective_from']
        day = _date(int(ef[:4]), int(ef[5:7]), 1)
        module = _tariff_module()
        tariff = module.tariff_on(day)
        tariff = tariff if tariff in _TWO_ZONE_VIEW else 'G12w'
        entry = {'from': day.isoformat(), 'to': None, 'note': data.get('note') or '',
                 'patch': _to.entry_to_patch(data.get('rates') or {}, module, day, tariff)}
        current, corrupt = _to.load_status(_tariff_overrides_path)
        if corrupt:
            return jsonify({'ok': False, 'error': _OVERRIDES_CORRUPT_MSG}), 409
        _to.save(_to.upsert(current, entry), _tariff_overrides_path)
    except (ValueError, LookupError) as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    except Exception as e:
        log.exception('tariff_config upsert failed')
        return jsonify({'ok': False, 'error': str(e)}), 500
    return jsonify({'ok': True})


@app.route('/api/tariff_config/delete', methods=['POST'])
def api_tariff_config_delete():
    """POST — usuń korektę ręczną. Body JSON: {effective_from: 'YYYY-MM'}."""
    from . import tariff_overrides as _to
    if not _tariff_overrides_path:
        return jsonify({'ok': False, 'error': 'tariff_config_path not configured'}), 500
    data = request.get_json(silent=True) or {}
    ef = data.get('effective_from', '')
    if not ef:
        return jsonify({'ok': False, 'error': 'effective_from wymagane'}), 400
    try:
        current, corrupt = _to.load_status(_tariff_overrides_path)
        if corrupt:
            return jsonify({'ok': False, 'error': _OVERRIDES_CORRUPT_MSG}), 409
        _to.save(_to.remove(current, f'{ef}-01'), _tariff_overrides_path)
    except Exception as e:
        log.exception('tariff_config delete failed')
        return jsonify({'ok': False, 'error': str(e)}), 500
    return jsonify({'ok': True})


# ── strażnik cenników + formularz nowego okresu (T4) ─────────────────────────

_PERIOD_FORM_TARIFFS = ('G11', 'G12', 'G12w', 'G13')
_PERIOD_SCALARS = ('quality_net', 'oze_net', 'cogeneration_net', 'excise_net')
_PERIOD_FIXED = ('network_1ph', 'network_3ph', 'subscription_dist')
_PREVIEW_SAMPLES = {
    'G12w': (('wtorek 08:00', 1, 8), ('wtorek 14:00', 1, 14), ('sobota 12:00', 5, 12), ('wtorek 23:00', 1, 23)),
    'G12': (('wtorek 08:00', 1, 8), ('wtorek 14:00', 1, 14), ('sobota 12:00', 5, 12), ('wtorek 23:00', 1, 23)),
    'G13': (('wtorek 08:00', 1, 8), ('wtorek 15:00', 1, 15), ('wtorek 20:00', 1, 20), ('sobota 12:00', 5, 12)),
}


@app.route('/api/tariff_guard')
def api_tariff_guard_get():
    """GET — stan strażnika cenników + czy dziś obowiązuje okres `assumed` (brak wpisanego okresu)."""
    from . import tariff_guard as _tg
    if not _tariff_guard_path:
        return _tariff_error('tariff_guard_path not configured', 500)
    try:
        module = _tariff_module()
        now = datetime.now()
        active = False
        try:
            active = module.price_at(now).confidence == 'assumed'
        except LookupError:
            pass
        valid_to = module._period_info(now.date())[0]['valid_to'] if active else None
        return jsonify({'ok': True, 'state': _tg.load_state(_tariff_guard_path),
                        'assumed': {'active': active, 'period_valid_to': valid_to,
                                    'tariff': module.tariff_on(now.date())}})
    except Exception as e:
        log.exception('tariff_guard get failed')
        return _tariff_error(str(e), 500)


@app.route('/api/tariff_guard/ack', methods=['POST'])
def api_tariff_guard_ack():
    """POST — odkłada baner nowych dokumentów (czyści `new_documents`)."""
    from . import tariff_guard as _tg
    if not _tariff_guard_path:
        return _tariff_error('tariff_guard_path not configured', 500)
    try:
        _tg.save_state(_tg.acknowledge(_tg.load_state(_tariff_guard_path)), _tariff_guard_path)
    except Exception as e:
        log.exception('tariff_guard ack failed')
        return _tariff_error(str(e), 500)
    return jsonify({'ok': True})


@app.route('/api/tariff_period/form')
def api_tariff_period_form():
    """GET ?tariff=G12w — strefy i bieżące wartości okresu (prefill formularza nowego okresu)."""
    tariff = request.args.get('tariff', '')
    if tariff not in _PERIOD_FORM_TARIFFS:
        return _tariff_error(f'taryfa musi być jedną z {", ".join(_PERIOD_FORM_TARIFFS)}')
    try:
        module = _tariff_module()
        today = date.today()
        period = module._period_info(today)[0]
        nxt = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        energy = {tariff: dict(period['energy_net'][tariff])}
        dist = {tariff: dict(period['dist_var_net'][tariff])}
        fixed = period.get('fixed_net') or {}
        values = {'energy_net': energy, 'dist_var_net': dist,
                  **{k: period[k] for k in _PERIOD_SCALARS},
                  'fixed_net': {k: fixed[k] for k in _PERIOD_FIXED if k in fixed}}
        return jsonify({'ok': True, 'tariff': tariff, 'from_default': nxt.isoformat(),
                        'zones': {'energy_net': list(energy[tariff]), 'dist_var_net': list(dist[tariff])},
                        'values': values})
    except (LookupError, ValueError, KeyError) as e:
        return _tariff_error(str(e))
    except Exception as e:
        log.exception('tariff_period form failed')
        return _tariff_error(str(e), 500)


_OVERRIDES_CORRUPT_MSG = 'Plik korekt uszkodzony (kopia .corrupt) — napraw albo usuń przed zapisem'


def _period_entry(data: dict) -> dict:
    """Wpis korekty z body `{from, to?, note?, patch}` (walidacja schematu + `from` = 1. dzień miesiąca)."""
    from . import tariff_overrides as _to
    start = data.get('from')
    try:
        day = date.fromisoformat(start)
    except (TypeError, ValueError):
        raise ValueError(f'from musi mieć format RRRR-MM-DD, otrzymano {start!r}') from None
    if day.day != 1:
        raise ValueError('Okres cennika musi zaczynać się 1. dnia miesiąca')
    entry = {'from': day.isoformat(), 'to': data.get('to') or None,
             'note': data.get('note') or '', 'patch': data.get('patch')}
    _to.validate([entry])

    def _has_number(node) -> bool:
        if isinstance(node, dict):
            return any(_has_number(v) for v in node.values())
        return isinstance(node, (int, float)) and not isinstance(node, bool)

    if not _has_number(entry['patch']):
        raise ValueError('Nic nie zmieniono — podaj przynajmniej jedną stawkę')
    return entry


def _merge_patch(base: dict, new: dict) -> dict:
    """Głębokie scalenie patchy korekty: liście z `new` wygrywają, pozostałe pola `base` zostają."""
    out = dict(base)
    for k, v in new.items():
        out[k] = _merge_patch(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


@app.route('/api/tariff_period/preview', methods=['POST'])
def api_tariff_period_preview():
    """POST {from, tariff, patch} — cena brutto w przykładowych godzinach; nic nie zapisuje."""
    data = request.get_json(silent=True) or {}
    tariff = data.get('tariff')
    if tariff not in _PERIOD_FORM_TARIFFS:
        return _tariff_error(f'taryfa musi być jedną z {", ".join(_PERIOD_FORM_TARIFFS)}')
    try:
        entry = _period_entry(data)
        module = _single_override_module(_tariff_module(), entry)
        start = date.fromisoformat(entry['from'])
        samples = []
        for label, weekday, hour in _PREVIEW_SAMPLES.get(tariff, _PREVIEW_SAMPLES['G12w']):
            day = start + timedelta(days=(weekday - start.weekday()) % 7)
            dt = datetime(day.year, day.month, day.day, hour)
            p = module.price_at(dt, tariff)
            samples.append({'label': label, 'dt': dt.isoformat(), 'zone': p.zone, 'level': p.level,
                            'gross_per_kwh': round(p.gross, 4)})
        return jsonify({'ok': True, 'samples': samples})
    except (ValueError, LookupError, KeyError, TypeError) as e:
        return _tariff_error(str(e))
    except Exception as e:
        log.exception('tariff_period preview failed')
        return _tariff_error(str(e), 500)


@app.route('/api/tariff_period', methods=['POST'])
def api_tariff_period_save():
    """POST {from, to?, note?, patch} — zapis nowego okresu jako korekty w tariff_overrides.json."""
    from . import tariff_overrides as _to
    if not _tariff_overrides_path:
        return _tariff_error('tariff_config_path not configured', 500)
    try:
        entry = _period_entry(request.get_json(silent=True) or {})
        current, corrupt = _to.load_status(_tariff_overrides_path)
        if corrupt:
            return _tariff_error(_OVERRIDES_CORRUPT_MSG, 409)
        old = next((e for e in current if e.get('from') == entry['from']), None)
        if old:     # formularz wysyła tylko zmienione pola — reszta wcześniejszej korekty tego miesiąca zostaje
            entry = {**entry, 'to': entry['to'] or old.get('to'), 'note': entry['note'] or old.get('note') or '',
                     'patch': _merge_patch(old.get('patch') or {}, entry['patch'])}
        _to.save(_to.upsert(current, entry), _tariff_overrides_path)
    except (ValueError, LookupError) as e:
        return _tariff_error(str(e))
    except Exception as e:
        log.exception('tariff_period save failed')
        return _tariff_error(str(e), 500)
    return jsonify({'ok': True})


@app.route('/api/tariff_config/derived')
def api_tariff_config_derived():
    """GET — read-only oś zmian taryfy odtworzona z historii faktur billing.

    Zwraca:
      { changes: [{effective_from, changed:[{field,from,to}], rates, source_invoice}],
        existing_effective_from: [YYYY-MM] }
    changes posortowane najnowsze-pierwsze (ułatwia renderowanie).
    existing_effective_from: lista miesięcy ręcznych korekt taryfy —
    pozwala UI oznaczyć, które wykryte zmiany mają już odpowiadającą korektę.
    """
    real = _load_real_billing()
    changes = list(reversed(_derive_tariff_changes(real)))

    try:
        existing = [o['from'][:7] for o in _tariff_module().overrides]
    except Exception:
        existing = []

    return jsonify({'changes': changes, 'existing_effective_from': existing})


@app.route('/api/battery_config')
def api_battery_config_get():
    """Konfiguracja wirtualnego drugiego modułu magazynu (zakładka Magazyn)."""
    from . import battery_store as _bs
    if not _battery_config_path:
        return jsonify({'ok': False, 'error': 'battery_config_path not configured'}), 500
    return jsonify({'ok': True, 'config': _bs.load_config(_battery_config_path).to_dict()})


@app.route('/api/battery_config', methods=['POST'])
def api_battery_config_post():
    """Zapisz konfigurację magazynu i przelicz symulację (callback z main.py)."""
    from .battery_sim import BatteryConfig
    if not _battery_config_path or _battery_config_callback is None:
        return jsonify({'ok': False, 'error': 'battery config not wired'}), 500
    try:
        payload = request.get_json(force=True) or {}
        cfg = BatteryConfig.from_dict(payload)
        if cfg.usable_kwh <= 0 or cfg.power_kw <= 0 or cfg.module_price_pln <= 0:
            raise ValueError('pojemność, moc i cena muszą być > 0')
        if not (0.5 <= cfg.roundtrip_eff <= 1.0):
            raise ValueError('sprawność musi być w zakresie 0.5–1.0')
        if len(cfg.start_month) != 7 or cfg.start_month[4] != '-':
            raise ValueError('start_month musi być YYYY-MM')
        _battery_config_callback(cfg)
        return jsonify({'ok': True, 'config': cfg.to_dict()})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        log.exception('battery_config POST failed')
        return jsonify({'ok': False, 'error': str(exc)}), 500


_STATIC_DIR = Path(__file__).parent / 'static'
_INDEX_HTML = (_STATIC_DIR / 'index.html').read_text(encoding='utf-8').replace('{{VERSION}}', __version__)
_APP_JS  = (_STATIC_DIR / 'app.js').read_text(encoding='utf-8')
_APP_CSS = (_STATIC_DIR / 'app.css').read_text(encoding='utf-8')
_VENDOR_FILES = {
    'chart.umd.min.js':            (_STATIC_DIR / 'vendor' / 'chart.umd.min.js').read_bytes(),
    'chartjs-chart-sankey.min.js': (_STATIC_DIR / 'vendor' / 'chartjs-chart-sankey.min.js').read_bytes(),
}


@app.after_request
def _set_cache_headers(response):
    """Mobile WebView (HA Companion) caches HTML/JS aggressively and never
    revalidates — force-close does not clear it. The shell and API responses
    must never be cached; the versioned static assets (URL carries ?v=<version>,
    so a release bump is a new URL) are safe to cache forever."""
    if request.path == '/' or request.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    elif request.path in ('/app.js', '/app.css') or request.path.startswith('/vendor/'):
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    return response


@app.route('/')
def index():
    # mimetype WITHOUT an explicit charset — Werkzeug appends its own
    # "; charset=utf-8" for text/* types, and does so unconditionally even
    # when one is already present, producing a duplicated header otherwise.
    return Response(_INDEX_HTML, mimetype='text/html')


@app.route('/app.js')
def app_js():
    return Response(_APP_JS, mimetype='application/javascript; charset=utf-8')


@app.route('/app.css')
def app_css():
    return Response(_APP_CSS, mimetype='text/css')  # see index() re: duplicated charset


@app.route('/vendor/<path:filename>')
def vendor(filename):
    data = _VENDOR_FILES.get(filename)
    if data is None:
        return '', 404
    return Response(data, mimetype='application/javascript; charset=utf-8')


def start_server(port: int = 8099) -> None:
    from waitress import serve
    logging.getLogger('waitress').setLevel(logging.ERROR)
    t = threading.Thread(
        target=lambda: serve(app, host='0.0.0.0', port=port, threads=4),
        daemon=True,
        name='waitress-ui',
    )
    t.start()
    log.info('Web UI started on port %d (waitress)', port)

