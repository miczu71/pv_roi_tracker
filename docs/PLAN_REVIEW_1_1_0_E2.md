# PLAN E2 — bateria wyceniana godzinowo

Ścieżki względem `pv_roi_tracker/` w korzeniu repo. Paczka „ryzyko”: pieniądze i zapis historii.

Definicja: efekt baterii = Σ_h (prod − eksport + rozład. − ład.) × cena(h) − Σ_h max(0, prod − eksport) × cena(h).
Pierwszy składnik to (dom − import) × cena, czyli faktyczna oszczędność; drugi to obecna autokonsumpcja (bez zmian).
Pole `battery_arbitrage_savings_pln` i encja zachowują nazwy; wartość może być ujemna.

## Wykonawca

Pliki: `pv_roi_tracker/{sc_pricing,live_reader,models,sc_reprice,main,web}.py`, `pv_roi_tracker/static/{app.js,index.html}`,
testy (`test_sc_pricing*`, `test_live_reader_rebase.py`, `test_sc_reprice.py`, `test_web_sc_reprice.py`), README, CHANGELOG.

1. `sc_pricing.py`: `battery_effect(produced_h, exported_h, charge_h, discharge_h, price_at) -> Optional[float]`, po sumie
   zbiorów godzin; brak godziny w roli = 0. None przy pustej produkcji lub eksporcie, przy pustym ładowaniu ORAZ
   rozładowaniu, albo gdy brakuje ceny godziny o niezerowym bilansie.
2. `models.py`: `battery_pricing: Optional[str]` = `'hourly'` | `'monthly_rate'` | None (stare rekordy).
3. `live_reader.py`: cztery role pobierane raz na miesiąc przez `get_hourly_role_kwh` (produkcja i eksport nie dwa razy).
   `_build_record` dostaje gotowy efekt; None → dotychczasowa metoda i `'monthly_rate'`. Dotyczy
   `read_current_month` i `read_month_from_statistics`.
4. `sc_reprice.py`: liczy też efekt baterii i zapisuje dwa kolejne pola (`battery_arbitrage_savings_pln`,
   `battery_pricing`); raport per miesiąc: stara i nowa wartość obu pól, `delta_pln` = suma obu zmian. Miesiąc z fakturą:
   autokonsumpcja skalowana jak dziś, efekt baterii bez skalowania. Brak danych → pola bez zmian, a chwilowy brak nie
   degraduje `'hourly'`. Kopia, ponowny odczyt przed zapisem i idempotencja jak dziś.
5. `main.py`, porównanie r/r miesiąca do dziś (`_arb_cur`, `_arb_rate_yoy`): bieżący okres z rekordu bieżącego miesiąca,
   gdy `battery_pricing == 'hourly'`, inaczej dotychczasowo — obie strony porównania tą samą metodą.
6. Panel: `sc_reprice` ma dziś tylko API (`/api/historic/simulate-sc-reprice`, `/apply-sc-reprice`), brak przycisku. Dodać
   „Symuluj przeliczenie” z tabelą różnic i „Zapisz” (z potwierdzeniem, dostępne dopiero po symulacji), wzorem
   istniejącego przeliczenia kWh, jeśli takie UI jest. Adresy względne (Ingress).
7. `app.js`: etykieta „Efekt baterii” zamiast „Arbitraż”; warunki `> 0` ukrywające wartość → `!== 0`; wykres miesięczny,
   kaskada (waterfall) i tabele roczne pokazują też wartości ujemne; `renderCpiRealChart` sumuje miesiące `!== 0`, jak
   `real_total_savings`. Symulator baterii (`batArb`, `battery_sim`) bez zmian.
8. README: źródło i znaczenie; CHANGELOG po polsku, bez realnych kwot.

Testy: ładowanie w taniej i rozładowanie w drogiej strefie = zysk pomniejszony o straty; ładowanie z PV i rozładowanie po
tej samej cenie = ujemne straty; autokonsumpcja + efekt = Σ (dom − import) × cena; fallback i oznaczenia; `apply` zmienia
dokładnie cztery pola; idempotencja.

DONE: pełny zestaw zielony (baza po E1: 1839 passed, 23 skipped), `node --check`; symulacja na kopii danych zgodna
z niezależnym wyliczeniem miesięcznym (różnica < 1 zł na miesiąc niezafakturowany). Porównanie robi rodzic, nie worker.
NIE RÓB: bump wersji, commit, zapis produkcyjnej historii, zmiana wyceny autokonsumpcji, nazw encji i pól API.
