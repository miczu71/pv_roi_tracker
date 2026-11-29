# pv_roi_tracker 0.62.0 — historia miesięczna: zakup w 3 strefach (G13)

## Kontekst
Tabela „Historia miesięczna” (`static/app.js::renderHistTable`) ma dwie kolumny: „Zakup szczyt” i „Zakup poza”
(`purchased_kwh_peak/offpeak`). Od 05.11.2026 taryfa to G13 (3 strefy). Backend skleja strefy:
`_ZONE_PEAK_METERS` = stary szczyt G12W + `g13_energia_morning_peak` + `g13_energia_evening_peak`,
`_ZONE_OFFPEAK_METERS` = stara dolina + `g13_energia_other` (`live_reader.py:69-81`). Rozbicie G13 jest już liczone
(`zone_kwh` z `_zone_kwh_from`, przekazywane do `_build_record`), ale nie trafia do rekordu, więc widać tylko
„szczyt” = przedpołudnie+popołudnie. Decyzja usera: **trzy kolumny stref**.

## Układ tabeli
Kolumny „Zakup szczyt / Zakup poza” zastępują trzy:
**„Szczyt przedpoł.” | „Szczyt popoł.” | „Poza szczytem”**
- G13: morning_peak | evening_peak | other.
- G12W (stare miesiące): szczyt → kolumna 1 z badge `G12W` (dymek: „cały szczyt G12W”), kolumna 2 „—”, poza → kol. 3.
- G11: jak dziś (całość w kol. 1 z badge G11).
- Miesiąc mieszany (listopad: G12W 1–4.11 + G13): kol. 1 = szczyt G12W + przedpoł., kol. 2 = popoł.,
  kol. 3 = dolina G12W + pozostałe; badge `G12W+G13` z dymkiem pełnego rozbicia.
- Wiersz sumy roku: sumy per kolumna (ta sama reguła).

## Zmiany
1. **`models.py`** — `MonthlyRecord.purchased_kwh_zones: Optional[dict] = None` (`{strefa: kWh}`, klucze jak
   `_ZONE_METER_ZONES`: `peak, offpeak, morning_peak, evening_peak, other`). `from_dict` już filtruje znane pola —
   stare rekordy wczytują się bez migracji.
2. **`live_reader.py::_build_record`** — z `zone_kwh` (już parametr) policz `purchased_kwh_zones`: niezerowe strefy
   przeskalowane do `imported` tą samą proporcją co dzisiejszy podział peak/offpeak (suma == `purchased_kwh`); bez
   `imported` — surowe. `peak/offpeak` bez zmian (używają ich arbitraż, faktury, `month_close`).
3. **`historic_store.py::reconcile_invoice`** — gdy faktura ma `imported_kwh_morning/evening/other` sumujące się do
   `imported_kwh` (±0,5) → strefy z faktury; inaczej przeskaluj strefy rekordu do `imported_kwh` (jak dziś peak/offpeak).
   Dodaj pole do `_RECONCILE_FIELDS`, `invoice_store._SNAPSHOT_FIELDS` (revert) i `rebase._MERGE_FIELDS` (przebudowa z LTS).
4. **`web.py` (~l. 534)** — w rekordzie API dodaj `purchased_kwh_zones`.
5. **`static/app.js::renderHistTable`** — funkcja `_purchaseCols(r)` → `[c1, c2, c3, badge]` według reguł wyżej;
   fallback na `purchased_kwh_peak/offpeak`, gdy brak `purchased_kwh_zones`. Nagłówki z tooltipami, sumy roczne.
   Etykiety stref z istniejącego `_G13_ZONES` (app.js, panel faktur).
6. **Zakładka Pompa ciepła** (zostaje, decyzja usera). Wycena zł jest już trójstrefowa (`hour_price_fn` →
   `main._hour_price`/`price_at`, stawki faktury G13), ale kWh z sieci dzieli się binarnie przez `_periods_peak_fn`
   (`tariff_zones.peak_fn`), więc „Sieć szczyt” = przedpoł.+popoł. Zmiana:
   - `heatpump.run_hours`: obok `is_peak_fn` opcjonalny `zone_fn(dt) -> strefa` (z `tariff_catalog.zone_for` +
     `tariff_history.tariff_on`, nowy helper `tariff_zones.zone_fn` obok `peak_fn`); wiersz dostaje `hp_grid_zone`.
   - Koszyki `_new_bucket/_add_hour/_finalize_bucket`: `kwh_grid_morning`, `kwh_grid_evening`; `kwh_grid_peak/offpeak`
     zostają (użyte w powiadomieniu `_format_heatpump_push_line` i sezonach).
   - `app.js` tabela miesięczna pompy i wykres `hpMonthlyChart`: te same 3 kolumny/serie i reguły G12W co historia.
   - Bez migracji: zadanie 05:45 przelicza wszystkie godziny z `/data/heatpump_hours.json`.
7. Wersja 0.62.0 (`config.yaml`), `CHANGELOG.md`.

Poza zakresem (zgłaszam, nie ruszam): eksport CSV (`web.py:1991`), wykres „szczyt vs poza” na stronie głównej
(`app.js:336`) i tabela magazynu (`app.js:2202`) zostają dwustrefowe. Add-on Heiko predictive ma 3 strefy od 0.21.1.

## Wykonanie
- Repo `~/dev/pv_roi_tracker`, gałąź `main`; pierwszy krok: kopia planu do `docs/PLAN_g13_history_zones.md`.
- Testy (TDD): `_build_record` — G13 strefy skalowane do importu, miesiąc mieszany, brak `zone_kwh`;
  `reconcile_invoice` — strefy z faktury G13 i skalowanie przy częściowej fakturze; revert snapshotu.
  `heatpump.run_hours` — godzina G13 popoł. trafia do `kwh_grid_evening`, suma 3 kolumn == sieć, G12W bez zmian.
  Pliki: `tests/test_live_reader_rebase.py`, `tests/test_historic_store.py`, `tests/test_invoice_store.py`,
  `tests/test_heatpump.py`.
- Komenda: `cd ~/dev/pv_roi_tracker/pv_roi_tracker && python -m pytest -q`.
- Potem `simplify` → `code-review` → `release` (dual-push wg `feedback_pv_roi_release_checklist.md`: ha-config +
  `~/dev`, `gh release create`, Supervisor update).

## Weryfikacja na żywo
- Po aktualizacji: Playwright na UI add-onu → Historia: listopad 2026 pokazuje 3 kolumny z badge `G12W+G13`, suma
  trzech == „Zakup łącznie” z API; październik i starsze: szczyt w kol. 1 + badge G12W, poza w kol. 3.
- Bieżący miesiąc (grudzień od 1.12) — czyste G13 bez badge.
- Pompa ciepła: listopad 2026 — 3 kolumny sieci sumują się do dotychczasowej „Sieć szczyt + dolina”; zł bez zmian
  względem 0.61.1 (porównanie z API przed/po).
- Uwaga: zamknięte miesiące dostaną `purchased_kwh_zones` dopiero po przebudowie z LTS / ponownej rekonsyliacji;
  bez tego listopad pokaże fallback (szczyt/poza). Sprawdzę, czy przebudowa (`rebase`) uruchamia się przy starcie,
  a jeśli nie — wywołam ją z UI/API po wydaniu (odwracalne: revert snapshotu).

## Rollback
Poprzednia wersja 0.61.1 przez Supervisor; nowe pole jest opcjonalne, stara wersja je ignoruje.
