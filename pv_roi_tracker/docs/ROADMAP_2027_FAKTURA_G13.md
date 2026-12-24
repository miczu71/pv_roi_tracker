# PV ROI Tracker 1.0.0: cennik 2027, prognoza faktury, G13 do końca

## Context
Z listy propozycji dla pv_roi_tracker 0.66.0 wybrane zostały trzy:
1. **Nowy cennik po 1.01.** `web.py:_build_tariff_drift` porównuje ostatnią fakturę z cennikiem z dzisiaj, więc po 1.01 pokaże fałszywy baner. Przy czytaniu kodu wyszło też coś ważniejszego: w `web.py:latest_invoice_rates` faktura (warstwa 2) nadpisuje katalog bez względu na datę. Encje `pv_rate_*_gross` i `pv_fixed_*` zostałyby na stawkach 2026 do pierwszej faktury 2027 (ok. lutego). `pv_tariff_price`, której używa `energy_simulation.yaml`, liczy się z katalogu i nie jest dotknięta.
2. **Prognoza kwoty do zapłaty** następnej faktury: karta i sensor. Dziś jest tylko prognoza kosztu energii i użycia depozytu.
3. **G13 do końca:** wykres zakupu, eksport CSV i tabela magazynu mają jeszcze dwie strefy.

Kto korzysta: domownik w panelu add-onu i w HA. Wszystko liczy się samo, add-on niczego nie steruje.

## Wydanie
**Jedno wydanie 1.0.0** po E3 (decyzja usera), bez wydań pośrednich 0.66.1 / 0.67.0. Całość musi być na żywo przed 1.01.2027 ze względu na E1; gdyby E2 nie przeszedł backtestu, staję i pytam, co z terminem.

## Wykonanie (skill `roadmap`)
- Repo `~/dev/pv_roi_tracker`, gałąź `main`, worktree z `wt new`. Kod leży w `pv_roi_tracker/pv_roi_tracker/`.
- Pierwszy krok: ten plan do `pv_roi_tracker/docs/ROADMAP_2027_FAKTURA_G13.md`.
- Testy (z `pv_roi_tracker/`): `uv run --no-project --with pytest --with-requirements requirements.txt pytest`; kod przez `tdd`, konwencje z `addon-conventions`.
- Po edycji workera: `verifier`. Po każdym etapie poza ostatnim: `stage-end`.
- Wydania przez `release` (bump `config.yaml` i `__init__.py`, CHANGELOG, README, published). Przed każdym: `simplify`, `code-review`. Restart HA niepotrzebny.

## E1: nowy cennik po 1.01 (cel ok. 30 min, `sonnet-worker`)
- **Status: ZROBIONE 2026-12-24** (commit `5bcbeb6`; pełny pytest 1775 passed, 23 skipped; verifier APPROVE ×2).
  Dodatkowo: opłaty stałe miesiąca z fakturami częściowymi (`~cz~`) są sumowane. Na żywo 0.66.0 pokazuje dziś fałszywy
  dryf `fixed_net` 13.96 vs 34.91 (listopad: 2.32 + 18.62 + 13.96) — zniknie po wydaniu 1.0.0.
  Poza zakresem: `web._derive_tariff_changes` bierze opłaty stałe tylko z rekordu głównego (zgłosić w raporcie wydania).
Reguła: **cennik z okresu nowszego niż faktura wygrywa z fakturą.**
- `web.py:latest_invoice_rates`: warstwę faktury stosuj tylko wtedy, gdy początek okresu katalogu dla dziś (`module._period_info(day)[1]`, udostępniony publiczną metodą w `tariff_module.py`) nie jest późniejszy niż koniec okresu faktury (`invoice_store._period_range`; bez okresu: koniec miesiąca z klucza). Warstwa ręcznych korekt bez zmian.
- `web.py:_build_tariff_drift`: stawki porównawcze (`legacy_rates`, `_g13_catalog_rates`) bierz na datę końca okresu faktury zamiast na dziś.
- Testy (`_today`): faktura 2026 i dziś 2027-01-02 → stawki 2027, brak dryfu; faktura 2027 → nadpisuje; dziś w tym samym okresie → jak dotąd.
- Rollback całego wydania: instalacja 0.66.0 / revert commitów.

## E2: prognoza kwoty do zapłaty (cel ok. 60 min, `sonnet-worker`, ryzyko: pieniądze)
- **Status: ZROBIONE 2026-12-24** (commit `0f6b895`; pełny pytest 1796 passed, 23 skipped; verifier APPROVE).
  Backtest 13 faktur 2025-10…2026-10: mediana błędu 0,64% (kryterium ≤5%); jedyny duży rozjazd 2026-01 (26%, zmiana cen).
  Do raportu wydania (nieblokujące): opłata handlowa (dziś 0) i G13s nie są modelowane w fixed; styczeń 2027 liczy
  energię ceną z faktury 2026 (ceny energii 2027 bez zmian); na karcie kwota depozytu pojawia się dwa razy.
  Do sprawdzenia na żywo: karta desktop/390 px, `entity_id` sensora (założone `sensor.pv_roi_tracker_next_invoice_amount`).
