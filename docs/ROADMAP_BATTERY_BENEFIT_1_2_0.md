# 1.2.0 — korzyść z baterii względem sprzedaży nadwyżki

Cel: pozycja „Efekt baterii” bywa ujemna latem i nie mówi, czy bateria się opłaca. Nowy wskaźnik informacyjny:

    wartość rozładowania (cena godziny) − doładowanie z sieci (cena godziny) − (ładowanie z PV − eksport z baterii) × RCEm

W godzinie z ładowaniem mieszanym najpierw liczone jest PV: min(ładowanie, max(0, produkcja − eksport)).
NIE wchodzi do oszczędności ani ROI. Brak pełnych danych godzinowych lub RCEm → „—”.

Jeden etap, cel ok. 40 min:
- [ ] `sc_pricing.battery_parts` + testy; pola rekordu `battery_discharge_value_pln`, `battery_grid_charge_pln`, `battery_forgone_export_kwh`
- [ ] zapis w odczycie miesiąca i w przeliczeniu historii; chwilowy brak danych nie kasuje zapisanych składników
- [ ] panel: kafel, kolumna, wykres, opisy (1280 i 390 px)
- [ ] simplify → code-review → release 1.2.0 → aktualizacja dodatku → kontrola na żywo
- [ ] przeliczenie historii z panelu (najpierw symulacja; zmiana dotychczasowej kwoty = stop i pytanie)

Rollback: powrót do 1.1.0; kopia `historic.json.bak-<UTC>` z `/data`. Dochodzą wyłącznie nowe pola.
