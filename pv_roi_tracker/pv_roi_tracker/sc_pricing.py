"""Wycena autokonsumpcji PV godzina po godzinie ceną strefy taryfy tej godziny.

Powód: wycena miesięcznej autokonsumpcji średnią ceną importu (live_reader) spadała w nocy
(tani import obniża średnią) i rosła wieczorem bez produkcji. Tu każda godzina dokłada
kWh × cena swojej strefy, więc suma w miesiącu nigdy nie maleje."""
from __future__ import annotations

import logging
from typing import Callable, Optional

logger = logging.getLogger(__name__)


def hourly_sc(produced_h: dict, exported_h: dict) -> dict:
    """Autokonsumpcja per godzina: max(0, produkcja − eksport)."""
    return {h: max(0.0, v - exported_h.get(h, 0.0)) for h, v in produced_h.items()}


def zone_priced_self_consumption(
    produced_h: dict,
    exported_h: dict,
    price_at: Callable[[str], Optional[float]],
) -> Optional[tuple]:
    """(kWh, PLN) autokonsumpcji z godzin; None gdy brak danych godzinowych lub ceny.

    produced_h/exported_h: {'YYYY-MM-DDTHH': kWh}. Brak godziny w exported_h = eksport 0.
    price_at(hour_key) -> cena brutto PLN/kWh albo None."""
    if not produced_h or not exported_h:
        return None
    kwh = 0.0
    pln = 0.0
    sc_h = hourly_sc(produced_h, exported_h)
    for hour in sorted(sc_h):
        sc = sc_h[hour]
        if sc <= 0.0:
            continue
        price = price_at(hour)
        if price is None:
            logger.warning('zone_priced_self_consumption: brak ceny dla godziny %s — fallback na średnią miesięczną', hour)
            return None
        kwh += sc
        pln += sc * price
    return round(kwh, 3), round(pln, 2)


def _incomplete_role(roles: dict) -> Optional[str]:
    """Nazwa roli bez danych albo z lukami ponad 5% dni, które mają inne role (np. encja dodana
    w połowie miesiąca). Ostatni dzień pomijany: w nocy falownik mógł jeszcze nic nie zapisać."""
    days = {name: {h[:10] for h in hours} for name, hours in roles.items()}
    expected = set(sorted(set().union(*days.values()))[:-1])
    for name, have in days.items():
        if not have or len(expected - have) > 0.05 * len(expected):
            return name
    return None


def battery_parts(
    produced_h: dict,
    exported_h: dict,
    charge_h: dict,
    discharge_h: dict,
    price_at: Callable[[str], Optional[float]],
) -> Optional[tuple]:
    """(PLN wartość rozładowania do domu, PLN doładowanie z sieci, kWh niesprzedane) albo None.
    W godzinie z ładowaniem mieszanym najpierw liczone jest PV: min(ładowanie, max(0, produkcja −
    eksport)). Rozładowanie do sieci (eksport ponad produkcję) nie ma wartości po cenie zakupu —
    odejmuje się od kWh niesprzedanych (ładowanie z PV − eksport z baterii; może być ujemne)."""
    if _incomplete_role({'produkcja': produced_h, 'eksport': exported_h,
                         'ładowanie': charge_h, 'rozładowanie': discharge_h}):
        return None
    value = grid = pv_kwh = 0.0
    for hour in sorted(set(charge_h) | set(discharge_h)):
        charge = charge_h.get(hour, 0.0)
        from_pv = min(charge, max(0.0, produced_h.get(hour, 0.0) - exported_h.get(hour, 0.0)))
        from_grid = charge - from_pv
        discharge = discharge_h.get(hour, 0.0)
        to_grid = min(discharge, max(0.0, exported_h.get(hour, 0.0) - produced_h.get(hour, 0.0)))
        discharge -= to_grid
        pv_kwh += from_pv - to_grid
        if discharge <= 1e-9 and from_grid <= 1e-9:
            continue
        price = price_at(hour)
        if price is None:
            logger.warning('battery_parts: brak ceny dla godziny %s — bez korzyści z baterii', hour)
            return None
        value += discharge * price
        grid += from_grid * price
    return round(value, 2), round(grid, 2), round(pv_kwh, 3)


def battery_effect(
    produced_h: dict,
    exported_h: dict,
    charge_h: dict,
    discharge_h: dict,
    price_at: Callable[[str], Optional[float]],
) -> Optional[float]:
    """Efekt baterii w PLN (może być ujemny): faktyczna oszczędność minus autokonsumpcja PV.

    Σ (prod − eksport + rozład. − ład.) × cena − Σ max(0, prod − eksport) × cena po sumie
    zbiorów godzin; brak godziny w roli = 0. None, gdy którakolwiek rola jest pusta albo ma luki
    w dniach (nieudany odczyt dałby fałszywy zysk albo stratę) lub brak ceny godziny z niezerową różnicą."""
    gap = _incomplete_role({'produkcja': produced_h, 'eksport': exported_h,
                            'ładowanie': charge_h, 'rozładowanie': discharge_h})
    if gap:
        logger.warning('battery_effect: niepełne dane godzinowe (%s) — efekt baterii bez wyceny godzinowej', gap)
        return None
    sc_h = hourly_sc(produced_h, exported_h)
    pln = 0.0
    for hour in sorted(set(produced_h) | set(exported_h) | set(charge_h) | set(discharge_h)):
        pv = produced_h.get(hour, 0.0) - exported_h.get(hour, 0.0)
        diff = pv + discharge_h.get(hour, 0.0) - charge_h.get(hour, 0.0) - sc_h.get(hour, 0.0)
        if abs(diff) < 1e-9:
            continue
        price = price_at(hour)
        if price is None:
            logger.warning('battery_effect: brak ceny dla godziny %s — efekt baterii bez wyceny godzinowej', hour)
            return None
        pln += diff * price
    return round(pln, 2)
