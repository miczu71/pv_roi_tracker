"""
Add-on entry point — steady-state loop.

Jobs:
  • Poll every POLL_INTERVAL_MINUTES: read historic + live → ROI calc → MQTT publish
  • Month-close: 23:55 on last day of each month
  • RCEm scrape: days 11–20 at 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, 20:00, 22:00 local time
    Skips if previous month price is already known; stops retrying once found.
  • RCEm correction scan: 1st of each month at 06:00 — catches corrections that appear
    after the 20th-day retry window has closed
"""
from __future__ import annotations

from datetime import date, datetime
import functools
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

logging.basicConfig(
    level=os.environ.get('LOG_LEVEL', 'info').upper(),
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
)
logger = logging.getLogger(__name__)

# ── Config from env (set by run.sh via bashio) ────────────────────────────────

HISTORIC_PATH          = Path(os.environ.get('HISTORIC_PATH', '/data/historic.json'))
FORECAST_HISTORY_PATH  = Path(os.environ.get('FORECAST_HISTORY_PATH', '/data/forecast_history.json'))
RCEM_HISTORY_PATH      = Path(os.environ.get('RCEM_HISTORY_PATH', '/data/rcem_history.json'))
RCEM_CORRECTIONS_PATH  = Path(os.environ.get('RCEM_CORRECTIONS_PATH', '/data/rcem_corrections.json'))
INVOICE_PATH           = Path(os.environ.get('INVOICE_PATH', '/data/invoices.json'))
INVOICE_LAYOUTS_PATH   = Path(os.environ.get('INVOICE_LAYOUTS_PATH', '/data/invoice_layouts.json'))
BACKUP_SHARE           = Path(os.environ.get('BACKUP_SHARE', '/share/pv_roi_tracker'))
RCE_HOURLY_CACHE_PATH  = Path(os.environ.get('RCE_HOURLY_CACHE_PATH', '/data/rce_hourly.json'))
MONTHLY_NOTIFY         = os.environ.get('MONTHLY_NOTIFY', 'true').lower() in ('1', 'true', 'yes')
PAYMENT_REMINDERS      = os.environ.get('PAYMENT_REMINDERS', 'true').lower() in ('1', 'true', 'yes')
TARIFF_CONFIG_PATH     = Path(os.environ.get('TARIFF_CONFIG_PATH', '/data/tariff_config.json'))  # tylko migracja
TARIFF_OVERRIDES_PATH  = Path(os.environ.get('TARIFF_OVERRIDES_PATH', '/data/tariff_overrides.json'))
BATTERY_CONFIG_PATH    = Path(os.environ.get('BATTERY_CONFIG_PATH', '/data/battery_config.json'))
BATTERY_HOURS_PATH     = Path(os.environ.get('BATTERY_HOURS_PATH', '/data/battery_sim.json'))
TARIFF_SIM_PATH        = Path(os.environ.get('TARIFF_SIM_PATH', '/data/tariff_sim.json'))
TARIFF_SETTINGS_PATH   = Path(os.environ.get('TARIFF_SETTINGS_PATH', '/data/tariff_settings.json'))
TARIFF_PRICE_CACHE_PATH = Path(os.environ.get('TARIFF_PRICE_CACHE_PATH', '/data/tariff_prices.json'))
HEATPUMP_HOURS_PATH    = Path(os.environ.get('HEATPUMP_HOURS_PATH', '/data/heatpump_hours.json'))
HEATPUMP_ENERGY_ENTITY        = os.environ.get('HEATPUMP_ENERGY_ENTITY', '')
HEATPUMP_HEATING_HOURS_ENTITY = os.environ.get('HEATPUMP_HEATING_HOURS_ENTITY', '')
HEATPUMP_DHW_HOURS_ENTITY     = os.environ.get('HEATPUMP_DHW_HOURS_ENTITY', '')
HEATPUMP_OUTDOOR_TEMP_ENTITY  = os.environ.get('HEATPUMP_OUTDOOR_TEMP_ENTITY', '')
HEATPUMP_HDD_BASE_TEMP        = float(os.environ.get('HEATPUMP_HDD_BASE_TEMP', '15.0'))
GROSS_INVESTMENT   = float(os.environ.get('GROSS_INVESTMENT', '51900.0'))
SUBSIDY            = float(os.environ.get('SUBSIDY', '28714.0'))
SYSTEM_KWP         = float(os.environ.get('SYSTEM_KWP', '6.72'))
POLL_INTERVAL      = int(os.environ.get('POLL_INTERVAL_MINUTES', '30'))
MQTT_HOST          = os.environ.get('MQTT_HOST', 'core-mosquitto')
MQTT_PORT          = int(os.environ.get('MQTT_PORT', '1883'))
MQTT_USER          = os.environ.get('MQTT_USER', '')
MQTT_PASSWORD      = os.environ.get('MQTT_PASSWORD', '')
DISCOUNT_RATE      = float(os.environ.get('DISCOUNT_RATE_REAL', '0.04'))
INFLATION_RATE     = float(os.environ.get('INFLATION_RATE', '0.05'))
COMPARISON_YIELD   = float(os.environ.get('COMPARISON_YIELD_RATE', '0.055'))
CO2_FACTOR         = float(os.environ.get('CO2_FACTOR_KG_KWH', '0.597'))
DEPOSIT_REFUND_PCT = float(os.environ.get('DEPOSIT_REFUND_PCT', '0.20'))
EBOK_USERNAME      = os.environ.get('EBOK_USERNAME', '')
EBOK_PASSWORD      = os.environ.get('EBOK_PASSWORD', '')
EBOK_PAYER_ID      = os.environ.get('EBOK_PAYER_ID', '')
EBOK_STATE_PATH    = Path(os.environ.get('EBOK_STATE_PATH', '/data/ebok_state.json'))
EBOK_PAYMENT_STATE_PATH = Path(os.environ.get('EBOK_PAYMENT_STATE_PATH', '/data/ebok_payment_state.json'))
EBOK_DOCUMENTS_PATH    = Path(os.environ.get('EBOK_DOCUMENTS_PATH', '/data/ebok_documents.json'))
INVOICE_FEED_DIR       = Path(os.environ.get('INVOICE_FEED_DIR', '/share/faktury/tauron'))
TARIFF_PERIODS_PATH = Path(os.environ.get('TARIFF_PERIODS_PATH', '/data/tariff_periods.json'))
TARIFF_INVOICE_NOTIFIED_PATH = Path(os.environ.get('TARIFF_INVOICE_NOTIFIED_PATH', '/data/tariff_invoice_notified.json'))
TARIFF_GUARD_PATH = Path(os.environ.get('TARIFF_GUARD_PATH', '/data/tariff_guard.json'))
CURRENT_TARIFF_OVERRIDE = os.environ.get('CURRENT_TARIFF_OVERRIDE', '')
ASSET_LIFETIME_YEARS       = float(os.environ.get('ASSET_LIFETIME_YEARS', '25.0'))
PANEL_DEGRADATION_PCT_YEAR = float(os.environ.get('PANEL_DEGRADATION_PCT_YEAR', '0.5'))
BATTERY_REPLACEMENT_COST   = float(os.environ.get('BATTERY_REPLACEMENT_COST', '0'))
BATTERY_REPLACEMENT_YEAR   = int(os.environ.get('BATTERY_REPLACEMENT_YEAR', '0'))
INVERTER_REPLACEMENT_COST  = float(os.environ.get('INVERTER_REPLACEMENT_COST', '0'))
INVERTER_REPLACEMENT_YEAR  = int(os.environ.get('INVERTER_REPLACEMENT_YEAR', '0'))


# ── Pure helpers (module-level so they're unit-testable without booting main()) ──

def replacement_costs(items) -> list:
    """Krotki (nazwa, koszt, rok) → lista (rok, koszt) dla roi. Pozycja wymaga kosztu i
    roku > 0; podane tylko jedno z nich to ostrzeżenie i pominięcie."""
    out = []
    for name, cost, year in items:
        if cost > 0 and year > 0:
            out.append((year, cost))
        elif cost > 0 or year > 0:
            logger.warning('Koszt wymiany (%s) pominięty: podaj i koszt, i rok', name)
    return out


REPLACEMENTS = replacement_costs([
    ('bateria', BATTERY_REPLACEMENT_COST, BATTERY_REPLACEMENT_YEAR),
    ('falownik', INVERTER_REPLACEMENT_COST, INVERTER_REPLACEMENT_YEAR),
])


def roi_kwargs() -> dict:
    """Parametry instalacji z opcji dodatku dla roi.calculate."""
    return dict(gross_investment=GROSS_INVESTMENT, subsidy=SUBSIDY,
                system_kwp=SYSTEM_KWP, discount_rate=DISCOUNT_RATE,
                inflation=INFLATION_RATE, comparison_yield=COMPARISON_YIELD,
                co2_factor=CO2_FACTOR, asset_lifetime_years=ASSET_LIFETIME_YEARS,
                panel_degradation_pct_year=PANEL_DEGRADATION_PCT_YEAR,
                replacements=REPLACEMENTS)


def previous_month(today) -> tuple:
    """Poprzedni miesiąc kalendarzowy względem `today` (obsługuje zawijanie stycznia)."""
    return (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)


def month_present(records, year: int, month: int) -> bool:
    """Czy dany rok/miesiąc jest już w liście MonthlyRecord (np. z historic_store.load())."""
    return any(r.year == year and r.month == month for r in records)


def month_has_data(records, year: int, month: int) -> bool:
    """Czy dany rok/miesiąc ma realny odczyt produkcji — nie tylko pusty wiersz-placeholder.

    Różni się od month_present(): placeholder (np. z importu CSV pivota Google Sheets,
    który zasiewa po jednym wierszu na każdy miesiąc kalendarzowy roku, także przyszłe)
    przechodzi month_present, bo klucz (rok, miesiąc) istnieje — ale nie ma w nim danych.
    Właśnie to uśpiło startowy catch-up przy incydencie 2026-08-01: lipiec „istniał",
    więc _catch_up_missing_month_close nie odpalił backfillu ze statystyk HA.
    """
    from . import historic_store
    return any(r.year == year and r.month == month and historic_store.has_energy_data(r.produced_kwh)
               for r in records)


def _mtd_battery(win_cur: dict, win_prev: dict, fallback_cur: float, fallback_prev: float) -> tuple:
    """(bieżący, rok temu) efekt baterii dla porównania r/r do dziś. Wycena godzinowa z tych
    samych okien tylko wtedy, gdy mają ją oba; inaczej obie kwoty zastępcze."""
    cur, prev = win_cur.get('battery_effect'), win_prev.get('battery_effect')
    if cur is not None and prev is not None:
        return cur, prev
    return fallback_cur, fallback_prev


def _months_since_commissioning(records, today) -> list:
    """Wszystkie (rok, miesiąc) od najwcześniejszego miesiąca z danymi do
    poprzedniego miesiąca kalendarzowego (włącznie).

    Dawne healery (_catch_up_missing_month_close, month_close_verify_job)
    sprawdzały wyłącznie previous_month(today) — awaria trwająca ≥2 miesiące
    (dłuższy przestój add-onu) zostawiała starsze luki na zawsze niezauważone,
    bo nic nigdy nie patrzyło dalej niż jeden miesiąc wstecz. Ograniczone do
    zakresu z realnymi danymi — sprawdzenie kilku-kilkunastu lat miesięcy
    jest tanie przy każdym starcie/weryfikacji.
    """
    from . import historic_store
    dated = [(r.year, r.month) for r in records if historic_store.has_energy_data(r.produced_kwh)]
    if not dated:
        return []
    start_y, start_m = min(dated)
    end_y, end_m = previous_month(today)
    months = []
    y, m = start_y, start_m
    while (y, m) <= (end_y, end_m):
        months.append((y, m))
        m += 1
        if m == 13:
            m = 1
            y += 1
    return months


def _heal_month_if_needed(records_by_key: dict, year: int, month: int) -> Optional[tuple[str, str]]:
    """Zwraca (kod_powodu, opis) jeśli miesiąc (rok, month) wymaga naprawy —
    brak danych LUB nadmierna rozbieżność między dwoma niezależnymi
    śledzeniami produkcji (patrz balance.py) — albo None jeśli miesiąc jest
    w porządku.

    kod_powodu to 'no_data' albo 'balance_breach' — stabilny identyfikator,
    nie tekst do dopasowania przez wywołującego (dawniej ta funkcja zwracała
    gołe zdanie po polsku; _scan_and_heal_all_months() musi teraz odróżnić te
    dwa przypadki, żeby zdecydować czy w ogóle wolno naprawiać rozliczony
    fakturą miesiąc — patrz tam).

    Cross-check to jedyny realny sygnał w tym kodzie: dawne healery
    sprawdzały tylko obecność danych (has_energy_data), więc miesiąc z
    prawdopodobnie błędnymi, ale niepustymi, wartościami przechodził bez
    naprawy. balance.py porównuje produced_kwh (rodzina Energy Dashboard) z
    cross_family_produced_kwh (rodzina inverter_total_yield) — normalny
    rozjazd to 0,6-6,5%; duży rozjazd bywa wart uwagi, choć nie dowodzi
    który sensor jest "zły".
    """
    from . import historic_store, balance
    rec = records_by_key.get((year, month))
    if rec is None or not historic_store.has_energy_data(rec.produced_kwh):
        return ('no_data', 'brak danych')
    b = balance.compute_balance(rec)
    if b['reason'] == 'breach':
        return ('balance_breach',
               f"niespójny bilans produkcji — rozjazd rodzin ({b['diff_kwh']} kWh, {b['diff_pct']}%)")
    return None


def _heal_action(reason: Optional[tuple[str, str]], reconciled: bool) -> str:
    """Decide what _scan_and_heal_all_months() should do for one month,
    given _heal_month_if_needed()'s reason and whether that month is
    invoice-reconciled. Pure decision function, split out from the healer
    loop so the actual regression (0.35.1's rebase armed a pre-existing
    startup healer that had no reconciled check — see docs/BLUEPRINT.md
    0.35.2) is testable without booting the scheduler/live_reader.

    Returns:
      'ok'                — nothing wrong, do nothing.
      'skip_reconciled'   — balance breach, but the month is invoice-
                             reconciled: never touch it, the invoice is
                             final (see rebase.py). Only cross_family_produced_kwh
                             may ever diverge here, which is a diagnostic
                             field, not grounds to rebuild billed data.
      'heal'              — call _reread_month(): either a genuine
                             balance breach on a NOT-yet-reconciled month, or
                             missing data ('no_data') — even on a reconciled
                             month, since an empty row has nothing final to
                             lose and reconcile_pending_invoices() reapplies
                             the billed fields right after, same startup.
    """
    if reason is None:
        return 'ok'
    code, _detail = reason
    if code == 'balance_breach' and reconciled:
        return 'skip_reconciled'
    return 'heal'


def _format_heatpump_push_line(hp_month: dict) -> str:
    """Jedna linia o pompie ciepła do pushu miesięcznego (Etap 3, docs/
    ROADMAP_HEATPUMP.md) z jednego wiersza `heatpump.aggregate_months()`.
    Pure formatting — split out so it's testable without booting main()."""
    cov = hp_month.get('pv_battery_coverage_pct')
    return (
        f"Pompa ciepła: {hp_month['kwh_total']:.0f} kWh "
        f"(grzanie {hp_month['kwh_heating']:.0f} / CWU {hp_month['kwh_dhw']:.0f}), "
        f"z sieci {hp_month['cash_pln']:.0f} zł (ekon. {hp_month['econ_pln']:.0f} zł)"
        + (f", PV+bateria pokryły {cov:.0f}%." if cov is not None else '.')
    )


def _notify_ha(title: str, message: str, target: str = 'family') -> bool:
    """True, gdy HA przyjął powiadomienie."""
    import requests as _req
    token = os.environ.get('SUPERVISOR_TOKEN', '')
    if not token:
        logger.debug('SUPERVISOR_TOKEN not set — skipping HA notification')
        return False
    try:
        _req.post(
            f'http://supervisor/core/api/services/notify/{target}',
            headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
            json={'title': title, 'message': message},
            timeout=15,
        ).raise_for_status()
        logger.info('HA notification sent (%s): %s', target, message)
        return True
    except Exception:
        logger.exception('HA notification failed')
        return False


