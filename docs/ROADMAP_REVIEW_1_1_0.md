# ROADMAP — poprawki po przeglądzie obliczeń (1.1.0)

Powód: przegląd 25.12.2026. Taryfy i oszczędności nominalne są poprawne (metoda dodatku różni się od niezależnego
wyliczenia godzinowego o ok. 1%). Błędne są wskaźniki pochodne, a dane CPI stoją od IV 2026.

| # | Błąd | Etap |
|---|---|---|
| 1 | GUS przeniósł plik CPI (`…__1.csv` → `…__3.csv`); dodatek czyta stary i dolicza stopę zakładaną | E1 |
| 2 | ROI realny: dawne oszczędności dzielone przez inflację zamiast mnożone, dotacja też pomniejszana | E1 |
| 3 | „vs obligacje”: po stronie PV wliczona dotacja, a obligacja startuje od wkładu już po dotacji | E1 |
| 4 | Rachunek bez PV: cały dom wyceniony średnią ceną importu, suma nie zgadza się z oszczędnościami | E1 |
| 5 | Energia z baterii wyceniana ceną godziny ładowania, nie zużycia; arbitraż jedną stawką | E2 |
| 6 | NPV/IRR: pominięty miesiąc uruchomienia, bieżący liczony jako 0 | E1 |

## E1 — wskaźniki (cel ok. 40 min) — ZROBIONE 25.12.2026 (1839 passed, 23 skipped; verifier: ACCEPT; commit E1 lokalnie w `main`, bez pusha do wydania)
Plan: `PLAN_REVIEW_1_1_0_E1.md`. Rollback: revert commitu; plik `/data/cpi_history.json` zostaje czytelny dla 1.0.0.

## E2 — bateria godzinowo (cel ok. 60 min) — ZROBIONE 25.12.2026 (1867 passed, 23 skipped; verifier: ACCEPT; commit `53f6b2b` lokalnie w `main`, bez pusha do wydania)
Symulacja na danych z panelu (tylko odczyt): bez skalowania do faktury różnica od niezależnego wyliczenia ≤ 0,01 zł w 6 sprawdzonych
miesiącach; w miesiącach z fakturą różnica pochodzi ze skalowania autokonsumpcji. Panel sprawdzony w przeglądarce na atrapie API.
Efekt baterii = Σ (produkcja − eksport + rozładowanie − ładowanie) × cena godziny − autokonsumpcja. Trafia do pola
`battery_arbitrage_savings_pln` (może być ujemny: straty baterii). Brak danych godzinowych → dotychczasowa metoda.
Historia: rozszerzone `sc_reprice` (symulacja, kopia, zapis). **Zapis historii uruchamia właściciel w panelu.**
Plan: `PLAN_REVIEW_1_1_0_E2.md`.
Rollback: revert; historia z kopii `historic.json.bak-*`.

## E3 — usprawnienia i wydanie (cel ok. 60 min) — ZROBIONE 25.12.2026 (1934 passed, 23 skipped; verifier: ACCEPT; wydanie `v1.1.0`)
Opcjonalny koszt i rok wymiany baterii oraz falownika w NPV/IRR (domyślnie 0). Oznaczenie G13s 2027: cena energii
z 2026. Potem `simplify` → `code-review` → `release` 1.1.0 → kontrola na żywo.
Rollback: poprzednia wersja dodatku z kopii Supervisora.

## Po wydaniu
- Pierwsza faktura za 2027: abonament policzony dokładnie raz.
- Latem: czy licznik przestawia strefy na czas letni (taryfa, pkt 2.2.10, dopuszcza oba warianty).

## Zamknięcie (25.12.2026)
- 1.1.0 działa na żywo. ROI nominalny i historia miesięcy bez zmian; ROI realny, inflacja, „vs obligacje”, NPV i IRR zmieniły się
  zgodnie z planem. Dane CPI sięgają XI 2026. Panel sprawdzony przy 1280 i 390 px, konsola bez błędów.
- Symulacja przeliczenia historii na żywo zgodna z wyliczeniem z E2 (trwa ok. 80 s). Zapis wykonany 2026-12-25 na prośbę właściciela:
  wynik zgodny z symulacją, bez pominiętych miesięcy, kopia `historic.json.bak-<UTC>` w `/data`.
- Po review doszły m.in.: horyzont NPV/IRR krótszy o nadmiarowy miesiąc, ochrona kwot poprawionych ręcznie, brak wyceny godzinowej
  baterii przy lukach w dniach, odrzucanie pliku CPI o krótszym zakresie.
- Zostawione, nie blokują: jeden nieudany odczyt HA pomija bieżący miesiąc do następnego odczytu (30 min; tak było też w 1.0.0);
  komunikat „bez pełnych danych godzinowych” wymienia też miesiące sprzed baterii; niepełna konfiguracja wymiany widoczna tylko
  w logu; autokonsumpcja bez kontroli luk w dniach eksportu.