- Nowy czysty moduł `invoice_forecast.py`: `amount_due = energy_cost_proj − used + dystrybucja_zmienna + opłaty_stałe`.
  - `energy_cost_proj`, `used`, kWh i miesiąc z `deposit.next_invoice` (`deposit.py:_next_invoice`; logika depozytu bez zmian, dokłada tylko `kwh` do wyniku).
  - Dystrybucja i opłaty stałe z `tariff_module` (`tc.rates_per_kwh`, `fixed()`, `vat`) na okres prognozowanego miesiąca, więc od stycznia stawki 2027.
  - Podział na strefy: `purchased_kwh_zones` rekordu, potem peak/offpeak. Gdy brak danych → `None`, nigdy 0.
- `main.py`: dołącz do `next_invoice` pola `distribution_proj`, `fixed_proj`, `amount_due_proj`; `_deposit_sensor_values` + `publisher.py`: sensor „PV Next Invoice Amount” (PLN; faktyczne `entity_id` sprawdzić po publikacji).
- `static/app.js`, karta „Następna faktura”: kwota na górze, pod nią rozbicie i depozyt, oznaczenie „szacunek”. Wpis w tabeli encji w UI i README.
- **Kryterium (backtest przed końcem E2):** dla ostatnich ≥6 pełnych faktur, z rzeczywistymi kWh i `deposit_used`, mediana błędu kwoty ≤ 5%. Dane: `secret-run ha -- ha-addon pv_roi_tracker GET api/data`. Niespełnione → staję i pokazuję rozjazdy.

## E3: G13 do końca, potem wydanie 1.0.0 (cel ok. 40 min, `haiku-worker`)
- **Status: ZROBIONE 2026-12-24** (commit `3381326`; verifier APPROVE).
- Wykres „Produkcja i zakup z sieci” (`app.js:renderProdChart`): trzy serie zakupu przez istniejące `_purchaseCols(r)`; tytuł w `index.html`.
- CSV (`web.py:export_csv`): kolumny „Zakup szczyt / poza” **zastąpione** trzema strefami, z tym samym podziałem co `_purchaseCols` (mały helper w Pythonie z testem).
- Magazyn +5 kWh: `battery_sim.simulate_s1` dostaje `zone_fn` (z `main.py:_periods_fns`, wzorzec `hp_grid_evening` w `heatpump.py`) i nowe pole `disch_evening_kwh` jako podzbiór `disch_peak_kwh`; kwoty bez zmian. Tabela w `app.js`: szczyt przedpoł. / popoł. / poza.

## Zamknięcie (2026-12-24)
- **Wydane 1.0.0** (porządki `3731826`, poprawki z review `d0e1cea`, wersja `e4427e9`); pytest 1813 passed, 23 skipped.
- Na żywo: 1.0.0 uruchomione, `tariff_drift` puste, `sensor.pv_roi_tracker_pv_next_invoice_amount` = 663.1, karta i wykres w przeglądarce (desktop i 390 px, konsola bez błędów), CSV z trzema strefami, `disch_evening_kwh` > 0 w 2026-11/12.
- Niesprawdzone na żywo: porównanie kwot w tabeli magazynu sprzed i po zmianie (brak zrzutu „przed”; pilnują tego testy).
- Otwarte (nie blokują): opłata handlowa w prognozie pokrywana depozytem i skalowana na kWh (dziś 0); `web._derive_tariff_changes` czyta tylko rekord główny; w G11/G12w cały szczyt trafia do serii „szczyt przedpoł.”.

## Weryfikacja
- Pełny pytest raz na koniec każdego wydania.
- Na żywo po 1.0.0: wersja w panelu, `GET api/data` → `tariff_drift` puste, encje `pv_rate_*` bez zmian (do 31.12 obowiązuje ten sam okres). Zachowanie po 1.01 dowodzą tylko testy z podstawioną datą.
- Na żywo dalej: nowa encja z liczbą, karta i wykres w przeglądarce (desktop i 390 px, konsola bez błędów), nagłówek pobranego CSV, `disch_evening_kwh` > 0 w listopadzie/grudniu, a kwoty w tabeli magazynu jak przed zmianą.
- Po 1.01 (poza tą roadmapą, w notatce pamięci): stawki 2027 w encjach; pierwsza faktura 2027 vs prognoza.
