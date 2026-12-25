# PLAN E3 — koszt wymiany baterii i falownika, oznaczenie G13s 2027

Ścieżki względem `pv_roi_tracker/` w korzeniu repo. Wymóg liczbowy: przy opcjach domyślnych (0) wszystkie pola
`RoiResult` i wynik `forecast_lifetime` bez zmian. `roi_pct`, `total_savings`, `total_return` i daty spłaty
nie zależą od kosztów wymiany nigdy.

## Wykonawca (paczka „ryzyko”: pieniądze)

Pliki: `config.yaml` (tylko opcje i schema), `run.sh`, `pv_roi_tracker/{roi,main,web,tariff_job}.py`,
`pv_roi_tracker/tariffs/tauron.json`, `pv_roi_tracker/static/{app.js,index.html}`, `tests/test_roi.py`, `tests/test_main.py`,
`tests/test_tariff_job.py`, `tests/test_tariff_catalog.py`, `../README.md`, `../CHANGELOG.md`. Test najpierw.

### 1. Opcje
- `battery_replacement_cost: 0.0`, `battery_replacement_year: 0`, `inverter_replacement_cost: 0.0`,
  `inverter_replacement_year: 0`; schema `float(0,)?` i `int(0,2100)?`. Koszt brutto w dzisiejszych złotych, rok kalendarzowy.
- `run.sh`: eksport `BATTERY_REPLACEMENT_COST` itd., brak wartości → `0`.
- `main.py`: czysta funkcja modułowa `replacement_costs(items)` dla krotek `(nazwa, koszt, rok)` → lista
  `(rok, koszt)`; pozycja wchodzi, gdy koszt > 0 i rok > 0. Podany tylko jeden z dwóch → `logger.warning` z nazwą i pominięcie;
  oba 0 → pominięcie bez logu. Wynik liczony raz przy imporcie jako `REPLACEMENTS`.
- `_roi_kwargs()` dostaje `replacements=REPLACEMENTS`; wywołanie `roi.calculate` w cyklu odpytywania (te same argumenty
  wypisane ręcznie) zamienić na `**_roi_kwargs()`. `forecast_lifetime` też dostaje `replacements`.

### 2. `roi.py`
- `calculate(..., replacements=())`, `forecast_lifetime(..., replacements=())`, `_build_lifetime_cashflows(..., replacements=())`.
- Koszt odejmowany w styczniu podanego roku: indeks `(rok − rok uruchomienia) × 12 + 1 − miesiąc uruchomienia`; liczy się
  tylko `0 < indeks < len(cfs)`. Rok miniony liczy się tak samo (wymiana już zrobiona). Bez degradacji, `z` i `cv`.
  Wspólna funkcja na indeks, bez kopii warunku.
- `RoiResult`: `replacements_applied` i `replacements_ignored` (listy `{'year', 'cost'}`, domyślnie puste). Ignorowane =
  poza horyzontem albo nie później niż uruchomienie. Bez daty uruchomienia obie puste.
- `_irr`: koszt większy niż wpływy może wyprowadzić Newtona poza dziedzinę: `ZeroDivisionError`/`OverflowError`
  oraz krok do `r ≤ −1` → `None`, nigdy wyjątek (błąd zatrzymałby cały cykl).
- Docstringi zaktualizować. Spłata (`_walk_payback`) bez kosztów wymiany — napisać to w docstringu `calculate` albo przy polu.

### 3. `web.py`, `static/`
- `summary`: `replacements_applied`, `replacements_ignored`.
- `app.js`, kafel NPV: podpis „stopa dyskontowa 4%” + „, z wymianą: RRRR −kwota” (kolejne po przecinku) albo „, bez kosztów
  wymiany baterii i falownika”; ignorowane: „, poza horyzontem: RRRR”. Kafel IRR bez zmian. Zakładka prognozy wieloletniej:
  krótki dopisek o koszcie wymiany tylko wtedy, gdy `replacements_applied` niepuste.
- Tabela opcji w pomocy: cztery nowe wiersze; opis prognozy 25 lat: zdanie o kosztach wymiany, spłata ich nie zawiera.

### 4. G13s 2027
- `tauron.json`, okres `2027-01-01`, w `override`: `"tariff_notes": {"G13s": "cena energii i opłata handlowa z 2026, brak cennika 2027"}`.
  Stawek nie ruszać.
- `tariff_job.py`: payload `tariff_notes` = lista `{'tariff', 'from', 'to', 'note'}` z rozwiniętych okresów katalogu
  (tylko okresy z `tariff_notes`), sortowana po `from`.
- `index.html`/`app.js`: w symulatorze taryf akapit klasy `tsim-variant-note` bezpośrednio nad `#tsimBest`, widoczny gdy lista
  niepusta: „G13s od 01.2027: cena energii i opłata handlowa z 2026, brak cennika 2027.” Tekst z danych, przez `_esc`.
  Brak pola w starym zapisanym wyniku → akapit ukryty, bez błędu.

### 5. Dokumenty
README: cztery opcje, dopisek przy `npv`, `irr_pct` i „Prognoza 25 lat”. CHANGELOG `[Unreleased]` → „Dodane”. Bez realnych kwot.

### Testy
- domyślne i `replacements=()` → identyczny `RoiResult`; koszt K w roku Y obniża NPV dokładnie o `K/(1+r/12)^indeks` i obniża
  IRR; `roi_pct`, daty spłaty bez zmian; dwa koszty w tym samym roku sumują się;
- rok miniony po uruchomieniu wliczony; rok uruchomienia, wcześniejszy i poza horyzontem → `ignored`, NPV bez zmian;
- ogromny koszt → `irr_pct` liczba lub None, bez wyjątku; prognoza: suma skumulowana od roku Y niższa o K w P10, P50 i P90;
- `replacement_costs`: komplet, sam koszt, sam rok, zera; payload `tariff_notes` z prawdziwego katalogu.

Komenda (w katalogu `pv_roi_tracker/` worktree, najpierw `mkdir -p /dev/shm/pvroi_e3`): `PYTHONDONTWRITEBYTECODE=1 uv run
--no-project --with-requirements requirements.txt --with pytest --with pytest-xdist python -m pytest tests -q -n 8
-p no:cacheprovider --basetemp=/dev/shm/pvroi_e3/t`. Baza: 1867 passed, 23 skipped.

DONE: pełny zestaw zielony, test z każdego punktu; `node --check` na `app.js`; `sh -n run.sh`.
NIE RÓB: bump wersji, commit, zmiany stawek w `tauron.json`, zmiany `live_reader.py`, `sc_reprice.py`, `publisher.py`,
usuwanie lub osłabianie testów (test sprzeczny z nową definicją popraw i wymień w raporcie z uzasadnieniem).
