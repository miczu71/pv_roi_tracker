# 1.2.0 — korzyść z baterii względem sprzedaży nadwyżki

Cel: pozycja „Efekt baterii” bywa ujemna latem i nie mówi, czy bateria się opłaca. Nowy wskaźnik informacyjny:

    wartość rozładowania (cena godziny) − doładowanie z sieci (cena godziny) − (ładowanie z PV − eksport z baterii) × RCEm

W godzinie z ładowaniem mieszanym najpierw liczone jest PV: min(ładowanie, max(0, produkcja − eksport)).
NIE wchodzi do oszczędności ani ROI. Brak pełnych danych godzinowych lub RCEm → „—”.

Jeden etap, cel ok. 40 min:
- [x] `sc_pricing.battery_parts` + testy; pola rekordu `battery_discharge_value_pln`, `battery_grid_charge_pln`, `battery_forgone_export_kwh`
- [x] zapis w odczycie miesiąca i w przeliczeniu historii; chwilowy brak danych nie kasuje zapisanych składników
- [x] panel: kafel, kolumna, wykres, opisy (1280 i 390 px)
- [x] simplify → code-review → release 1.2.0 → aktualizacja dodatku → kontrola na żywo
- [x] przeliczenie historii z panelu (najpierw symulacja; zmiana dotychczasowej kwoty = stop i pytanie)

Rollback: powrót do 1.1.0; kopia `historic.json.bak-<UTC>` z `/data`. Dochodzą wyłącznie nowe pola.

**Zamknięte 2026-12-25.** Wydanie v1.2.0 na żywo; testy 1945 passed, 23 skipped; panel 1280 i 390 px bez błędów w konsoli.
Przeliczenie historii: żadna dotychczasowa kwota się nie zmieniła, doszły tylko trzy nowe pola w 23 miesiącach
(01.2025–11.2026). Wcześniejsze miesiące nie mają pełnych danych godzinowych i pokazują „—”.

Odchylenia od planu:
- wzór po przeglądzie kodu odejmuje od utraconej sprzedaży eksport z baterii (stąd `battery_forgone_export_kwh`);
- `simplify` nie był uruchomiony jako osobny krok — duplikację sprawdził code-review;
- bieżący miesiąc pokazuje „—”, dopóki PSE nie opublikuje RCEm.

Bez testu: pole `battery_benefit` w `/api/data` (sprawdzone na żywo).