def _send_payment_notes(notifications) -> int:
    """Push o terminie płatności (opcja `payment_reminders`); zwraca liczbę wysłanych."""
    if not PAYMENT_REMINDERS:
        return 0
    for note in notifications:
        _notify_ha('PV ROI Tracker — termin płatności', note['message'], target='kacper')
    return len(notifications)


# ── Rejestr zdrowia zadań ─────────────────────────────────────────────────────
# Każde zadanie tła raportuje wynik; agregat trafia do sensor.pv_roi_tracker_health.

_job_health: dict = {}


def _baseline_tariff() -> str:
    """Bieżąca taryfa bazowa porównań: override > ostatni okres > domyślna."""
    from . import tariff_history as _th, tariff_job
    return (_th.current(_th.load(TARIFF_PERIODS_PATH), CURRENT_TARIFF_OVERRIDE)
            or tariff_job.BASELINE_TARIFF)


def _periods_fns() -> tuple:
    """(funkcja szczytu, funkcja strefy) wg okresów taryfy z override'em bieżącej taryfy;
    (None, None) gdy brak okresów (symulacje zostają przy G12w)."""
    from . import tariff_catalog as _tcat, tariff_history as _th, tariff_zones as _tz
    periods = _th.with_override(_th.load(TARIFF_PERIODS_PATH), CURRENT_TARIFF_OVERRIDE, date.today())
    if not periods:
        return None, None
    catalog = _tcat.load_catalog()
    return _tz.peak_fn(periods, catalog), _tz.zone_fn(periods, catalog)


_HOUR_PRICE_WARNED: set = set()


def _warn_once(key, msg, *args) -> None:
    """Ostrzeżenie raz na klucz — wycena godzinowa woła to dziesiątki tysięcy razy."""
    if key not in _HOUR_PRICE_WARNED:
        _HOUR_PRICE_WARNED.add(key)
        logger.warning(msg, *args)


def _g13_invoice_rates(stored_invoices: dict, three_zone_months) -> dict:
    """`{YYYY-MM: {strefa katalogu: brutto}}` z faktur G13 z kompletem trzech stawek stref, tylko dla
    miesięcy trójstrefowych — stawki wyceniają godziny G13 zamiast katalogu."""
    from .tariff_invoice_check import G13_ZONES
    out: dict = {}
    for ym, inv in stored_invoices.items():
        if ym not in three_zone_months:
            continue
        zv = {cz: inv.get(f'{z}_gross') for z, cz in G13_ZONES.items()}
        if all(v is not None for v in zv.values()):
            out[ym] = zv
    return out


def _hour_price(tmod, dt, skip_months=(), g13_invoice=None):
    """Cena brutto godziny dla taryf trójstrefowych (G13, G13s); None dla G11/G12/G12w, miesięcy z
    `skip_months` i dat poza katalogiem. `g13_invoice`: `{YYYY-MM: {strefa katalogu: brutto}}`
    (`_g13_invoice_rates`) — stawki z faktury G13 mają pierwszeństwo przed katalogiem (tylko taryfa G13)."""
    ym = dt.strftime('%Y-%m')
    if ym in skip_months:
        return None
    try:
        tariff = tmod.tariff_on(dt.date())
        if tariff in ('G11', 'G12', 'G12w'):
            return None
        inv = (g13_invoice or {}).get(ym) if tariff == 'G13' else None   # G13s ma własne strefy — katalog
        if inv:
            zone = tmod.zone_at(dt, tariff)
            if zone in inv:
                return inv[zone]
            _warn_once(('zone', ym, zone), 'Heatpump: strefa %s (%s) bez stawki z faktury — cena z katalogu', zone, ym)
        return tmod.price_at(dt).gross
    except (LookupError, ValueError) as exc:
        _warn_once(('err', ym, type(exc).__name__),
                   'Heatpump: wycena godzin %s z modułu taryf nie powiodła się (%s) — para peak/offpeak', ym, exc)
        return None


def _current_feedin_estimate(today: date) -> dict:
    """Szacunek RCEm otwartego miesiąca (statystyki godzinowe z HA — kosztowne)."""
    from . import rce_hourly, rcem_scraper
    return rce_hourly.estimate_current_month_feedin_price(
        rcem_scraper._load_history(RCEM_HISTORY_PATH),
        cache_path=RCE_HOURLY_CACHE_PATH, today=today)


def _feedin_price_by_month(records: list, today: date, estimate=None) -> dict:
    """{YYYY-MM: zł/kWh} z rekordów; bieżący miesiąc bez RCEm dostaje szacunek."""
    prices = {f'{r.year}-{r.month:02d}': r.feedin_price_pln_kwh
              for r in records if r.feedin_price_pln_kwh is not None}
    current_ym = today.strftime('%Y-%m')
    if current_ym not in prices:
        est = (estimate or _current_feedin_estimate)(today)
        if est.get('estimate') is not None:
            prices[current_ym] = est['estimate']
    return prices


_DAILY_EXPORT_TTL_S = 3600
_DAILY_EXPORT_MONTHS = 15     # linia dzienna sięga 12 mies. + zapas na niezaksięgowane miesiące
_daily_export_cache: dict = {}


def _deposit_daily_export(today: date) -> Optional[dict]:
    """{date: kWh oddane} z dziennych statystyk HA, z cache w pamięci na 1 h.
    Pusty wynik (get_ha_tariff_stats sam połyka błędy) nie trafia do cache."""
    from dateutil.relativedelta import relativedelta
    from . import live_reader, rce_hourly

    start = (today.replace(day=1) - relativedelta(months=_DAILY_EXPORT_MONTHS)).isoformat()
    cache = _daily_export_cache
    if cache.get('start') == start and time.monotonic() - cache['at'] < _DAILY_EXPORT_TTL_S:
        return cache['data']
    stats = live_reader.get_ha_tariff_stats(
        [rce_hourly.EXPORT_ENTITY], start=start, period='day').get(rce_hourly.EXPORT_ENTITY)
    if not stats:
        logger.warning('Depozyt: brak dziennych statystyk eksportu — bez linii dziennej')
        return None
    data = {date.fromisoformat(day): kwh for day, kwh in stats.items()}
    cache.update(start=start, at=time.monotonic(), data=data)
    return data


def _issue_dates() -> Optional[dict]:
    """{numer faktury: data wystawienia} z listy dokumentów eBOK."""
    from . import invoice_feed
    from .ebok_client import _parse_date
    issued = {d.signature: _parse_date(d.issued_on)
              for d in invoice_feed.load_documents(EBOK_DOCUMENTS_PATH)}
    return {sig: day for sig, day in issued.items() if day} or None


def _deposit_sim_inputs(records: list, today: date, estimate=None) -> dict:
    """Wejścia symulacji Taurona dla deposit.calculate(). Każda część liczona osobno:
    błąd jednej daje None (i warning), reszta idzie dalej."""
    current_ym = today.strftime('%Y-%m')
    price_by_month: dict = {}
    current_accrual_est = issue_dates = daily_export = None

    try:
        price_by_month = _feedin_price_by_month(records, today, estimate)
        current = next((r for r in records if (r.year, r.month) == (today.year, today.month)), None)
        price = price_by_month.get(current_ym)
        if current is not None and current.exported_kwh is not None and price is not None:
            current_accrual_est = round(current.exported_kwh * price, 2)
    except Exception:
        logger.warning('Depozyt: szacunek bieżącego miesiąca nie powiódł się', exc_info=True)
        price_by_month = {f'{r.year}-{r.month:02d}': r.feedin_price_pln_kwh
                          for r in records if r.feedin_price_pln_kwh is not None}

    try:
        issue_dates = _issue_dates()
        if issue_dates is None:
            logger.warning('Depozyt: brak dat wystawienia z eBOK — przyjmuję koniec okresu + 10 dni')
    except Exception:
        logger.warning('Depozyt: daty wystawienia faktur z eBOK nieodczytane', exc_info=True)

    try:
        daily_export = _deposit_daily_export(today)
    except Exception:
        logger.warning('Depozyt: dzienny eksport z HA nie powiódł się', exc_info=True)

    return {'current_accrual_est': current_accrual_est, 'issue_dates': issue_dates,
            'daily_export': daily_export, 'price_by_month': price_by_month}


def _attach_invoice_forecast(deposit_result, records: list, module_now,
                             invoices: Optional[dict] = None) -> None:
    """Dokłada do `next_invoice` prognozę kwoty do zapłaty i faktury sprzed roku;
    błąd daje pola None."""
    next_invoice = deposit_result.next_invoice if deposit_result else None
    if not next_invoice:
        return
    fields = dict.fromkeys(('distribution_proj', 'fixed_proj', 'amount_due_proj',
                            'distribution_items', 'fixed_items'))
    try:
        from . import invoice_forecast
        basis = invoice_forecast.basis_record(records, next_invoice)
        fields.update(invoice_forecast.forecast_amount(next_invoice, basis, module_now()))
    except Exception:
        logger.exception('Prognoza faktury nie powiodła się')
    next_invoice.update(fields)
    if invoices is None:
        return
    next_invoice['year_ago'] = None
    try:
        from . import invoice_forecast
        next_invoice['year_ago'] = invoice_forecast.year_ago(
            invoices, next_invoice.get('billing_ym'), module_now().vat)
    except Exception:
        logger.exception('Faktury sprzed roku nie dały się zestawić')


_forecast_days_cache: dict = {}
_FORECAST_DAYS_TTL_S = 3600
_forecast_notify_lock = threading.Lock()


def _forecast_days(today: date) -> dict:
    """Godzinowy licznik po dniach, z cache na 1 h; po błędzie zostaje ostatni dobry."""
    from . import forecast_methods, live_reader

    cache = _forecast_days_cache
    if cache.get('day') == today and time.monotonic() - cache['at'] < _FORECAST_DAYS_TTL_S:
        return cache['data']
    hourly = live_reader.get_hourly_energy('2025-01-01T00:00:00+00:00')
    if not hourly:
        logger.warning('Prognoza faktury: brak godzinowych statystyk z HA')
        return cache.get('data') or {}
    cache.update(day=today, at=time.monotonic(), data=forecast_methods.daily_totals(hourly))
    return cache['data']


def _apply_forecast_method(deposit_result, invoices: dict, module_now, records: list,
                           today: date, recalculate) -> tuple:
    """(wynik depozytu z wybraną metodą prognozy, raport metod). Błąd zostawia dzisiejsze
    tempo i cenę z faktury."""
    try:
        from . import forecast_history, forecast_methods, invoice_forecast
        module = module_now()
        days = _forecast_days(today)
        _record_job('forecast_methods', bool(days), '' if days else 'brak godzinowych statystyk z HA')
        report = forecast_methods.evaluate(
            invoices, days, module, forecast_history.load_mode(FORECAST_HISTORY_PATH))
        next_invoice = deposit_result.next_invoice if deposit_result else None
        if not next_invoice:
            return deposit_result, report
        basis = invoice_forecast.basis_record(records, next_invoice)
        kwargs, meta = forecast_methods.overrides(
            next_invoice, today, report, days, invoices, module, basis,
            today_left=(24 - datetime.now().hour) / 24 if today == date.today() else 0.0)
        if kwargs:
            changed = recalculate(**kwargs)
            if not changed.next_invoice:
                return deposit_result, report
            deposit_result = changed
        deposit_result.next_invoice.update(meta)
        return deposit_result, report
    except Exception:
        logger.exception('Wybór metody prognozy nie powiódł się')
        _record_job('forecast_methods', False, 'wybór metody prognozy nie powiódł się')
        return deposit_result, None


def _update_forecast_history(deposit_result, invoices: dict, module_now,
                             issue_dates: Optional[dict], today: date,
                             methods: Optional[dict] = None) -> None:
    """Zapisuje dzisiejszą prognozę faktury i odświeża ocenę poprzednich. Miesiąc z wystawioną
    fakturą jest zamrożony."""
    try:
        from . import forecast_history, forecast_score, invoice_forecast, web
        vat = module_now().vat
        item = forecast_history.entry(
            deposit_result.next_invoice if deposit_result else None, today)
        if item and invoice_forecast.month_actual(invoices, item['billing_ym'], vat) is None:
            forecast_history.record(FORECAST_HISTORY_PATH, item)
        scored = forecast_score.score(
            forecast_history.load(FORECAST_HISTORY_PATH), invoices, vat, issue_dates)
        web.update_forecast_score({**scored, 'methods': methods})
        # przełącznik metody odpala odczyt równolegle z pętlą: sprawdzenie i wysyłka razem
        with _forecast_notify_lock:
            sent = forecast_history.notified(FORECAST_HISTORY_PATH)
            for ym, message in forecast_score.notifications(scored['months'], sent):
                # po błędzie wysyłki miesiąc zostaje na następny odczyt
                if _notify_ha('PV ROI Tracker — prognoza', message, target='kacper'):
                    forecast_history.mark_notified(FORECAST_HISTORY_PATH, ym)
        _record_job('forecast_score', True)
    except Exception:
        logger.exception('Zapis i ocena prognoz nie powiodły się')
        _record_job('forecast_score', False, 'zapis lub ocena prognoz faktury nie powiodły się')


def _run_forecast_backfill(module_now, today: date) -> None:
    """Jednorazowe odtworzenie prognoz przeszłych miesięcy. Błąd nie oznacza pracy jako
    zrobionej — następny start spróbuje znowu."""
    try:
        from . import forecast_backfill, forecast_history, historic_store, invoice_store, live_reader
        if forecast_history.backfill_version(FORECAST_HISTORY_PATH) == forecast_backfill.VERSION:
            return
        # od stycznia 2025: zapas przed pierwszym odtwarzanym miesiącem
        hourly = live_reader.get_hourly_energy('2025-01-01T00:00:00+00:00')
        if not hourly:
            logger.warning('Odtwarzanie prognoz: brak godzinowych statystyk — ponowię po restarcie')
            _record_job('forecast_backfill', False, 'brak godzinowych statystyk z HA')
            return
        entries, skipped, errors = forecast_backfill.reconstruct(
            historic_store.load(HISTORIC_PATH), invoice_store.load(INVOICE_PATH), hourly,
            module_now(), _issue_dates(), today)
        forecast_history.add_reconstructed(
            FORECAST_HISTORY_PATH, entries,
            None if errors else {'version': forecast_backfill.VERSION, 'skipped': skipped})
        logger.info('Odtwarzanie prognoz: %d wpisów, miesiące bez prognozy: %s, dni z błędem: %d',
                    len(entries), skipped or 'brak', errors)
        _record_job('forecast_backfill', not errors,
                    f'{errors} dni nie dało się policzyć' if errors else '')
    except Exception:
        logger.exception('Odtwarzanie prognoz nie powiodło się')
        _record_job('forecast_backfill', False, 'odtworzenie przeszłych prognoz nie powiodło się')


def _deposit_sensor_values(deposit_result, current_accrual_est: Optional[float]) -> dict:
    """Wartości `slug → stan` sensorów symulacji dla publish_roi(); brak prognozy → None."""
    next_invoice = (deposit_result.next_invoice if deposit_result else None) or {}
    return {'deposit_next_invoice_use': next_invoice.get('used'),
            'deposit_after_next_invoice': next_invoice.get('after'),
            'deposit_month_accrual_est': current_accrual_est,
            'next_invoice_amount': next_invoice.get('amount_due_proj')}


def _record_job(name: str, ok: bool, detail: str = '') -> None:
    from datetime import datetime as _dtt
    now = _dtt.now().isoformat(timespec='seconds')
    entry = _job_health.setdefault(name, {})
    entry['ok'] = ok
    entry['last_run'] = now
    entry['detail'] = detail
    if ok:
        entry['last_ok'] = now


def _health_snapshot() -> tuple[str, dict]:
    """Zwraca (stan, atrybuty). error: pętla poll padła; degraded: zadanie pomocnicze padło."""
    from . import live_reader
    solcast = live_reader.solcast_available()
    attrs: dict = {name: dict(data) for name, data in _job_health.items()}
    attrs['solcast_available'] = solcast

    if not _job_health.get('poll', {}).get('ok', True):
        state = 'error'
    elif (any(not d.get('ok', True) for d in _job_health.values())
          or solcast is False):
        state = 'degraded'
    else:
        state = 'ok'
    attrs['issues'] = sorted(
        [n for n, d in _job_health.items() if not d.get('ok', True)]
        + (['solcast'] if solcast is False else [])
    )
    return state, attrs


