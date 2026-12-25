# PLAN E1 — CPI, ROI realny, obligacje, rachunek, przepływy

Ścieżki względem `pv_roi_tracker/` w korzeniu repo. Wymóg liczbowy: `roi_pct`, `total_savings` i `total_return`
nie zmieniają się w tym etapie.

## Wykonawca (paczka „ryzyko”: pieniądze)

Pliki: `pv_roi_tracker/{cpi_fetcher,roi,web}.py`, `pv_roi_tracker/static/{app.js,index.html}`, `tests/test_cpi_fetcher.py`
(nowy), `tests/test_roi.py`, w razie potrzeby istniejący test web, `../README.md`, `../CHANGELOG.md`. Test najpierw.

### 1. `cpi_fetcher.py`
- `_CPI_PAGE_URL` = `https://stat.gov.pl/obszary-tematyczne/ceny-handel/wskazniki-cen/wskazniki-cen-towarow-i-uslug-konsumpcyjnych-pot-inflacja-/miesieczne-wskazniki-cen-towarow-i-uslug-konsumpcyjnych-od-1982-roku/`;
  `_CPI_CSV_URL` = dotychczasowy adres z `__3.csv` (ostatni znany).
- `_find_csv_url(html) -> Optional[str]`: `href` pasujący do
  `/download/…miesieczne_wskazniki_cen_towarow_i_uslug_konsumpcyjnych_od_1982_roku….csv` (nie `.xlsx`); wynik zawsze
  na `https://stat.gov.pl` — href z innym hostem odrzucić.
- `_fetch_mom()`: strona → link → CSV. Błąd strony albo brak linku → `logger.warning` i `_CPI_CSV_URL`. Znaleziony
  plik pusty lub błędny → też próba `_CPI_CSV_URL`. Parsowanie CSV wydzielić do `_parse_mom(text)` bez zmian logiki.
- `_do_refresh()`: gdy nowy indeks kończy się wcześniej niż obecny w pamięci → ostrzeżenie, bez podmiany i zapisu.
- `_save_cache` dopisuje `"schema": 2`; `bootstrap()` pomija odświeżenie tylko dla `schema == 2` i wieku ≤ 35 dni
  (stary plik jest nadal ładowany do pamięci, ale wymusza jedno pobranie).
- `estimated_from(today_ym) -> Optional[str]`: gdy ostatni miesiąc indeksu jest starszy niż 3 miesiące względem
  `today_ym`, zwraca pierwszy brakujący miesiąc `RRRR-MM`; inaczej `None` (też dla pustego indeksu).
- `coverage_desc(today_ym=None)`: jak dziś; gdy `estimated_from` ≠ None → `GUS (min..max, szacunek od RRRR-MM)`.
  `_apply_index` loguje ostrzeżenie w tym samym przypadku. Pusty indeks nadal „flat fallback”.
- Docstring modułu i `get_deflator`: dzielenie przez wynik przelicza kwotę z `to_ym` na złote z `from_ym`
  (nie odwrotnie). Logika `get_deflator` bez zmian.

### 2. `roi.py`
- `month_bills(r) -> Optional[tuple[float, float]]` = (bez PV, z PV); None przy `consumed_kwh` ≤ 0 lub cenie ≤ 0.
  z PV = zakup × cena − przychód; bez PV = z PV + `_msav(r)`. Używają jej `bill_comparison` i `web.py` (pola
  `bill_without_pv`/`bill_with_pv`). Docstring zaktualizować.
- ROI realny w złotych z miesiąca uruchomienia: `real_sav` = Σ po wszystkich `records` (z bieżącym) z `_msav ≠ 0`:
  `_msav(r) / get_deflator(comm_ym, (r.year, r.month), inflation)`; dotacja i inwestycja bez przeliczenia.
  Przy zerowej inflacji `real_roi_pct == roi_pct`.
- `counterfactual_delta` = `total_savings` − wartość obligacji.
- `inflation_src = _cpi.coverage_desc(today_ym)`.
- `_build_lifetime_cashflows`: element 0 = −wkład + oszczędności miesiąca uruchomienia; bieżący miesiąc =
  prognoza (średnia × czynnik sezonowy × (1 + z·cv), bez degradacji, ≥ 0), także gdy uruchomienie jest w bieżącym
  miesiącu. Długość wektora bez zmian. Docstring zaktualizować.

### 3. `web.py`, `static/`
- `cpi_deflator` w rekordzie = `get_deflator(miesiąc uruchomienia, miesiąc rekordu, _infl)`; bez daty uruchomienia 1.0.
  Komentarz obok poprawić.
- `app.js`: wykres i `index.html` — „Realne (zł z daty uruchomienia, CPI GUS)” zamiast „dzisiejsze zł”; kafel ROI
  realny: podpis „w zł z daty uruchomienia, po inflacji X% (GUS)”; „vs Obligacje 10Y”: „gotówka z PV do dziś vs
  obligacja 5,5%, bez wartości instalacji”. Opisy w tabeli encji w pomocy zgodnie z nową definicją. Gdy
  `inflation_source` zawiera „szacunek od”, kafel ROI realny też to pokazuje.

### 4. Dokumenty
- README: notatki przy `real_total_savings`, `real_roi_pct`, `vs_bond_delta`. CHANGELOG `[Unreleased]` → „Naprawione”,
  po polsku, bez realnych kwot; zaznaczyć skokową zmianę wartości `vs_bond_delta` i `real_roi_pct`.

### Testy (seamy: publiczne funkcje modułów, sieć zamockowana)
- link `__3.csv` znaleziony w HTML obok `.xlsx`; obcy host odrzucony; brak linku i błąd strony → adres zapasowy;
- cache bez `schema` wymusza pobranie, ze `schema: 2` i świeży — nie; krótszy indeks nie podmienia dłuższego;
- `estimated_from`: luka 3 miesiące → None, 4 → pierwszy brakujący miesiąc;
- ROI realny = nominalny przy zerowej inflacji, niższy przy dodatniej; dawne oszczędności ważą więcej niż późniejsze;
- obligacje bez dotacji; suma `bill_comparison.total_saved` = suma `_msav` miesięcy z danymi;
- element 0 i bieżący miesiąc w przepływach.
Test z mocowanym CPI nie może zależeć od globalnego `_index` innych testów.

Komenda (w katalogu `pv_roi_tracker/` worktree): `PYTHONDONTWRITEBYTECODE=1 uv run --no-project --with-requirements
requirements.txt --with pytest --with pytest-xdist python -m pytest tests -q -n 8 -p no:cacheprovider
--basetemp=/dev/shm/pvroi_e1/t`. Baza: 1813 passed, 23 skipped.

DONE: pełny zestaw zielony, nowe testy z każdego punktu; `node --check` na `app.js`.
NIE RÓB: bump wersji, commit, zmiany `live_reader.py`, `sc_reprice.py`, `main.py`, `publisher.py`, `tariffs/`,
usuwanie lub osłabianie testów (test sprzeczny z nową definicją popraw i wymień w raporcie z uzasadnieniem).