EBOK_DATE_FROM = date(2015, 1, 1)  # filtr eBOK po dacie wystawienia, zakres szeroki
MAX_NEW_PER_SYNC = 5  # bezpiecznik: więcej „brakujących” to raczej zmiana formatu sygnatur niż nowe faktury


def _ebok_newest(docs, n: int = 3) -> list:
    """n najnowszych dokumentów wg daty wystawienia (DD.MM.YYYY)."""
    return sorted(docs, key=lambda d: d.issued_on.split('.')[::-1])[-n:]


def _ebok_missing_documents(docs, known: set) -> tuple:
    """(missing, over_limit): dokumenty eBOK jeszcze nie zaimportowane i czy jest ich więcej
    niż MAX_NEW_PER_SYNC (wtedy sync niczego nie importuje, tylko zgłasza)."""
    from . import ebok_client as _ec
    missing = [d for d in docs if not _ec.is_known(d.signature, known)]
    return missing, len(missing) > MAX_NEW_PER_SYNC


def _ebok_missing_summary(missing) -> list:
    """Zamaskowana lista brakujących dokumentów do logu i diagnostyki sync (bez prawdziwych numerów)."""
    out = []
    for d in missing:
        parts = (d.issued_on or '').split('.')
        month = f'{parts[2]}-{parts[1]}' if len(parts) == 3 else ''
        out.append({'month': month, 'sig': re.sub(r'\d+', '<n>', d.signature), 'name': d.doc_name,
                    'source': 'do_zapłaty' if d.status == 'Do zapłaty' else 'archiwum'})
    return out


def _payments_window_start(today: date) -> date:
    """Początek okna wpłat: 13 miesięcy wstecz (dzień przycięty do długości miesiąca)."""
    from dateutil.relativedelta import relativedelta
    return today - relativedelta(months=13)


def _refresh_payments(client, docs, today: date) -> bool:
    """Wpłaty z eBOK (ta sama sesja) → rozliczenie z dokumentami i fakturami → `_payments` w stanie
    płatności + push przy nowej rozbieżności. Błąd odczytu nie psuje joba (poza blokadą logowania). True = odczyt się udał."""
    from . import ebok_client as _ec, invoice_store
    from . import payment_reminders as _pr
    try:
        payments = client.list_payments(max(EBOK_DATE_FROM, _payments_window_start(today)), today)
        result = _pr.reconcile_payments(docs, payments, invoice_store.load(INVOICE_PATH).values())
        for msg in _pr.apply_reconciliation(EBOK_PAYMENT_STATE_PATH, result, today):
            _notify_ha('PV ROI Tracker — wpłaty', msg, target='kacper')
        return True
    except _ec.EbokLoginBlocked:
        raise
    except Exception:
        logger.exception('eBOK: odczyt wpłat nie powiódł się')
        _record_job('ebok_payment', False, 'odczyt wpłat nie powiódł się')
        return False


def _payment_status_payload(today: date) -> dict:
    from . import payment_reminders as _pr
    state = _pr.load_payment_state(EBOK_PAYMENT_STATE_PATH)
    block = state.get('_payments') or {}
    return {'active': _pr.select_active_payment(state, today),
            'last_payment': block.get('last_payment'),
            'mismatches': block.get('mismatches') or []}


def _load_ebok_state() -> dict:
    import json
    if not EBOK_STATE_PATH.exists():
        return {}
    try:
        return json.loads(EBOK_STATE_PATH.read_text())
    except Exception:
        return {}


def _save_ebok_state(state: dict) -> None:
    import json
    EBOK_STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False))


def _backup_data() -> None:
    import shutil
    try:
        BACKUP_SHARE.mkdir(parents=True, exist_ok=True)
        for src in [HISTORIC_PATH, RCEM_HISTORY_PATH, RCEM_CORRECTIONS_PATH,
                    INVOICE_PATH, INVOICE_LAYOUTS_PATH, RCE_HOURLY_CACHE_PATH,
                    TARIFF_CONFIG_PATH, TARIFF_OVERRIDES_PATH, BATTERY_CONFIG_PATH, BATTERY_HOURS_PATH,
                    TARIFF_SIM_PATH, TARIFF_SETTINGS_PATH, TARIFF_PRICE_CACHE_PATH,
                    TARIFF_GUARD_PATH, EBOK_STATE_PATH, FORECAST_HISTORY_PATH]:
            if src.exists():
                shutil.copy2(src, BACKUP_SHARE / src.name)
        logger.info('Data backed up to %s', BACKUP_SHARE)
        _record_job('backup', True)
    except Exception:
        logger.exception('Backup failed')
        _record_job('backup', False, 'backup do /share nie powiódł się')


_INVOICE_FEED_LOCK = threading.Lock()


def _export_invoice_feed(docs=None, client=None, download: bool = False) -> None:
    """Eksport faktur Tauron do /share (invoice_feed). Bez `docs` bierze ostatni snapshot listy
    eBOK, z `docs` go zapisuje; `download` pozwala `client`-owi dociągnąć brakujące PDF-y.
    Rzuca tylko EbokLoginBlocked (po zapisaniu feedu)."""
    from . import ebok_client as _ec, invoice_feed, invoice_store, payment_reminders as _pr
    blocked = None
    try:
        if docs is not None and getattr(client, 'last_unpaid_error', None):
            docs = invoice_feed.merge_partial(docs, invoice_feed.load_documents(EBOK_DOCUMENTS_PATH))
        counts = {}
        if docs and download:
            try:
                counts = invoice_feed.download_missing(
                    docs, invoice_store.load(INVOICE_PATH).values(), INVOICE_FEED_DIR,
                    lambda doc: client.download_pdf_any_mode(doc.pdf_url))
            except _ec.EbokLoginBlocked as exc:
                blocked = exc
        # Wejścia czytane pod lockiem: wolniejszy eksport nie nadpisze nowszego starymi danymi.
        with _INVOICE_FEED_LOCK:
            if docs is None:
                docs = invoice_feed.load_documents(EBOK_DOCUMENTS_PATH)
                if not docs and EBOK_DOCUMENTS_PATH.exists():
                    _record_job('invoice_feed', False, 'nieczytelny snapshot listy eBOK')
            else:
                invoice_feed.save_documents(docs, EBOK_DOCUMENTS_PATH)
            if docs:
                counts.update(invoice_feed.export(
                    docs, invoice_store.load(INVOICE_PATH).values(),
                    _pr.load_payment_state(EBOK_PAYMENT_STATE_PATH), INVOICE_FEED_DIR))
                detail = ', '.join(f'{name}={value}' for name, value in counts.items())
                logger.info('Eksport faktur: %s', detail)
                failed = counts.get('pdf_failed') and not counts.get('pdf_downloaded')
                _record_job('invoice_feed', not (blocked or failed or counts['pdf_copy_failed']),
                            detail)
    except Exception:
        logger.exception('Eksport faktur do %s nie powiódł się', INVOICE_FEED_DIR)
        _record_job('invoice_feed', False, 'eksport faktur do /share nie powiódł się')
    if blocked:
        raise blocked


def main() -> None:
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger

    from . import concat, historic_store, live_reader, rcem_scraper, roi, cpi_fetcher, balance
    from . import invoice_store, invoice_layouts, invoice_parser
    from .month_close import close_month
    from .publisher import MQTTPublisher
    from . import __version__

    try:  # jednorazowo, PRZED startem serwera (store bez blokad); kopia .pre-dedupe przed zmianą
        invoice_store.dedupe_corrections(INVOICE_PATH)
    except Exception:
        logger.exception('Migracja dedupe_corrections nie powiodła się — dane bez zmian')

    from . import web as _web
    _web.start_server(port=8099)

    pub = MQTTPublisher(MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASSWORD, version=__version__)
    pub.connect()

    cpi_fetcher.bootstrap()

    def _rcem_override(month_str: str, price: float) -> None:
        history = rcem_scraper._load_history(RCEM_HISTORY_PATH)
        history[month_str] = price
        rcem_scraper._save_history(history, RCEM_HISTORY_PATH)
        year, mon = int(month_str[:4]), int(month_str[5:])
        historic_store.backfill_rcem(year, mon, price, HISTORIC_PATH)
        logger.info('RCEm override: %s = %.4f PLN/kWh', month_str, price)
        poll_and_publish()

    _web.set_rcem_override_callback(_rcem_override)

    def _historic_patch(year: int, month: int, field: str, value: float) -> bool:
        ok = historic_store.patch_month_field(year, month, field, value, HISTORIC_PATH)
        if ok:
            poll_and_publish()
        return ok

    _web.set_historic_patch_callback(_historic_patch)

    def _reread_month(year: int, month: int, keep_manual: bool = False):
        """Backfill miesiąca ze statystyk HA, nadpisz historic.json, przelicz ROI."""
        rcem_price = rcem_scraper._load_history(RCEM_HISTORY_PATH).get(f'{year}-{month:02d}')
        peak_gross, offpeak_gross = _tariff_rates_for(date(year, month, 28))
        record = live_reader.read_month_from_statistics(
            year, month, rcem_price=rcem_price,
            peak_gross=peak_gross, offpeak_gross=offpeak_gross,
            zone_prices=_zone_prices_for(date(year, month, 28)),
            price_at=_sc_price_at())
        if record is None:
            return None
        historic_store.replace_month(record, HISTORIC_PATH, keep_manual=keep_manual)
        poll_and_publish()
        return record

    _web.set_reread_month_callback(_reread_month)

    def _set_forecast_method(mode: str) -> None:
        from . import forecast_history
        forecast_history.set_mode(FORECAST_HISTORY_PATH, mode)
        poll_and_publish()

    _web.set_forecast_method_callback(_set_forecast_method)

    def _scan_and_heal_all_months() -> tuple[list, list]:
        """Przeleć każdy miesiąc od pierwszego z danymi do poprzedniego
        miesiąca kalendarzowego (nie tylko previous_month(today) jak dawne
        healery) i napraw każdy z brakiem danych LUB niespójnym bilansem
        energii (_heal_month_if_needed / balance.py) przez ponowny odczyt z
        lifetime liczników HA.

        Wyjątek: miesiąc rozliczony fakturą (_reconciled_months()) z powodem
        'balance_breach' NIE jest naprawiany — faktura jest ostateczna
        (patrz rebase.py i docs/BLUEPRINT.md, sekcja 0.35.2), a ten healer
        działa automatycznie na każdym starcie/weryfikacji, więc bez tego
        wyjątku cyklicznie nadpisywałby produced_kwh/battery_*/specific_yield
        rozliczonych miesięcy przy każdym restarcie. 'no_data' wciąż jest
        naprawiane nawet dla rozliczonych miesięcy — pusty wiersz nie ma nic
        finalnego do stracenia, a reconcile_pending_invoices() i tak od razu
        po tym healerze ponownie nakłada rozliczone pola na ten sam starcie.

        Zwraca (healed, skipped) — listy napisów 'YYYY-MM'; obie puste, jeśli
        nic nie wymagało naprawy."""
        records = historic_store.load(HISTORIC_PATH)
        records_by_key = {(r.year, r.month): r for r in records}
        reconciled = _reconciled_months()
        healed = []
        skipped = []
        for y, m in _months_since_commissioning(records, date.today()):
            reason = _heal_month_if_needed(records_by_key, y, m)
            action = _heal_action(reason, (y, m) in reconciled)
            if action == 'ok':
                continue
            if action == 'skip_reconciled':
                _code, detail = reason
                logger.warning(
                    '%d-%02d rozliczony fakturą i niespójny bilans (%s) — '
                    'POMIJAM naprawę, faktura jest ostateczna', y, m, detail)
                skipped.append(f'{y}-{m:02d}')
                continue
            _code, detail = reason
            logger.warning('%d-%02d wymaga naprawy (%s) — odtwarzam ze statystyk HA', y, m, detail)
            record = _reread_month(y, m, keep_manual=True)
            if record is None:
                logger.error('Nie udało się naprawić %d-%02d — brak danych LTS dla tego miesiąca', y, m)
            else:
                healed.append(f'{y}-{m:02d}')
        return healed, skipped

    def _reconciled_months() -> set:
        """(year, month) miesięcy rozliczonych fakturą — cały rekord dla
        tych miesięcy jest zamrożony przy rebase (faktura jest zawsze
        ostateczna, nawet jeśli produced_kwh/battery_* nieznacznie różni się
        od świeżego odczytu licznika)."""
        out = set()
        for rec in invoice_store.load(INVOICE_PATH).values():
            if rec.get('reconciled', False) and rec.get('doc_type', 'rozliczeniowa') == 'rozliczeniowa':
                y, m = rec.get('year'), rec.get('month')
                if y is not None and m is not None:
                    out.add((y, m))
        return out

    def _rebase_fetch_month(y: int, m: int):
        return live_reader.read_month_from_statistics(y, m, price_at=_sc_price_at())

    def _simulate_rebase() -> dict:
        from . import rebase as _rebase
        records = historic_store.load(HISTORIC_PATH)
        return _rebase.simulate(
            records, reconciled_months=_reconciled_months(),
            fetch_month=_rebase_fetch_month,
            roi_kwargs=roi_kwargs())

    _web.set_simulate_rebase_callback(_simulate_rebase)

    def _apply_rebase() -> dict:
        from . import rebase as _rebase
        report = _rebase.apply(
            path=HISTORIC_PATH, reconciled_months=_reconciled_months(),
            fetch_month=_rebase_fetch_month,
            roi_kwargs=roi_kwargs())
        poll_and_publish()
        return report

    _web.set_apply_rebase_callback(_apply_rebase)

    def _simulate_sc_reprice() -> dict:
        from . import sc_reprice as _scr
        records = historic_store.load(HISTORIC_PATH)
        return _scr.simulate(records, reconciled_months=_reconciled_months(),
                             price_at=_sc_price_at(), roi_kwargs=roi_kwargs())

    _web.set_simulate_sc_reprice_callback(_simulate_sc_reprice)

    def _apply_sc_reprice() -> dict:
        from . import sc_reprice as _scr
        report = _scr.apply(path=HISTORIC_PATH, reconciled_months=_reconciled_months(),
                            price_at=_sc_price_at(), roi_kwargs=roi_kwargs())
        poll_and_publish()
        return report

    _web.set_apply_sc_reprice_callback(_apply_sc_reprice)

    # Inject learned layouts into the parser at startup
    invoice_parser.set_layouts_provider(
        lambda fk: invoice_layouts.learned_for(fk, INVOICE_LAYOUTS_PATH)
    )

    def _zone_tariff_for(day: date):
        try:
            return _tariff_module_now().tariff_on(day)
        except (LookupError, ValueError):
            logger.warning('zone tariff lookup failed for %s — faktura nie zostanie zneutralizowana',
                           day, exc_info=True)
            return None

    invoice_parser.set_zone_tariff_provider(_zone_tariff_for)

    def _reconcile_month(month_key: str) -> bool:
        """Rekonsyliuje historic z danych miesiąca (części faktur); przy sukcesie oznacza miesiąc."""
        stored = invoice_store.load(INVOICE_PATH)
        if month_key not in stored:
            return False
        reconciled = historic_store.reconcile_invoice(invoice_store.month_data(stored, month_key), HISTORIC_PATH)
        if reconciled:
            invoice_store.mark_reconciled(month_key, INVOICE_PATH, clear_training=False)
        return reconciled

    def _invoice_reconcile(parsed_list: list, raw_texts: dict = None,
                           pdf_bytes_map: dict = None) -> None:
        for data in parsed_list:
            filename = getattr(data, '_filename', '')
            doc_type = getattr(data, 'doc_type', 'rozliczeniowa')
            raw_text = (raw_texts or {}).get(filename, '') if data.warnings else None
            pdf_bytes = (pdf_bytes_map or {}).get(filename)
            if doc_type in ('korekta', 'nota'):
                # Corrections/notas are stored but do NOT reconcile historic records.
                # deposit.calculate() sees the corrected values via effective_by_month().
                invoice_store.upsert(data, filename=filename, reconciled=False,
                                     raw_text=raw_text, pdf_bytes=pdf_bytes,
                                     path=INVOICE_PATH)
                logger.info('Correction %s %d-%02d stored (doc_type=%s)',
                            data.invoice_number or '', data.year, data.month, doc_type)
            else:
                snap = historic_store.snapshot_month(data.year, data.month, HISTORIC_PATH)
                invoice_store.upsert(data, filename=filename, reconciled=False,
                                     pre_reconcile=snap, raw_text=raw_text, pdf_bytes=pdf_bytes,
                                     path=INVOICE_PATH)
                # Miesiąc rozliczony dwiema fakturami (zmiana taryfy) rekonsyliuje sumą kWh.
                month_key = f'{data.year}-{data.month:02d}'
                reconciled = _reconcile_month(month_key)
                logger.info('Invoice %d-%02d ingested (reconciled=%s)',
                            data.year, data.month, reconciled)
        poll_and_publish()
        _export_invoice_feed()

    _web.set_invoice_reconcile_callback(_invoice_reconcile)

    def _invoice_remove(key: str) -> dict:
        """Remove an invoice and revert its historic.json snapshot if present."""
        record = invoice_store.remove(key, INVOICE_PATH)
        month_key = key[:7]
        if record and not any(t in key for t in ('~kor~', '~nota~')) and not key.startswith('unparsed-'):
            # Miesiąc rozliczony dwiema fakturami: po usunięciu jednej druga zostaje, więc historic
            # liczymy z niej (nie cofamy do stanu sprzed rekonsyliacji); snapshot tylko gdy nic nie zostało.
            invoice_store.promote_part(month_key, INVOICE_PATH)
            stored = invoice_store.load(INVOICE_PATH)
            if month_key in stored:
                remaining = invoice_store.month_data(stored, month_key)
                if _reconcile_month(month_key):
                    record = {**record, 'pre_reconcile': None}
                elif invoice_store.period_covers_month(remaining.billing_period_raw,
                                                       remaining.year, remaining.month):
                    # Reszta pełna, ale rekonsyliacja nic nie zmieniła (brak wiersza historic) — snapshot byłby nieaktualny.
                    logger.warning('Invoice remove %s: rekonsyliacja %s nie zastosowana mimo pełnego okresu — bez przywracania snapshotu',
                                   key, month_key)
                    record = {**record, 'pre_reconcile': None}
                else:
                    # Pozostała część niepełna (guard) — sumy z usuniętej faktury wracają do stanu sprzed niej.
                    logger.warning('Invoice remove %s: pozostała część miesiąca %s niepełna — przywracam historic z snapshotu',
                                   key, month_key)
        if record and record.get('pre_reconcile') and record.get('year') and record.get('month'):
            historic_store.restore_month(record['year'], record['month'],
                                         record['pre_reconcile'], HISTORIC_PATH)
        poll_and_publish()
        _export_invoice_feed()
        return record or {}

    _web.set_invoice_remove_callback(_invoice_remove)

    def _invoice_train(key: str, year: int, month: int, fields: dict,
                       raw_text: str, filename: str) -> dict:
        """Train on a corrected invoice: derive layout patterns + reconcile."""
        from .invoice_parser import InvoiceData
        # Derive and store layout patterns from corrected field values
        learn_result = invoice_layouts.derive_and_store_patterns(
            raw_text, fields, INVOICE_LAYOUTS_PATH)
        learned_fields = [k for k, v in learn_result.items() if v]

        # Build InvoiceData from the corrected fields
        inv_fields = {f: fields.get(f) for f in InvoiceData.__dataclass_fields__}
        inv_fields['year'] = year
        inv_fields['month'] = month
        # Ensure required fields have defaults
        inv_fields.setdefault('warnings', [])
        inv_fields.setdefault('doc_type', 'rozliczeniowa')
        try:
            data = InvoiceData(**inv_fields)  # type: ignore[arg-type]
        except Exception as exc:
            logger.exception('Train: failed to construct InvoiceData')
            return {'ok': False, 'error': str(exc)}
        invoice_parser.apply_zone_tariff(data)

        snap = historic_store.snapshot_month(year, month, HISTORIC_PATH)
        invoice_store.upsert(data, filename=filename, reconciled=False,
                              pre_reconcile=snap, path=INVOICE_PATH)
        # Rekonsyliacja z danych miesiąca (jak _invoice_reconcile): miesiąc z częściami nie bierze sum jednej faktury.
        month_key = f'{year}-{month:02d}'
        # Korekta/nota nie rekonsyliuje historic (jak ingest) — nie ma też klucza bazowego YYYY-MM.
        reconciled = (_reconcile_month(month_key)
                      if getattr(data, 'doc_type', 'rozliczeniowa') == 'rozliczeniowa' else False)
        # Remove the stub if it was one
        if key.startswith('unparsed-'):
            invoice_store.remove(key, INVOICE_PATH)
        invoice_layouts.record_example({
            'invoice_number': fields.get('invoice_number'),
            'source_filename': filename,
            'learned_fields': learned_fields,
        }, INVOICE_LAYOUTS_PATH)
        logger.info('Trained invoice %d-%02d; learned fields: %s', year, month, learned_fields)

        # Auto-retry all remaining stubs with the newly learned patterns.
        # Stubs whose raw text now parses successfully are promoted to full invoices.
        auto_promoted = _retry_stubs()

        poll_and_publish()
        _export_invoice_feed()
        return {'ok': True, 'learned_fields': learned_fields, 'reconciled': reconciled,
                'auto_promoted': auto_promoted}

    def _retry_stubs() -> list:
        """Re-parse all stubs using current (possibly just-updated) learned patterns.
        Stubs that now parse successfully are reconciled and promoted automatically."""
        from .invoice_parser import _parse_text, InvoiceParseError
        promoted = []
        all_inv = invoice_store.load(INVOICE_PATH)
        for stub_key, stub in list(all_inv.items()):
            if not stub.get('needs_training'):
                continue
            raw_text = stub.get('raw_text', '')
            if not raw_text:
                continue
            try:
                from .invoice_parser import _parse_text
                data = _parse_text(raw_text)
                data._filename = stub.get('filename', '')  # type: ignore[attr-defined]
                snap = historic_store.snapshot_month(data.year, data.month, HISTORIC_PATH)
                reconciled = historic_store.reconcile_invoice(data, HISTORIC_PATH)
                invoice_store.promote_stub(stub_key, data, filename=stub.get('filename', ''),
                                           reconciled=reconciled, pre_reconcile=snap,
                                           raw_text=raw_text, path=INVOICE_PATH)
                promoted.append(f'{data.year}-{data.month:02d}')
                logger.info('Auto-promoted stub %s → %d-%02d', stub_key, data.year, data.month)
            except InvoiceParseError:
                pass  # still needs training
            except Exception:
                logger.exception('Auto-retry of stub %s failed', stub_key)
        return promoted

    _web.set_invoice_train_callback(_invoice_train)
    _web.set_invoice_path(INVOICE_PATH)
    _web.set_layouts_path(INVOICE_LAYOUTS_PATH)

    # ── eBOK TAURON auto-import (docs/ROADMAP_EBOK_IMPORT.md) ──────────────────
    # Świeży klient (= świeże logowanie) na każdy job: Tauron wygasza sesję po
    # swojej stronie, a klient trzymany przez cały proces po dobie dostawał
    # stronę logowania zamiast listy punktów (incydent 2026-10-01). Joby lecą
    # ≤2×/dobę, logowanie jest tanie (spike Etapu 1).
    def _ebok_run(job: str, what: str, failed: str, body) -> dict:
        """Wspólny szkielet jobów eBOK: konfiguracja, blokada 24h, logowanie + wybór
        płatnika, lista dokumentów (JSON API), potem body(client, docs, state, date_from,
        date_to) -> dict. Nigdy nie rzuca — błędy trafiają do wyniku, health (`job`)
        i pusha (`what`/`failed` to tekst komunikatu)."""
        import requests as _requests
        from . import ebok_client as _ec
        from datetime import date as _date, datetime as _dt, timedelta as _td

        if not EBOK_USERNAME or not EBOK_PASSWORD:
            return {'ok': False, 'error': 'eBOK nie skonfigurowany (brak ebok_username/ebok_password)'}

        state = _load_ebok_state()
        blocked_until = state.get('blocked_until')
        if blocked_until and _dt.now().isoformat() < blocked_until:
            _record_job(job, False, f'eBOK zablokowane do {blocked_until}')
            return {'ok': False, 'blocked': True, 'blocked_until': blocked_until}

        client = _ec.EbokClient(EBOK_USERNAME, EBOK_PASSWORD)
        try:
            client.login()
            client.select_payer(EBOK_PAYER_ID)

            date_from = EBOK_DATE_FROM
            date_to = _date.today()
            docs = client.list_documents(date_from, date_to)
            result = body(client, docs, state, date_from, date_to)
            # PDF-y dociąga tylko synchronizacja; dzienny check płatności zostaje lekki.
            _export_invoice_feed(docs, client, download=job == 'ebok')
            return result

        except _ec.EbokLoginBlocked as exc:
            blocked_until = (_dt.now() + _td(hours=24)).isoformat()
            state['blocked_until'] = blocked_until
            _save_ebok_state(state)
            _record_job(job, False, 'zablokowane logowanie')
            _notify_ha('PV ROI Tracker — eBOK',
                       f'Tauron zablokował logowania do eBOK ({exc}). Wstrzymuję próby do jutra.',
                       target='kacper')
            return {'ok': False, 'blocked': True, 'error': str(exc)}
        except _ec.EbokError as exc:
            _record_job(job, False, str(exc))
            _notify_ha('PV ROI Tracker — eBOK', f'{failed}: {exc}', target='kacper')
            return {'ok': False, 'error': str(exc)}
        except _requests.exceptions.ConnectionError as exc:
            logger.warning('%s — zerwane połączenie z eBOK: %s', what, exc, exc_info=True)
            _record_job(job, False, f'zerwane połączenie z eBOK: {exc}')
            _notify_ha('PV ROI Tracker — eBOK',
                       f'{what}: eBOK chwilowo niedostępny (zerwane połączenie) — '
                       'spróbuję przy następnym jobie.', target='kacper')
            return {'ok': False, 'error': str(exc)}
        except Exception as exc:
            logger.exception('%s — nieoczekiwany błąd', what)
            _record_job(job, False, str(exc))
            _notify_ha('PV ROI Tracker — eBOK', f'{what} — nieoczekiwany błąd: {exc}',
                       target='kacper')
            return {'ok': False, 'error': str(exc)}

    def ebok_sync() -> dict:
        """One eBOK sync: list the full invoice history, download+ingest only the
        documents not already present (dedup by invoice_number), push on problems.
        Returns a JSON-able summary; never raises (errors are captured in the result)."""
        from datetime import datetime as _dt

        def refresh_payment_bar(docs, settle_all: bool = False) -> None:
            """Stan płatności/pasek ze świeżej listy dokumentów — bez dodatkowego logowania do eBOK."""
            from . import payment_reminders as _pr
            from datetime import date as _date
            try:
                _send_payment_notes(_pr.apply_refresh(docs, EBOK_PAYMENT_STATE_PATH, _date.today(), settle_all))
            except Exception:
                logger.exception('eBOK: odświeżenie stanu płatności po synchronizacji nie powiodło się')
                _record_job('ebok_payment', False, 'odświeżenie po synchronizacji nie powiodło się')

        def body(client, docs, state, date_from, date_to) -> dict:
            from . import ebok_client as _ec
            existing = invoice_store.load(INVOICE_PATH)
            known_numbers = _ec.known_signatures(existing.values())
            if not docs and known_numbers:
                # Status OK z pustą listą przy znanej historii = zły checksum/płatnik, nie „brak nowych”
                raise _ec.EbokLayoutChanged('Lista dokumentów jest pusta mimo zaimportowanych faktur')
            missing, over_limit = _ebok_missing_documents(docs, known_numbers)
            missing_summary = _ebok_missing_summary(missing)
            unpaid_failed = bool(getattr(client, 'last_unpaid_error', None))
            diag = {'total': len(docs), 'latest': [d.signature for d in _ebok_newest(docs)],
                    'missing': missing_summary, 'unpaid_failed': unpaid_failed}
            logger.info('eBOK: %d dok., brakujących %d: %s', len(docs), len(missing), missing_summary)
            if unpaid_failed:
                logger.warning('eBOK: lista faktur do zapłaty niedostępna (%s) — wynik może być niepełny',
                               client.last_unpaid_error)

            refresh_payment_bar(docs, bool(getattr(client, 'unpaid_list_empty', False)))
            from datetime import date as _date
            _refresh_payments(client, docs, _date.today())
            if over_limit:
                signatures = sorted(d.signature for d in missing)
                _record_job('ebok', False, f'{len(signatures)} brakujących dokumentów — import wstrzymany')
                _notify_ha('PV ROI Tracker — eBOK',
                           f'eBOK: {len(signatures)} dokumentów do importu (limit {MAX_NEW_PER_SYNC}), '
                           f'nic nie zaimportowano: {", ".join(signatures)}', target='kacper')
                return {'ok': False, 'imported': [], 'over_limit': signatures,
                        'error': f'zbyt wiele brakujących dokumentów ({len(signatures)})', **diag}
            if not missing:
                state['last_sync'] = _dt.now().isoformat()
                state.pop('blocked_until', None)
                _save_ebok_state(state)
                _record_job('ebok', True, 'brak nowych dokumentów' + (' (lista do zapłaty niedostępna)' if unpaid_failed else ''))
                return {'ok': True, 'imported': [], 'skipped_existing': len(docs), 'errors': [], **diag}

            files = []
            not_found = []
            for doc in sorted(missing, key=lambda d: d.signature):
                if not doc.pdf_url:
                    not_found.append(doc.signature)
                    continue
                try:
                    fetch = client.download_pdf_any_mode if doc.status == 'Do zapłaty' else client.download_pdf
                    pdf_bytes = fetch(doc.pdf_url)
                    files.append((f'ebok_{doc.signature.replace("/", "-")}.pdf', pdf_bytes))
                except Exception:
                    logger.exception('eBOK: pobranie PDF %s nie powiodło się', doc.signature)
                    not_found.append(doc.signature)

            from .invoice_ingest import ingest_pdfs
            ingested = ingest_pdfs(files, INVOICE_PATH)
            if ingested['parsed_list']:
                _invoice_reconcile(ingested['parsed_list'], ingested['raw_texts'],
                                   ingested['pdf_bytes_map'])

            imported = [r['month'] for r in ingested['results'] if r.get('ok')]
            needs_training = [r['filename'] for r in ingested['results'] if r.get('needs_training')]
            errors = [r for r in ingested['results'] if not r.get('ok') and not r.get('needs_training')]

            state['last_sync'] = _dt.now().isoformat()
            state.pop('blocked_until', None)
            _save_ebok_state(state)

            problem = bool(needs_training or errors or not_found)
            _record_job('ebok', not problem,
                        f'zaimportowano {len(imported)}, problem: {problem}' if problem
                        else f'zaimportowano {len(imported)}')
            if problem:
                lines = [f'eBOK — zaimportowano {len(imported)} nowych dokumentów, ale:']
                if needs_training:
                    lines.append(f'wymaga treningu: {", ".join(needs_training)}')
                if errors:
                    lines.append(f'błędy parsera: {len(errors)}')
                if not_found:
                    lines.append(f'nie pobrano PDF: {", ".join(not_found)}')
                _notify_ha('PV ROI Tracker — eBOK', ' '.join(lines), target='kacper')

            return {'ok': True, 'imported': imported, 'needs_training': needs_training,
                    'errors': errors, 'not_found': not_found, **diag}

        return _ebok_run('ebok', 'Synchronizacja eBOK',
                         'Synchronizacja eBOK nie powiodła się', body)

    def ebok_job() -> None:
        ebok_sync()

    def ebok_payment_check() -> dict:
        """Lekki, codzienny check: sama lista dokumentów (bez PDF), termin płatności/status
        dla niezapłaconych faktur, przypomnienie dzień przed terminem i w dniu
        terminu (docs/ROADMAP_EBOK_PAYMENT_STATUS.md Etap 2). Nigdy nie rzuca —
        błędy trafiają do wyniku i health, tak jak ebok_sync()."""
        from . import payment_reminders as _pr
        from . import tariff_history as _th
        from datetime import date as _date

        def body(client, docs, state, date_from, date_to) -> dict:
            from datetime import datetime as _dt
            from . import ebok_client as _ec
            notifications = _pr.apply_refresh(docs, EBOK_PAYMENT_STATE_PATH, _date.today(),
                                              bool(getattr(client, 'unpaid_list_empty', False)))
            sent = _send_payment_notes(notifications)
            payments_ok = _refresh_payments(client, docs, _date.today())

            # Taryfa z portalu → stan umowy + historia taryf (błąd odczytu nie psuje joba).
            tariff_note = ''
            try:
                contract = client.read_contract()
                state['contract'] = {**contract, 'checked_at': _dt.now().isoformat()}
                _save_ebok_state(state)
                periods, corrupt = _th.load_status(TARIFF_PERIODS_PATH)
                change = None
                if corrupt:
                    # Nie nadpisujemy uszkodzonej historii — kopia `.corrupt` zostaje do ręcznej naprawy.
                    logger.error('eBOK: %s uszkodzony — historia taryf nie zmieniona', TARIFF_PERIODS_PATH)
                    tariff_note = '; uszkodzony tariff_periods.json — historia taryf nietknięta'
                else:
                    periods, change = _th.record_detection(periods,
                                                           _th.normalize(contract.get('taryfa')),
                                                           _date.today())
                    _th.save(periods, TARIFF_PERIODS_PATH)
                if contract.get('taryfa') and _th.normalize(contract['taryfa']) is None:
                    logger.warning('eBOK: taryfa z portalu spoza katalogu (%s) — baza porównań bez zmian',
                                   contract['taryfa'])
                if change:
                    _notify_ha('PV ROI Tracker — taryfa',
                               f'Wykryto zmianę taryfy: {change[0]} → {change[1]}. '
                               'Porównania w add-onie przejdą na nową bazę.',
                               target='kacper')
                    _threading.Thread(target=tariff_sim_job, daemon=True, name='tariff-sim-change').start()
            except _ec.EbokLoginBlocked:
                raise  # blokada konta musi dojść do _ebok_run (blocked_until), nie być połknięta
            except Exception:
                logger.exception('eBOK: odczyt taryfy z umowy nie powiódł się')

            payments_note = '' if payments_ok else '; odczyt wpłat nie powiódł się'
            _record_job('ebok_payment', payments_ok,
                        f'wysłano {sent} przypomnień{payments_note}{tariff_note}')
            return {'ok': True, 'sent': sent}

        return _ebok_run('ebok_payment', 'Sprawdzenie terminu płatności',
                         'Sprawdzenie terminu płatności nie powiodło się', body)

    def ebok_payment_check_job() -> None:
        ebok_payment_check()

    def ebok_diag() -> dict:
        """Tylko odczyt: stan listy dokumentów eBOK i co zaimportowałby sync. Nie importuje
        niczego, nie wysyła pushy, nie dotyka health. Płatnik i e-mail są maskowane."""
        from . import ebok_client as _ec
        from datetime import date as _date
        client = _ec.EbokClient(EBOK_USERNAME, EBOK_PASSWORD)

        def mask(text: str) -> str:
            return _ec._mask(text, EBOK_PAYER_ID)

        try:
            client.login()
            client.select_payer(EBOK_PAYER_ID)
            docs = client.list_documents(EBOK_DATE_FROM, _date.today())
            known = _ec.known_signatures(invoice_store.load(INVOICE_PATH).values())
            try:
                page = client.probe_invoices_page(
                    known | {_ec.normalize_signature(d.signature) for d in docs})
                probe = {k: ([mask(x) for x in v] if isinstance(v, list) else v)
                         for k, v in page.items()}
                probe['item_skeleton'] = mask(probe.get('item_skeleton') or '')
            except Exception as exc:
                logger.warning('eBOK diag: sonda strony Faktury nie powiodła się (%s)', type(exc).__name__)
                probe = {'error': mask(f'{type(exc).__name__}: {exc}')}
            try:
                list_probe = client.probe_invoice_list()
                shape = list_probe.get('shape') or {}
                if shape.get('skeleton'):
                    shape['skeleton'] = mask(shape['skeleton'])
                result_html = ((shape.get('tree') or {}).get('ResultHtml') or {})
                for holder in (result_html, result_html.get('dl_blocks') or {}, result_html.get('item_blocks') or {},
                               result_html.get('details_blocks') or {}):
                    for field in ('html', 'skeleton', 'charge_row_skeleton'):
                        if isinstance(holder.get(field), str):
                            holder[field] = mask(holder[field])
                hints = list_probe.get('source_hints') or {}
                if isinstance(hints.get('result_html_code'), list):
                    hints['result_html_code'] = [mask(c) for c in hints['result_html_code']]
                for tok_field in ('page_tokens', 'result_html_tokens'):
                    hints[tok_field] = [{**t, 'where': mask(t.get('where', ''))} for t in hints.get(tok_field) or []]
                hints['view_model'] = {mask(k): mask(v) for k, v in (hints.get('view_model') or {}).items()}
                req = list_probe.get('request') or {}
                for field in ('view_model_context', 'medium_type_context', 'medium_type'):
                    if req.get(field):
                        req[field] = mask(req[field])
            except Exception as exc:
                logger.warning('eBOK diag: sonda listy faktur nie powiodła się (%s)', type(exc).__name__)
                list_probe = {'error': mask(f'{type(exc).__name__}: {exc}')}
            return {'ok': True, 'total': len(docs), 'invoices_page': probe, 'invoice_list': list_probe,
                    'statuses': sorted({d.status for d in docs}),
                    'newest': [mask(f'{d.issued_on} {d.signature} | {d.status}')
                               for d in _ebok_newest(docs)],
                    'unknown': [mask(f'{d.issued_on} {d.signature} | {d.doc_name}')
                                for d in docs if not _ec.is_known(d.signature, known)]}
        except Exception as exc:
            return {'ok': False, 'error': mask(str(exc))}

    def _ebok_status() -> dict:
        from . import tariff_history as _th
        state = _load_ebok_state()
        periods = _th.load(TARIFF_PERIODS_PATH)
        return {'configured': bool(EBOK_USERNAME and EBOK_PASSWORD),
                'last_sync': state.get('last_sync'),
                'blocked_until': state.get('blocked_until'),
                'health': _job_health.get('ebok'),
                'contract': state.get('contract'),
                'current_tariff': _th.current(periods, CURRENT_TARIFF_OVERRIDE),
                'tariff_periods': periods}

    def _ebok_payment_status() -> dict:
        """Cached (job-refreshed) payment status for the status bar — never hits
        eBOK live, just reads the last ebok_payment_check() snapshot."""
        from datetime import date as _date
        return _payment_status_payload(_date.today())

    if EBOK_USERNAME and EBOK_PASSWORD:
        _web.set_ebok_sync_callback(ebok_sync)
        _web.set_ebok_diag_callback(ebok_diag)
    _web.set_ebok_status_callback(_ebok_status)
    _web.set_ebok_payment_status_callback(_ebok_payment_status)

    def _ebok_payment_dismiss(signature: str) -> bool:
        from . import payment_reminders as _pr
        dismissed = _pr.dismiss_mismatch(EBOK_PAYMENT_STATE_PATH, signature)
        if dismissed:
            logger.info('eBOK: rozbieżność wpłat %s zignorowana z panelu', signature)
        return dismissed

    _web.set_ebok_payment_dismiss_callback(_ebok_payment_dismiss)

    from . import tariff_dynamic as _td, tariff_module as _tm, tariff_overrides as _to
    _to.migrate_legacy(TARIFF_CONFIG_PATH, TARIFF_OVERRIDES_PATH,
                       _tm.build(TARIFF_PERIODS_PATH, CURRENT_TARIFF_OVERRIDE, None, TARIFF_SETTINGS_PATH))
    _web.set_tariff_overrides_path(TARIFF_OVERRIDES_PATH)
    _web.set_tariff_guard_path(TARIFF_GUARD_PATH)

    from datetime import date, datetime as _dt_cls

    _tariff_feed_last = {'payload': None, 'ok': True}   # ostatnio opublikowane encje taryfy
    _tariff_dynamic_last = {'payload': None, 'ok': True}   # ostatnio opublikowane ceny dynamiczne

    def _dt_now():
        return _dt_cls.now()

    def _tariff_module_now():
        invoice_ok = set((_tariff_state.get('payload') or {}).get('invoice_confirmed_periods', []))
        return _tm.build(TARIFF_PERIODS_PATH, CURRENT_TARIFF_OVERRIDE, TARIFF_OVERRIDES_PATH,
                         TARIFF_SETTINGS_PATH, invoice_ok=invoice_ok)

    def _tariff_rates_for(d: date) -> tuple:
        """Stawki brutto peak/offpeak (PLN/kWh) z modułu taryf na dany dzień.

        Podmienia zaszyty fallback env TARIFF_PEAK_PRICE/TARIFF_OFFPEAK_PRICE
        (opcje usunięte z config.yaml w 0.22.0, więc dawny fallback nigdy nie
        widział realnej zmiany taryfy zanim nadeszła faktura). Ta sama ścieżka
        co battery_job i rekonsyliacja faktur — jeden pierwotny cennik."""
        rates = _tariff_module_now().legacy_rates_or_empty(d)   # {} gdy sprzed katalogu / brak widoku dwustrefowego
        return (
            float(rates.get('peak_gross', live_reader._TARIFF_PEAK_PRICE)),
            float(rates.get('offpeak_gross', live_reader._TARIFF_OFFPEAK_PRICE)),
        )

    def _hour_price_fn_for(skip_months=(), g13_invoice=None):
        """`datetime -> cena brutto | None` dla godzin taryf trójstrefowych (faktura G13 > katalog);
        None dla G11/G12/G12w, miesięcy z `skip_months` (faktura/rekord) i dat poza katalogiem —
        wtedy zostaje para (peak, offpeak) + `is_peak_fn`."""
        tmod = _tariff_module_now()
        return lambda dt: _hour_price(tmod, dt, skip_months, g13_invoice)

    def _zone_prices_for(d: date) -> dict:
        """Ceny brutto per strefa (PLN/kWh) do wyceny poboru: taryfa dnia `d` oraz taryfa 1. dnia miesiąca
        (miesiąc przejściowy G12w→G13: stare liczniki peak/offpeak wyceniane stawkami G12w).
        {} gdy dzień sprzed katalogu — wtedy zostaje wycena peak/offpeak."""
        return _tariff_module_now().zone_prices_for_month(d)

    def _sc_price_at():
        """Cena brutto godziny (klucz 'YYYY-MM-DDTHH', czas lokalny) do wyceny autokonsumpcji;
        None przy niepoprawnym kluczu albo godzinie spoza katalogu taryf."""
        tmod = _tariff_module_now()

        def fn(hour_key: str):
            try:
                return tmod.price_at(_dt_cls.strptime(hour_key, '%Y-%m-%dT%H')).gross
            except (LookupError, ValueError):
                return None

        return fn

    # ── Symulacja rozbudowy magazynu (zakładka „Magazyn +5 kWh") ─────────────
    import threading as _threading
    from . import battery_sim, battery_store, rce_hourly as _rceh

    _battery_lock = _threading.Lock()
    _battery_state: dict = {'summary': None}

    def battery_job(fetch_lts: bool = True) -> None:
        """Dociągnij godzinowe LTS (eksport/import), przelicz symulację, odśwież UI."""
        from datetime import datetime as _dtb, timedelta as _tdb, timezone as _tzb
        # Blokująco: zapis konfiguracji z UI musi doczekać się przeliczenia,
        # a równoległe przebiegi (cron + POST) wykonują się wtedy szeregowo.
        _battery_lock.acquire()
        try:
            cfg = battery_store.load_config(BATTERY_CONFIG_PATH)
            hours = battery_store.load_hours(BATTERY_HOURS_PATH)
            if fetch_lts:
                # 48 h zakładki: LTS bieżących godzin bywa opóźnione/korygowane
                if hours:
                    fetch_from = _dtb.strptime(max(hours), '%Y-%m-%dT%H') - _tdb(hours=48)
                else:
                    fetch_from = _dtb.strptime(cfg.start_month + '-01T00', '%Y-%m-%dT%H')
                start_iso = (fetch_from.astimezone().astimezone(_tzb.utc)
                             .strftime('%Y-%m-%dT%H:%M:%S+00:00'))
                new = live_reader.get_hourly_energy(start_iso)
                if new:
                    hours.update(new)
                    battery_store.save_hours(hours, BATTERY_HOURS_PATH)
            if not hours:
                _record_job('battery_sim', False, 'brak godzinowych statystyk liczników')
                return

            # Cennik stref per miesiąc z modułu taryf (katalog + korekty)
            _tmod = _tariff_module_now()
            zone_prices: dict = {}
            for ym in sorted({k[:7] for k in hours}):
                rates = _tmod.legacy_rates_or_empty(date(int(ym[:4]), int(ym[5:7]), 28))   # {} dla miesiąca sprzed katalogu
                zone_prices[ym] = (
                    float(rates.get('peak_gross', live_reader._TARIFF_PEAK_PRICE)),
                    float(rates.get('offpeak_gross', live_reader._TARIFF_OFFPEAK_PRICE)),
                )
            rcem = {ym: float(v) for ym, v in
                    rcem_scraper._load_history(RCEM_HISTORY_PATH).items()}
            rce_prices = _rceh._load_cache(RCE_HOURLY_CACHE_PATH).get('prices', {})

            peak_fn, zone_fn = _periods_fns()
            payload = battery_sim.simulate_all(
                hours, cfg, zone_prices, rcem, rce_hourly=rce_prices,
                is_peak_fn=peak_fn, zone_fn=zone_fn, hour_price_fn=_hour_price_fn_for())
            _web.update_battery_sim(payload)
            _battery_state['summary'] = payload.get('summary')
            _record_job('battery_sim', True)
            logger.info('Battery sim: %d mies., śr. %s zł/mies., payback %s',
                        payload['summary']['months_simulated'],
                        payload['summary']['monthly_avg_savings'],
                        payload['summary']['payback_date'] or 'poza horyzontem')
        except Exception:
            logger.exception('Battery expansion simulation failed')
            _record_job('battery_sim', False, 'symulacja magazynu nie powiodła się')
        finally:
            _battery_lock.release()

    # ── Symulacja taryf (G11/G12/G12w/G13/dynamiczne) ────────────────────────
    from . import tariff_catalog as _tcat, tariff_job, tariff_settings_store
    from .price_sources import PriceCache

    _tariff_lock = _threading.Lock()
    _tariff_state: dict = {'payload': tariff_job.load_payload(TARIFF_SIM_PATH)}
    _web.update_tariff_sim(_tariff_state['payload'])

    def tariff_sim_job() -> None:
        """Pobór godzinowy z cache battery_sim × ceny RDN/Kompas → payload taryf."""
        _tariff_lock.acquire()
        try:
            hours = battery_store.load_hours(BATTERY_HOURS_PATH)
            if not hours:
                _record_job('tariff_sim', False, 'brak godzinowych statystyk liczników')
                return
            today = date.today()
            cache = PriceCache(TARIFF_PRICE_CACHE_PATH)
            cache.ensure('2024-12-01', today.isoformat())
            invoices = invoice_store.filter_billing(
                invoice_store.filter_real(invoice_store.load(INVOICE_PATH)))
            from . import tariff_history as _th
            periods = _th.load(TARIFF_PERIODS_PATH)
            baseline = _baseline_tariff()
            payload = tariff_job.compute_payload(
                tariff_job.import_series(hours), _tcat.load_catalog(),
                tariff_settings_store.to_catalog_settings(
                    tariff_settings_store.load(TARIFF_SETTINGS_PATH)),
                cache.rdn, cache.kompas, invoices, today, hours=hours,
                battery_cfg=battery_store.load_config(BATTERY_CONFIG_PATH),
                rcem_by_ym={ym: float(v) for ym, v
                            in rcem_scraper._load_history(RCEM_HISTORY_PATH).items()},
                baseline=baseline, tariff_periods=periods)
            tariff_job.save_payload(payload, TARIFF_SIM_PATH)
            try:
                from . import tariff_invoice_check as _tic
                notified = _tic.load_notified(TARIFF_INVOICE_NOTIFIED_PATH)
                msgs, new_notified = _tic.pending_notifications(payload.get('invoice_check') or {}, notified)
                send_failed = False
                for msg in msgs:
                    if not _notify_ha('PV ROI Tracker — taryfa', msg, target='kacper'):
                        send_failed = True
                if new_notified != notified and not send_failed:     # po błędzie wysyłki ponów w następnym przebiegu
                    _tic.save_notified(new_notified, TARIFF_INVOICE_NOTIFIED_PATH)
            except Exception:
                logger.exception('Powiadomienia o fakturach taryf nie powiodły się')
            _web.update_tariff_sim(payload)
            _tariff_state['payload'] = payload
            _record_job('tariff_sim', True)
            logger.info('Tariff sim: %s..%s, najtańsza 12 mies.: %s', payload['from'],
                        payload['to'], payload['last12']['cheapest'])
        except Exception:
            logger.exception('Tariff simulation failed')
            _record_job('tariff_sim', False, 'symulacja taryf nie powiodła się')
        finally:
            _tariff_lock.release()

    def tariff_guard_job() -> None:
        """Raz w tygodniu: nowe linki na stronach TD/URE → powiadomienie i baner w zakładce Taryfa."""
        try:
            from . import tariff_guard as _tg
            state = _tg.load_state(TARIFF_GUARD_PATH)
            new_state, msgs = _tg.run_guard(state)
            for m in msgs:
                try:
                    _notify_ha('PV ROI Tracker — taryfa', m, target='kacper')
                except Exception:
                    logger.exception('Powiadomienie strażnika cenników nie zostało wysłane')
            _tg.save_state(new_state, TARIFF_GUARD_PATH)
            _record_job('tariff_guard', True)
        except Exception:
            logger.exception('Strażnik cenników nie powiódł się')
            _record_job('tariff_guard', False, 'strażnik cenników nie powiódł się')

    def _tariff_settings_changed(settings: dict) -> None:
        tariff_settings_store.save(settings, TARIFF_SETTINGS_PATH)
        _threading.Thread(target=tariff_sim_job, daemon=True,
                          name='tariff-sim-settings').start()

    _web.set_tariff_settings_path(TARIFF_SETTINGS_PATH)
    _web.set_tariff_settings_callback(_tariff_settings_changed)

    def _tariff_periods_changed(periods: list) -> None:
        from . import tariff_history as _th
        _th.save(periods, TARIFF_PERIODS_PATH)
        _threading.Thread(target=tariff_sim_job, daemon=True,
                          name='tariff-sim-periods').start()

    _web.set_tariff_periods_path(TARIFF_PERIODS_PATH)
    _web.set_tariff_override(CURRENT_TARIFF_OVERRIDE)
    _web.set_tariff_periods_callback(_tariff_periods_changed)

    def _tariff_inputs() -> dict:
        """Wejścia dla /api/tariff_hourly|now|catalog — czytane per request, bez stanu."""
        cache = PriceCache(TARIFF_PRICE_CACHE_PATH)
        return {
            'baseline': _baseline_tariff(),
            'import_by_hour': tariff_job.import_series(battery_store.load_hours(BATTERY_HOURS_PATH)),
            'catalog': _tcat.load_catalog(),
            'settings': tariff_settings_store.to_catalog_settings(
                tariff_settings_store.load(TARIFF_SETTINGS_PATH)),
            'rdn': cache.rdn, 'kompas': cache.kompas, 'overrides': _to.load(TARIFF_OVERRIDES_PATH),
            'price_cache': cache,
        }

    _web.set_tariff_inputs_callback(_tariff_inputs)

    def _battery_config_changed(cfg) -> None:
        battery_store.save_config(cfg, BATTERY_CONFIG_PATH)
        # Zmiana parametrów nie zmienia zmierzonych godzin — licz z cache,
        # bez rundy WebSocket do HA (fetch dołoży cron/boot).
        battery_job(fetch_lts=False)

    _web.set_battery_config_path(BATTERY_CONFIG_PATH)
    _web.set_battery_config_callback(_battery_config_changed)

    # ── Pompa ciepła × PV (zakładka „Pompa ciepła") ───────────────────────────
    from . import heatpump, heatpump_store

    _heatpump_lock = _threading.Lock()

    def heatpump_job(fetch_lts: bool = True) -> Optional[dict]:
        """Dociągnij godzinowy bilans pompy (w paczkach miesięcznych — LTS
        payload dla ~3+ lat na raz przeciążyłby WS), przelicz koszt got./ekon.,
        odśwież UI. Nieaktywne, gdy HEATPUMP_ENERGY_ENTITY nie skonfigurowane.
        Zwraca policzony payload (albo None) — używane też przez push
        miesięczny (`_monthly_summary_notification`) do świeżej linii."""
        if not HEATPUMP_ENERGY_ENTITY:
            _web.update_heatpump(None)
            return None
        _heatpump_lock.acquire()
        try:
            from datetime import datetime as _dthp, timedelta as _tdhp, timezone as _tzhp
            from dateutil.relativedelta import relativedelta as _reldelta
            from . import rce_hourly

            hours = heatpump_store.load_hours(HEATPUMP_HOURS_PATH)
            if fetch_lts:
                if hours:
                    fetch_from = (_dthp.strptime(max(hours), '%Y-%m-%dT%H') - _tdhp(hours=48))
                    fetch_from = fetch_from.replace(minute=0, second=0, microsecond=0)
                else:
                    fetch_from = _dthp(2023, 6, 1)
                now_local = _dthp.now()
                cursor = fetch_from
                fetched_any = False
                while cursor < now_local:
                    chunk_end = min(cursor + _reldelta(months=1), now_local)
                    start_iso = cursor.astimezone().astimezone(_tzhp.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')
                    end_iso = chunk_end.astimezone().astimezone(_tzhp.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')
                    new = live_reader.get_heatpump_hours(
                        start_iso, end_iso, HEATPUMP_ENERGY_ENTITY,
                        heating_hours_entity=HEATPUMP_HEATING_HOURS_ENTITY,
                        dhw_hours_entity=HEATPUMP_DHW_HOURS_ENTITY,
                        outdoor_entity=HEATPUMP_OUTDOOR_TEMP_ENTITY)
                    if new:
                        hours.update(new)
                        fetched_any = True
                    cursor = chunk_end
                if fetched_any:
                    heatpump_store.save_hours(hours, HEATPUMP_HOURS_PATH)
            if not hours:
                _record_job('heatpump', False, 'brak godzinowych danych pompy ciepła')
                return None

            records = historic_store.load(HISTORIC_PATH)
            today = date.today()
            current_ym = today.strftime('%Y-%m')
            rcem_by_month = _feedin_price_by_month(records, today)

            # Cennik sieci per miesiąc: faktura (peak/offpeak_gross realne) >
            # rekord (buy_price_pln_kwh, spłaszczone) > moduł taryf (bieżący
            # baseline, dla miesięcy bez jeszcze żadnej faktury).
            stored_invoices = invoice_store.filter_billing(
                invoice_store.filter_real(invoice_store.load(INVOICE_PATH)))
            rates_by_month: dict = {}
            _tmod_3z = _tariff_module_now()
            _three_zone = {ym for ym in ({f'{r.year}-{r.month:02d}' for r in records} | set(stored_invoices)
                                         | {k[:7] for k in hours})
                           if _tmod_3z.has_three_zone_days(int(ym[:4]), int(ym[5:7]))}
            for ym, inv in stored_invoices.items():
                pk = inv.get('peak_gross')
                if pk is not None and ym not in _three_zone:
                    rates_by_month[ym] = (pk, inv.get('offpeak_gross'))
            _invoice_rates_months = set(rates_by_month)     # miesiące z fakturą — bez wyceny godzinowej z katalogu
            _HOUR_PRICE_WARNED.clear()        # ostrzeżenia wyceny godzin — raz na przeliczenie, nie raz na proces
            _g13_invoice = _g13_invoice_rates(stored_invoices, _three_zone)   # stawki stref z faktury G13
            _excluded = sorted(ym for ym in stored_invoices
                               if ym in _three_zone and ym not in _g13_invoice
                               and stored_invoices[ym].get('peak_gross') is not None)
            if _excluded:
                logger.info('Heatpump: miesiące G13 z fakturą wyceniane z cennika, nie z faktury: %s', _excluded)
            for r in records:
                ym = f'{r.year}-{r.month:02d}'
                if (ym not in rates_by_month and ym not in _three_zone
                        and r.buy_price_pln_kwh is not None):
                    rates_by_month[ym] = (r.buy_price_pln_kwh, None)
            _tmod_hp = _tmod_3z
            for ym in sorted({k[:7] for k in hours}):
                if ym in rates_by_month:
                    continue
                rates = _tmod_hp.legacy_rates_or_empty(date(int(ym[:4]), int(ym[5:7]), 28))   # sprzed katalogu — bez cennika, jak dawniej
                if rates.get('peak_gross') is not None:
                    rates_by_month[ym] = (
                        float(rates['peak_gross']),
                        float(rates['offpeak_gross']) if rates.get('offpeak_gross') is not None else None)

            hp_peak_fn, hp_zone_fn = _periods_fns()
            payload = heatpump.compute(
                hours, rates_by_month, rcem_by_month,
                battery_efficiency=live_reader._BATTERY_RT_EFF,
                today=today, hdd_base=HEATPUMP_HDD_BASE_TEMP,
                is_peak_fn=hp_peak_fn, zone_fn=hp_zone_fn,
                hour_price_fn=_hour_price_fn_for(skip_months=_invoice_rates_months,
                                                 g13_invoice=_g13_invoice))
            _web.update_heatpump(payload)
            _record_job('heatpump', True)
            if payload:
                logger.info('Heatpump: %d godz., %d anomalii, %d mies.',
                           payload['hours_total'], payload['anomaly_hours_total'], len(payload['months']))
            return payload
        except Exception:
            logger.exception('Heatpump cost calculation failed')
            _record_job('heatpump', False, 'obliczenie kosztu pompy ciepła nie powiodło się')
            return None
        finally:
            _heatpump_lock.release()

    def _rcem_scrape_status(now: date) -> str:
        y, m = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)
        prev = f'{y}-{m:02d}'
        if prev in rcem_scraper._load_history(RCEM_HISTORY_PATH):
            return 'ok'
        if now.day < 11:
            return 'pending'
        if now.day <= 20:
            return 'retrying'
        return 'error'

    _last: dict = {'result': None}
    _last_current: dict = {'record': None, 'key': None}

    def tariff_feed_job() -> None:
        """Encje taryfy (tariff_zone / tariff_price); poza cyklem odpytywania także co godzinę, by zmiana strefy nie czekała."""
        try:
            _res, _new_last = _tm.tariff_feed_step(
                pub, _tariff_feed_last, _tariff_module_now(), _dt_now())
            _tariff_feed_last.update(_new_last)
            _record_job('tariff_feed', _res is not False,
                        'MQTT rozłączony — taryfa nie opublikowana' if _res is False else '')
        except Exception:
            logger.exception('Tariff feed failed — continuing')
            _tariff_feed_last['ok'] = False
            _record_job('tariff_feed', False, 'publikacja taryfy nie powiodła się')
        # osobny blok: awaria cen dynamicznych nie blokuje encji taryfy bieżącej
        try:
            from .price_sources import fetch_ahead as _fetch_ahead
            _now = _dt_now()
            _cache = PriceCache(TARIFF_PRICE_CACHE_PATH)
            _rdn, _kompas, _problems = _td.inputs_with_ahead(_cache, _now, _fetch_ahead)
            if _problems:
                logger.warning('Tariff dynamic: brak RDN na dziś — %s', '; '.join(_problems))
            _res, _new_last = _td.tariff_dynamic_step(
                pub, _tariff_dynamic_last,
                {'catalog': _tcat.load_catalog(), 'rdn': _rdn, 'kompas': _kompas,
                 'overrides': _to.load(TARIFF_OVERRIDES_PATH), 'baseline': _baseline_tariff()}, _now)
            _tariff_dynamic_last.update(_new_last)
            _record_job('tariff_dynamic', _res is not False,
                        'MQTT rozłączony — ceny dynamiczne nie opublikowane' if _res is False else '')
        except Exception:
            logger.exception('Tariff dynamic feed failed — continuing')
            _tariff_dynamic_last['ok'] = False
            try:    # nie zostawiaj ostatniej retained ceny jako aktualnej
                pub.publish_tariff_dynamic(_td.unavailable_payloads(_dt_now()))
            except Exception:
                logger.exception('Tariff dynamic: publikacja „brak ceny” nie powiodła się')
            _record_job('tariff_dynamic', False, 'publikacja cen dynamicznych nie powiodła się')

    def poll_and_publish() -> None:
        try:
            historic = historic_store.load(HISTORIC_PATH)
            rcem_price = rcem_scraper.get_current_month_rcem(RCEM_HISTORY_PATH)
            _today = date.today()
            _current_key = (_today.year, _today.month)
            _peak_gross, _offpeak_gross = _tariff_rates_for(_today)
            current = live_reader.read_current_month(
                rcem_price=rcem_price, historic_records=historic,
                peak_gross=_peak_gross, offpeak_gross=_offpeak_gross,
                zone_prices=_zone_prices_for(_today),
                price_at=_sc_price_at())
            if current is not None:
                _last_current['record'] = current
                _last_current['key'] = _current_key
            elif _last_current['record'] is not None and _last_current['key'] == _current_key:
                # Scoped to the current (year, month): a cached record from a
                # PRIOR month must never be reused across the month boundary —
                # it would silently override the just-closed, possibly
                # invoice-reconciled historic row for hours until the next
                # successful live read (concat.concat prefers `current` for
                # its own (year, month) key over the historic entry).
                logger.warning(
                    'sensor.inverter_yield_monthly niedostępny — używam ostatniego odczytu bieżącego miesiąca'
                )
                current = _last_current['record']
            elif _last_current['key'] != _current_key:
                _last_current['record'] = None
                _last_current['key'] = None
            all_records = concat.concat(historic, current)
            result = roi.calculate(all_records, **roi_kwargs())

            # --- Cross-family produkcji: jedyny realny sygnał w tym kodzie ---
            # produced_kwh (rodzina Energy Dashboard) vs cross_family_produced_kwh
            # (rodzina inverter_total_yield) — patrz balance.py; przekracza health
            # sensor do 'degraded' zamiast być niewidoczny tak jak przed 0.35.0.
            # Miesiące rozliczone fakturą są pomijane (ta sama reguła co
            # _heal_action/'skip_reconciled' — patrz balance.check_all()):
            # rozjazd tam jest diagnostyką, nie awarią, i nic go nigdy nie
            # naprawi, więc bez tego pominięcia sensor zostałby 'degraded'
            # na stałe (0.35.3, patrz docs/BLUEPRINT.md).
            try:
                balance_check = balance.check_all(all_records, reconciled=_reconciled_months())
                _record_job('energy_balance', balance_check['ok'],
                           '; '.join(f"{b['ym']}: diff={b['diff_kwh']} kWh ({b['diff_pct']}%)"
                                     for b in balance_check['breaches'][:5]))
            except Exception:
                logger.exception('Energy balance check failed — continuing')
                _record_job('energy_balance', False, 'sprawdzenie bilansu energii nie powiodło się')

            _now = date.today()
            month_closed = any(r.year == _now.year and r.month == _now.month for r in historic)
            current_month_savings = (
                (current.self_consumed_savings_pln or 0.0) + (current.feedin_revenue_pln or 0.0)
                if current else None
            )
            scrape_status = _rcem_scrape_status(_now)

            # Jeden szacunek na poll — dzielą go depozyt i kafel r/r (wyjątek nie trafia do cache).
            _feedin_estimate_once = functools.lru_cache(maxsize=1)(_current_feedin_estimate)

            # --- Depozyt prosumencki: ledger FIFO z przedawnieniem ---
            deposit_result = None
            deposit_refund_delta_annual = None
            deposit_accrual_est = None
            _sim_inputs: dict = {}
            try:
                from . import deposit as _deposit
                _invoices_effective = invoice_store.effective_by_month(invoice_store.load(INVOICE_PATH))
                _sim_inputs = _deposit_sim_inputs(all_records, _now, _feedin_estimate_once)
                deposit_accrual_est = _sim_inputs['current_accrual_est']
                deposit_result = _deposit.calculate(
                    all_records,
                    _invoices_effective,
                    refund_cap=DEPOSIT_REFUND_PCT,
                    **_sim_inputs,
                )
                # Hipotetyczny efekt przejścia na RCE godzinową: wyższy limit zwrotu
                # depozytu (30% zamiast 20%) — wejście dla doradcy RCEm→RCE.
                deposit_result_rce = _deposit.calculate(
                    all_records, _invoices_effective, refund_cap=0.30,
                )
                deposit_refund_delta_annual = round(
                    deposit_result_rce.projected_refund_12m - deposit_result.projected_refund_12m, 2)
                _record_job('deposit', True)
            except Exception:
                logger.exception('Deposit ledger failed — continuing')
                _record_job('deposit', False, 'ledger depozytu nie powiódł się')

            _invoices_raw = invoice_store.load(INVOICE_PATH)
            deposit_result, _forecast_report = _apply_forecast_method(
                deposit_result, _invoices_raw, _tariff_module_now, all_records, _now,
                lambda **kw: _deposit.calculate(
                    all_records, _invoices_effective, refund_cap=DEPOSIT_REFUND_PCT,
                    **_sim_inputs, **kw))
            _attach_invoice_forecast(deposit_result, all_records, _tariff_module_now, _invoices_raw)
            _update_forecast_history(deposit_result, _invoices_raw, _tariff_module_now,
                                     _sim_inputs.get('issue_dates'), _now, _forecast_report)

            # Computed once and reused below for the tariff comparison too —
            # both happen in this same poll cycle against the same invoice data.
            _invoice_rates = _web.latest_invoice_rates()

            from . import tariff_history as _th
            _current_tariff = _th.current(_th.load(TARIFF_PERIODS_PATH), CURRENT_TARIFF_OVERRIDE)
            pub.publish_roi(result,
                            current_month_savings=current_month_savings,
                            rcem_scrape_status=scrape_status,
                            projected_month_kwh=current.projected_month_kwh if current else None,
                            projected_month_savings=current.projected_month_savings_pln if current else None,
                            deposit_balance=(deposit_result.balance_estimate
                                             if deposit_result and deposit_result.balance_estimate is not None
                                             else (deposit_result.balance_model if deposit_result else None)),
                            deposit_expiring_30d=deposit_result.expiring_1m if deposit_result else None,
                            invoice_rates=_invoice_rates,
                            battery_expansion=_battery_state['summary'],
                            tariff_sim=_tariff_state['payload'],
                            current_tariff=_current_tariff,
                            extra_values=_deposit_sensor_values(deposit_result, deposit_accrual_est))

            # --- Harmonogram mostów JIT (sensor jit_schedule; błąd nie zatrzymuje reszty) ---
            try:
                from . import jit_schedule
                _jit = jit_schedule.build_schedule(
                    date.today(), _tcat.load_catalog(), battery_store.load_config(BATTERY_CONFIG_PATH),
                    overrides=_to.load(TARIFF_OVERRIDES_PATH))
                ok = pub.publish_jit_schedule(_current_tariff or 'unknown', _jit)
                _record_job('jit_schedule', bool(ok), '' if ok else 'MQTT rozłączony — harmonogram nie opublikowany')
            except Exception:
                logger.exception('JIT schedule failed — continuing')
                _record_job('jit_schedule', False, 'harmonogram JIT nie powiódł się')

            # --- Encje modułu taryf (tariff_zone / tariff_price; publikacja tylko przy zmianie) ---
            tariff_feed_job()
            _web.update_state(result, all_records, rcem_price, month_closed=month_closed,
                              rcem_scrape_status=scrape_status)
            _web.update_deposit(deposit_result)

            # --- Prognoza wieloletnia (panel 25 lat) ---
            try:
                lifetime_forecast = roi.forecast_lifetime(
                    all_records, today=_now,
                    gross_investment=GROSS_INVESTMENT, subsidy=SUBSIDY,
                    system_kwp=SYSTEM_KWP, discount_rate=DISCOUNT_RATE,
                    asset_lifetime_years=ASSET_LIFETIME_YEARS,
                    panel_degradation_pct_year=PANEL_DEGRADATION_PCT_YEAR,
                    replacements=REPLACEMENTS,
                )
                _web.update_lifetime_forecast(lifetime_forecast)
                _record_job('lifetime_forecast', True)
            except Exception:
                logger.exception('Lifetime forecast failed — continuing')
                _record_job('lifetime_forecast', False, 'prognoza wieloletnia nie powiodła się')

            # --- RCEm vs RCE-godzinowa ---
            try:
                from . import rce_hourly
                rce_payload = rce_hourly.update_and_compare(
                    all_records,
                    rcem_scraper._load_history(RCEM_HISTORY_PATH),
                    cache_path=RCE_HOURLY_CACHE_PATH,
                )
                if deposit_refund_delta_annual is not None:
                    summary = rce_payload['summary']
                    rce_payload['advisor'] = rce_hourly.switch_advisor(
                        summary['avg_monthly_diff_pln'],
                        deposit_refund_delta_annual,
                        summary['n_months'],
                    )
                _web.update_rce_comparison(rce_payload)
                _record_job('rce_hourly', True)
            except Exception:
                logger.exception('RCE hourly comparison failed — continuing')
                _record_job('rce_hourly', False, 'symulacja RCE godzinowej nie powiodła się')

            # --- Rok do roku (kafel na stronie głównej) ---
            try:
                from . import yoy
                import calendar as _calendar
                from datetime import timedelta as _timedelta

                _today_yoy = date.today()
                _days_elapsed = _today_yoy.day - 1
                if _days_elapsed > 0:
                    _mtd_start_cur = _today_yoy.replace(day=1)
                    _mtd_start_prev = date(_today_yoy.year - 1, _today_yoy.month, 1)
                    _mtd_end_prev = _mtd_start_prev + _timedelta(days=_days_elapsed)

                    _price_at_yoy = _sc_price_at()
                    _win_cur = live_reader.get_energy_window(_mtd_start_cur, _today_yoy, price_at=_price_at_yoy)
                    _win_prev = live_reader.get_energy_window(_mtd_start_prev, _mtd_end_prev, price_at=_price_at_yoy)

                    _peak_gross_yoy, _offpeak_gross_yoy = _tariff_rates_for(_today_yoy)
                    _buy_price_cur = live_reader.weighted_buy_price(
                        _win_cur.get('zone_kwh'), _zone_prices_for(_today_yoy),
                        _win_cur.get('peak'), _win_cur.get('offpeak'),
                        _peak_gross_yoy, _offpeak_gross_yoy)
                    _arb_rate_yoy = _peak_gross_yoy * live_reader._BATTERY_RT_EFF - _offpeak_gross_yoy

                    _prev_rec_yoy = next((r for r in all_records if r.year == _today_yoy.year - 1
                                          and r.month == _today_yoy.month), None)
                    _prev_buy_price = _prev_rec_yoy.buy_price_pln_kwh if _prev_rec_yoy else None
                    _prev_feedin_price = _prev_rec_yoy.feedin_price_pln_kwh if _prev_rec_yoy else None
                    # Zastępczo arbitraż 'prev': proporcja dni w oknie vs cały miesiąc — uproszczenie
                    # zamiast osobnego zapytania LTS tylko dla tej jednej, małej pozycji.
                    _days_in_prev_month = _calendar.monthrange(_today_yoy.year - 1, _today_yoy.month)[1]
                    _prev_arb = (round((_prev_rec_yoy.battery_arbitrage_savings_pln or 0.0)
                                       * _days_elapsed / _days_in_prev_month, 2)
                                 if _prev_rec_yoy else 0.0)
                    _arb_cur, _prev_arb = _mtd_battery(
                        _win_cur, _win_prev, (_win_cur.get('arb_kwh') or 0.0) * _arb_rate_yoy, _prev_arb)

                    _mtd_prev_metrics = yoy.build_period_metrics(
                        _win_prev.get('produced'), _win_prev.get('exported'), _win_prev.get('imported'),
                        _prev_buy_price, _prev_feedin_price, arbitrage_pln=_prev_arb, system_kwp=SYSTEM_KWP)

                    _feedin_est = _feedin_estimate_once(_today_yoy)

                    _mtd_cur_by_method = {
                        'estimate': yoy.build_period_metrics(
                            _win_cur.get('produced'), _win_cur.get('exported'), _win_cur.get('imported'),
                            _buy_price_cur, _feedin_est.get('estimate'),
                            arbitrage_pln=_arb_cur, system_kwp=SYSTEM_KWP),
                        'prior_year': yoy.build_period_metrics(
                            _win_cur.get('produced'), _win_cur.get('exported'), _win_cur.get('imported'),
                            _buy_price_cur, _prev_feedin_price,
                            arbitrage_pln=_arb_cur, system_kwp=SYSTEM_KWP),
                    }
                    _mtd_flags_by_method = {
                        'estimate': {
                            'rcem_estimated': True,
                            'source': 'średnia godzinowych RCE (skorygowana)',
                            'correction_factor': _feedin_est.get('correction_factor'),
                            'raw_pln_kwh': _feedin_est.get('raw_pln_kwh'),
                            'n_trailing_months': _feedin_est.get('n_trailing_months'),
                        },
                        'prior_year': {
                            'rcem_estimated': True,
                            'source': 'RCEm z tego samego miesiąca rok wcześniej',
                            'unavailable': _prev_feedin_price is None,
                        },
                    }

                    yoy_payload = yoy.build_yoy_payload(
                        all_records, _today_yoy, _days_elapsed,
                        _mtd_prev_metrics, _mtd_cur_by_method, _mtd_flags_by_method,
                        system_kwp=SYSTEM_KWP)
                    _web.update_yoy(yoy_payload)
                    _record_job('yoy', True)
                else:
                    _web.update_yoy(None)
                    _record_job('yoy', True, 'dzień 1. miesiąca — okno MTD puste')
            except Exception:
                logger.exception('YoY (Rok do roku) update failed — continuing')
                _record_job('yoy', False, 'kafel rok do roku nie powiódł się')

            _record_job('poll', True)
            _last['result'] = result
            logger.info('Poll complete — ROI %.2f%%, remaining %.0f PLN, payback %s',
                        result.roi_pct, result.remaining_to_recover,
                        result.payback_date or 'unknown')
        except Exception:
            logger.exception('Poll loop error')
            _record_job('poll', False, 'pętla poll padła — sprawdź log add-onu')

        try:
            state, attrs = _health_snapshot()
            attrs['rcem_scrape_status'] = _rcem_scrape_status(date.today())
            pub.publish_health(state, attrs)
        except Exception:
            logger.exception('Health publish failed')

    def _target_month_key(now: date) -> str:
        y, m = previous_month(now)
        return f'{y}-{m:02d}'

    def _catch_up_missing_month_close() -> None:
        """
        Month-close fires only at 23:55 on the last day of the month (cron). If the
        add-on wasn't running at that exact minute — update, restart, host reboot —
        the month never lands in historic.json, and the gap is permanent: utility
        meters reset at midnight, so live sensors no longer hold the number.

        HA long-term statistics survive the meter reset, so on every startup sweep
        every month from the earliest one with data through the previous calendar
        month (_scan_and_heal_all_months — not just the single previous month, so
        an outage spanning ≥2 months doesn't leave the older gap unnoticed forever)
        and backfill anything missing OR balance-inconsistent the same way
        /api/historic/reread-month already does manually. Runs BEFORE invoice
        reconciliation below — reconcile_invoice() can only overwrite an existing
        month row, not create one, so a pending invoice for a fully missing month
        would otherwise silently fail to apply.
        """
        healed, skipped = _scan_and_heal_all_months()
        if healed:
            logger.info('Startup: naprawiono %d miesiąc(e/y): %s', len(healed), ', '.join(healed))
        if skipped:
            logger.info('Startup: pominięto naprawę %d rozliczonego fakturą miesiąc(a/ów): %s',
                       len(skipped), ', '.join(skipped))

    def rcem_job() -> None:
        today = date.today()
        target = _target_month_key(today)
        if rcem_scraper._load_history(RCEM_HISTORY_PATH).get(target) is not None:
            logger.debug('RCEm job: %s already known, skipping', target)
            return

        def _on_rcem_update():
            poll_and_publish()
            price = rcem_scraper._load_history(RCEM_HISTORY_PATH).get(target)
            if price is not None:
                _notify_ha('PV ROI Tracker',
                           f'RCEm {target}: {price:.4f} zł/kWh — obliczenia zaktualizowane')

        found = rcem_scraper.run_scheduled_scrape(
            history_path=RCEM_HISTORY_PATH,
            historic_json_path=HISTORIC_PATH,
            corrections_path=RCEM_CORRECTIONS_PATH,
            on_update=_on_rcem_update,
        )
        if not found:
            logger.info('RCEm %s nie opublikowane jeszcze przez PSE — ponowna próba o następnej zaplanowanej porze', target)

    def rcem_correction_job() -> None:
        """Always scrapes — used for the 1st-of-month correction scan."""
        rcem_scraper.run_scheduled_scrape(
            history_path=RCEM_HISTORY_PATH,
            historic_json_path=HISTORIC_PATH,
            corrections_path=RCEM_CORRECTIONS_PATH,
            on_update=poll_and_publish,
        )

    def _monthly_summary_notification() -> None:
        """Polskie podsumowanie zamkniętego miesiąca → notify.family.

        Jeśli rekord brakuje lub nie ma danych produkcji, wysyła jawne
        ostrzeżenie zamiast milczeć albo — gorzej — pokazywać mylące
        „oszczędności 0 zł" tak jak przy incydencie 2026-08-01 (log
        z 2026-07-31 23:55:20 brzmiał dokładnie tak, mimo że lipiec
        faktycznie wyprodukował ponad 800 kWh — dane po prostu nie
        trafiły na dysk).
        """
        today = date.today()
        rec = next((r for r in historic_store.load(HISTORIC_PATH)
                    if r.year == today.year and r.month == today.month), None)
        if rec is None or not historic_store.has_energy_data(rec.produced_kwh):
            _notify_ha(
                f'⚠️ PV — {today.year}-{today.month:02d} bez danych',
                'Zamknięcie miesiąca nie zapisało odczytu produkcji — sprawdź logi add-onu '
                'i w razie potrzeby uzupełnij ręcznie przez /api/historic/reread-month.')
            return
        savings = ((rec.self_consumed_savings_pln or 0.0)
                   + (rec.feedin_revenue_pln or 0.0)
                   + (rec.battery_arbitrage_savings_pln or 0.0))
        parts = [f'Produkcja {rec.produced_kwh:.0f} kWh' if rec.produced_kwh is not None else None,
                 f'oszczędności {savings:.0f} zł'
                 + (' (sprzedaż wg RCEm doliczona po publikacji)' if rec.rcem_status != 'confirmed' else '')]
        result = _last['result']
        if result is not None:
            parts.append(f'ROI {result.roi_pct:.1f}%')
            if result.remaining_to_recover > 0:
                parts.append(f'do spłaty {result.remaining_to_recover:.0f} zł')
            if result.payback_date:
                parts.append(f'przewidywana spłata {result.payback_date.isoformat()[:7]}')
        message = ', '.join(p for p in parts if p) + '.'

        hp_line = None
        try:
            hp_payload = heatpump_job(fetch_lts=True)
            hp_ym = f'{today.year}-{today.month:02d}'
            hp_month = next((m for m in (hp_payload or {}).get('months', []) if m['ym'] == hp_ym), None)
            if hp_month:
                hp_line = _format_heatpump_push_line(hp_month)
        except Exception:
            logger.exception('Heatpump line for monthly push failed — pomijam linię')

        _notify_ha(f'PV — podsumowanie {today.year}-{today.month:02d}',
                   message + ('\n' + hp_line if hp_line else ''))

    def month_close_job() -> None:
        try:
            _peak_gross, _offpeak_gross = _tariff_rates_for(date.today())
            appended = close_month(historic_path=HISTORIC_PATH, rcem_history_path=RCEM_HISTORY_PATH,
                                   peak_gross=_peak_gross, offpeak_gross=_offpeak_gross,
                                   zone_prices=_zone_prices_for(date.today()),
                                   price_at=_sc_price_at())
            historic_store.reconcile_pending_invoices(INVOICE_PATH, HISTORIC_PATH)
            poll_and_publish()
            if MONTHLY_NOTIFY:
                _monthly_summary_notification()
            # appended=False means close_month() skipped (row already present)
            # or live_reader returned None (sensor unavailable at 23:55) — not
            # itself an error (month_close_reconcile/verify pick up either
            # case), but worth keeping visible rather than always reporting
            # True regardless of what actually happened.
            _record_job('month_close', True,
                       '' if appended else 'snapshot pominięty (już istniał lub sensor niedostępny)')
        except Exception:
            logger.exception('Month-close error')
            _record_job('month_close', False, 'zamknięcie miesiąca nie powiodło się')

    def month_close_reconcile_job() -> None:
        """Nadpisuje prowizoryczny snapshot z 23:55 autorytatywnym odczytem z
        lifetime liczników (LTS) — bezwarunkowo, niezależnie od tego czy
        23:55 już zapisał dane. 23:55 czyta liczniki resetujące się co
        miesiąc: ucinają ostatnie ~5 minut miesiąca i (zmierzone dla lipca
        2026) niedoszacowują produkcję o ~0,6% względem lifetime liczników
        (patrz live_reader.py docstring / plan docs/pv_roi_energy_rebase).
        Odpala się krótko po północy 1. dnia miesiąca — jeśli statystyki HA
        za poprzedni miesiąc nie są jeszcze skompilowane, `_reread_month`
        zwraca None i prowizoryczny snapshot zostaje; month_close_verify
        (01:00) i _scan_and_heal_all_months (każdy start/weryfikacja) łapią
        to później przez sprawdzenie bilansu energii.
        """
        try:
            prev_y, prev_m = previous_month(date.today())
            record = _reread_month(prev_y, prev_m, keep_manual=True)
            if record is None:
                logger.warning(
                    'month_close_reconcile: brak jeszcze statystyk HA dla %d-%02d — '
                    'prowizoryczny snapshot z 23:55 pozostaje na razie', prev_y, prev_m)
                _record_job('month_close_reconcile', False,
                           f'{prev_y}-{prev_m:02d}: statystyki HA jeszcze niedostępne')
            else:
                logger.info(
                    'month_close_reconcile: %d-%02d nadpisany autorytatywnym odczytem LTS '
                    '(produkcja=%.1f kWh)', prev_y, prev_m, record.produced_kwh)
                _record_job('month_close_reconcile', True)
        except Exception:
            logger.exception('month_close_reconcile error')
            _record_job('month_close_reconcile', False, 'reconciliacja zamknięcia miesiąca nie powiodła się')

    def month_close_verify_job() -> None:
        """Bezpiecznik na wypadek, gdyby month_close_job w ogóle się nie odpalił
        (add-on nie działał o 23:55 i restart nie nastąpił do 1. dnia miesiąca —
        _catch_up_missing_month_close łapie ten przypadek tylko na starcie) LUB
        gdyby month_close_reconcile (00:05) nie zdążył jeszcze pobrać statystyk.

        Odpala się dzień po zamknięciu miesiąca; przelatuje WSZYSTKIE miesiące
        od pierwszego z danymi (_scan_and_heal_all_months — nie tylko
        poprzedni), naprawiając zarówno braki jak i niespójności bilansu.
        """
        try:
            healed, skipped = _scan_and_heal_all_months()
            prev_y, prev_m = previous_month(date.today())
            if not month_has_data(historic_store.load(HISTORIC_PATH), prev_y, prev_m):
                _notify_ha(
                    f'⚠️ PV — {prev_y}-{prev_m:02d} bez danych',
                    'Zamknięcie miesiąca nie powiodło się i backfill ze statystyk HA też '
                    'nie znalazł danych — uzupełnij ręcznie przez /api/historic/reread-month.')
                _record_job('month_close_verify', False, f'{prev_y}-{prev_m:02d} pozostaje pusty')
            else:
                detail_parts = []
                if healed:
                    detail_parts.append(f'naprawiono: {", ".join(healed)}')
                if skipped:
                    detail_parts.append(f'pominięto (rozliczone fakturą): {", ".join(skipped)}')
                _record_job('month_close_verify', True, '; '.join(detail_parts))
        except Exception:
            logger.exception('month_close_verify error')
            _record_job('month_close_verify', False, 'weryfikacja zamknięcia miesiąca nie powiodła się')

    # ── Scheduler setup ───────────────────────────────────────────────────────
    _tz_name = os.environ.get('TZ', 'Europe/Warsaw')
    scheduler = BlockingScheduler(timezone=ZoneInfo(_tz_name))
    logger.info('Scheduler timezone: %s', _tz_name)

    # misfire_grace_time/coalesce on every job below: APScheduler's default
    # misfire_grace_time is 1 SECOND, so any scheduler stall past a job's
    # trigger time (GC pause, event-loop backlog, container CPU throttling)
    # silently skips that run entirely — including month_close at 23:55,
    # where a skip means the month is never snapshotted at all until the
    # next healer catches it. A generous 1h grace window with coalesce=True
    # (collapse multiple missed runs into one) makes a brief stall harmless.
    _JOB_DEFAULTS = dict(misfire_grace_time=3600, coalesce=True)

    # Poll every N minutes
    scheduler.add_job(poll_and_publish, 'interval', minutes=POLL_INTERVAL,
                      id='poll', name='ROI poll + MQTT publish', **_JOB_DEFAULTS)

    scheduler.add_job(tariff_feed_job, CronTrigger(minute='0,5'),
                      id='tariff_feed', name='Tariff feed (zmiana strefy co godzinę)', **_JOB_DEFAULTS)

    # Month-close: last day of month at 23:55 local time — provisional only
    # (reads the monthly-resetting utility_meter sensors; superseded below).
    scheduler.add_job(month_close_job, CronTrigger(day='last', hour=23, minute=55),
                      id='month_close', name='Month-close snapshot', **_JOB_DEFAULTS)

    # Month-close reconcile: 1st of each month at 00:05 — unconditionally
    # overwrites the 23:55 provisional snapshot with an authoritative reread
    # from the lifetime (never-resetting) meters via long-term statistics,
    # fixing the ~5-minute truncation and the ~0.6% monthly-meter drift
    # measured against the lifetime totals (see live_reader.py docstring).
    scheduler.add_job(month_close_reconcile_job, CronTrigger(day=1, hour=0, minute=5),
                      id='month_close_reconcile', name='Month-close LTS reconcile', **_JOB_DEFAULTS)

    # Month-close verify: 1st of each month at 01:00 — catches a month-close
    # (and reconcile) that silently produced no data, or any earlier month
    # left with a balance-inconsistent record (_scan_and_heal_all_months).
    scheduler.add_job(month_close_verify_job, CronTrigger(day=1, hour=1, minute=0),
                      id='month_close_verify', name='Month-close verify', **_JOB_DEFAULTS)

    # RCEm: days 11–20, every 2 hours starting at 08:00 local time
    # Skips automatically once the previous month price is stored.
    scheduler.add_job(rcem_job, CronTrigger(day='11-20', hour='8,10,12,14,16,18,20,22', minute=0),
                      id='rcem_scrape', name='RCEm price scrape', **_JOB_DEFAULTS)

    # RCEm correction scan: 1st of each month at 06:00 — catches skorygowana corrections
    # that appear after the 20th-day retry window (PSE allows corrections up to 12 months later)
    scheduler.add_job(rcem_correction_job, CronTrigger(day=1, hour=6, minute=0),
                      id='rcem_correction_scan', name='RCEm correction scan', **_JOB_DEFAULTS)

    # Daily backup to /share so data survives accidental add-on removal
    scheduler.add_job(_backup_data, CronTrigger(hour=2, minute=0),
                      id='backup', name='Daily data backup', **_JOB_DEFAULTS)

    # Daily Energy Dashboard prefs refresh: get_energy_dashboard_sources() is
    # cached in-process after its first successful fetch (at startup, via the
    # first poll), so a user reconfiguring Settings -> Energy wouldn't be
    # picked up until the next add-on restart without this — prefs rarely
    # change, but a daily force_refresh is cheap and keeps that window short.
    def energy_prefs_refresh_job() -> None:
        try:
            live_reader.get_energy_dashboard_sources(force_refresh=True)
            _record_job('energy_prefs_refresh', True)
        except Exception:
            logger.exception('Energy Dashboard prefs refresh failed')
            _record_job('energy_prefs_refresh', False, 'odświeżenie konfiguracji Energy Dashboard nie powiodło się')

    scheduler.add_job(energy_prefs_refresh_job, CronTrigger(hour=3, minute=0),
                      id='energy_prefs_refresh', name='Energy Dashboard prefs refresh', **_JOB_DEFAULTS)

    # Monthly CPI refresh: day 16 at 12:00 (GUS publishes prev-month CPI ~15th)
    def cpi_job() -> None:
        try:
            cpi_fetcher.refresh()
            _record_job('cpi', True)
        except Exception:
            logger.exception('CPI refresh failed')
            _record_job('cpi', False, 'odświeżenie CPI z GUS nie powiodło się')

    scheduler.add_job(cpi_job, CronTrigger(day=16, hour=12, minute=0),
                      id='cpi_refresh', name='Monthly CPI refresh', **_JOB_DEFAULTS)

    # Symulacja rozbudowy magazynu: raz dziennie (LTS zmienia się co godzinę,
    # a wynik miesięczny — wolno); pierwszy przebieg w tle przy starcie.
    scheduler.add_job(battery_job, CronTrigger(hour=5, minute=15),
                      id='battery_sim', name='Battery expansion simulation', **_JOB_DEFAULTS)

    # Symulacja taryf: po battery_job (czyta jego cache godzinowy).
    scheduler.add_job(tariff_sim_job, CronTrigger(hour=5, minute=30),
                      id='tariff_sim', name='Tariff simulation', **_JOB_DEFAULTS)

    # Strażnik cenników: poniedziałek rano, po cyklu nocnym; bez przebiegu przy starcie.
    scheduler.add_job(tariff_guard_job, CronTrigger(day_of_week='mon', hour=6, minute=10),
                      id='tariff_guard', name='Tariff price-list guard', **_JOB_DEFAULTS)

    # Pompa ciepła × PV: raz dziennie, jak battery_sim (LTS zmienia się co
    # godzinę, wynik miesięczny/sezonowy — wolno); pierwszy przebieg w tle.
    scheduler.add_job(heatpump_job, CronTrigger(hour=5, minute=45),
                      id='heatpump', name='Heat pump cost calculation', **_JOB_DEFAULTS)

    # eBOK auto-import (docs/ROADMAP_EBOK_IMPORT.md): daily early in the billing
    # cycle (dni 1–15, kiedy zwykle pojawia się nowa faktura rozliczeniowa),
    # plus raz w tygodniu poza tym oknem — żeby złapać korekty/noty wystawiane
    # poza cyklem (jak masowy batch korekt z 01.01.2026).
    if EBOK_USERNAME and EBOK_PASSWORD:
        scheduler.add_job(ebok_job, CronTrigger(day='1-15', hour=7, minute=30),
                          id='ebok_sync_daily', name='eBOK sync (billing window)', **_JOB_DEFAULTS)
        scheduler.add_job(ebok_job, CronTrigger(day_of_week='mon', hour=7, minute=45),
                          id='ebok_sync_weekly', name='eBOK sync (weekly catch-up)', **_JOB_DEFAULTS)
        # Termin płatności/status zapłacona (docs/ROADMAP_EBOK_PAYMENT_STATUS.md Etap 2):
        # codziennie (nie tylko dni 1-15) — terminy płatności wypadają w dowolny dzień
        # miesiąca; samo CSV, bez pobierania PDF-ów, więc tanie.
        scheduler.add_job(ebok_payment_check_job, CronTrigger(hour=7, minute=0),
                          id='ebok_payment_check', name='eBOK payment status check', **_JOB_DEFAULTS)
    else:
        logger.info('eBOK: ebok_username/ebok_password nieustawione — auto-import wyłączony')

    logger.info('PV ROI Tracker v%s started — poll every %d min', __version__, POLL_INTERVAL)

    _backup_data()   # ensure /share copy is current on every start

    # Startup: drop empty placeholder rows for months that haven't happened yet
    # (e.g. left over from a CSV import that pre-seeded a full calendar year) —
    # defense in depth alongside append_month's own overwrite-empty logic.
    _pruned = historic_store.prune_future_months(date.today(), HISTORIC_PATH)
    if _pruned:
        logger.info('Startup pruned %d future placeholder month(s)', _pruned)

    # Startup: backfill the previous month if a missed month-close left it out
    _catch_up_missing_month_close()

    # Startup: apply any invoices uploaded before their month was closed
    historic_store.reconcile_pending_invoices(INVOICE_PATH, HISTORIC_PATH)

    # Startup: tag legacy reconciled months that predate the `tariff` field
    _tagged = historic_store.backfill_tariff(HISTORIC_PATH)
    if _tagged:
        logger.info('Startup backfilled tariff for %d legacy month(s)', _tagged)

    # Startup: re-try stubs — learned patterns from a previous session may now
    # resolve invoices that failed when they were first uploaded.
    _promoted = _retry_stubs()
    if _promoted:
        logger.info('Startup auto-promoted %d stub(s): %s', len(_promoted), _promoted)

    # Startup: heal any months whose feedin_price is missing from historic.json
    # but whose RCEm price is already in rcem_history.json (can happen after a crash).
    rcem_scraper.heal_rcem_backfill(
        history_path=RCEM_HISTORY_PATH,
        historic_json_path=HISTORIC_PATH,
    )

    # Startup scan: only hit PSE if rcem_history.json is older than 24 h.
    # Catches corrections after a long outage without hammering PSE on every restart.
    from datetime import datetime as _dt
    _rcem_age_h = (
        (_dt.now().timestamp() - RCEM_HISTORY_PATH.stat().st_mtime) / 3600
        if RCEM_HISTORY_PATH.exists() else float('inf')
    )
    if _rcem_age_h > 24:
        logger.info('RCEm history %.0fh old — running startup scrape', _rcem_age_h)
        rcem_scraper.run_scheduled_scrape(
            history_path=RCEM_HISTORY_PATH,
            historic_json_path=HISTORIC_PATH,
            corrections_path=RCEM_CORRECTIONS_PATH,
        )
    else:
        logger.info('RCEm history %.0fh old — skipping startup scrape', _rcem_age_h)

    poll_and_publish()   # initial poll with up-to-date RCEm history
    _export_invoice_feed()   # po naprawach startowych (_retry_stubs dopisuje okres, kwotę i PDF)

    # Po pierwszym odczycie: odtworzenie przeszłych prognoz (raz), w tle
    _threading.Thread(target=_run_forecast_backfill, args=(_tariff_module_now, date.today()),
                      daemon=True, name='forecast-backfill').start()

    # Pierwszy przebieg symulacji magazynu w tle (backfill LTS może potrwać ~30 s)
    _threading.Thread(target=battery_job, daemon=True, name='battery-sim-boot').start()
    _threading.Thread(target=tariff_sim_job, daemon=True, name='tariff-sim-boot').start()

    # Pierwszy przebieg kosztu pompy ciepła w tle — pierwsze uruchomienie po
    # 0.39.0 dociąga ~3+ lata godzinowych LTS (paczki miesięczne), może
    # potrwać kilka minut; kolejne starty dociągają tylko końcówkę z cache.
    _threading.Thread(target=heatpump_job, daemon=True, name='heatpump-boot').start()

    scheduler.start()


if __name__ == '__main__':
    main()
