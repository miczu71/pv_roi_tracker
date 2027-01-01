# Changelog

All notable changes to this project will be documented in this file.

## 1.4.1 — 2027-01-01

- G13s w 2027: opłata handlowa 29,50 zł brutto miesięcznie (wcześniej 23,49), według tabeli Tauron 10.2026. Ceny energii bez zmian.

## 1.4.0 — 2026-12-27

- Wyliczenie faktury to tabela z porównaniem do faktur za ten sam miesiąc rok wcześniej.
- Prognozy są zapisywane i oceniane po fakturze: nowy kafel „Prognoza a faktura” i zakładka „Trafność prognoz” (błąd składników, wykres, wnioski). Przeszłe miesiące są odtworzone i oznaczone.
- Sposób liczenia zużycia i ceny wybiera się sam, gdy inna metoda myli się wyraźnie mniej; przełącznik „Zawsze po staremu”.
- Powiadomienie o trafności po każdej nowej fakturze (`notify.kacper`).
- Poprawka: nieudane powiadomienie o fakturach taryf nie jest już uznawane za wysłane.

## 1.3.0 — 2026-12-27

- Na górze panelu kafelek z przewidywaną fakturą za miesiąc; kliknięcie rozwija pełne wyliczenie (zużycie, energia, dystrybucja po strefach, opłaty stałe, depozyt).
- Obok kafelek z szacowanym stanem depozytu (zastępuje dawne „Saldo depozytu”).
- Na wierzchu 8 kafelków, pozostałe pod „Więcej” w czterech grupach; panel pamięta, czy sekcja była rozwinięta.
- `/api/data`: prognoza faktury zawiera dodatkowo składniki wyliczenia. Kwoty i encje bez zmian.

## 1.2.0 — 2026-12-25

- Nowy wskaźnik „Korzyść z baterii” (kafel, kolumna w tabeli miesięcznej, wykres): ile bateria dała względem sprzedaży zmagazynowanej nadwyżki po RCEm. Nie wchodzi do oszczędności ani ROI.
- Czytelniejszy opis „Efektu baterii”: ujemna wartość nie oznacza, że bateria przynosi stratę.
- Aby uzupełnić historię: Ustawienia → „Przeliczenie historii”.

## [1.1.0] — 2026-12-25

### Zmienione
- Bateria wyceniana godzina po godzinie: „efekt baterii” to różnica między faktyczną oszczędnością
  (zużycie domu minus import, po cenie godziny) a autokonsumpcją PV. Obejmuje straty, więc **może być ujemny**.
  Nazwy pola i encji `battery_arbitrage_savings` bez zmian; **po przeliczeniu historii wartość zmieni się skokowo.**
  Gdy brakuje danych godzinowych (także części miesiąca) lub ceny, działa dawna metoda (stawki miesiąca).
- Panel: etykieta „Efekt baterii” zamiast „Arbitraż”, wartości ujemne widoczne na wykresach i w tabelach.

### Dodane
- Ustawienia → „Przeliczenie historii”: „Symuluj przeliczenie” z tabelą różnic i „Zapisz” (kopia przed zapisem).
- Opcje kosztu i roku wymiany baterii oraz falownika. Obniżają NPV, IRR i prognozę 25 lat; nie zmieniają
  ROI, sum oszczędności ani daty spłaty. Domyślnie 0 (bez zmian w wynikach).
- Symulator taryf: informacja, że G13s od 2027 ma cenę energii i opłatę handlową z 2026.

### Naprawione
- Kwoty oszczędności poprawione ręcznie są oznaczane i nie nadpisuje ich „Przeliczenie historii”, rebase, faktura ani
  automatyczna naprawa miesiąca; do wyceny automatycznej wraca ponowny odczyt miesiąca. **Poprawki sprzed 1.1.0 nie mają
  oznaczenia**, więc przed „Zapisz” sprawdź je w tabeli symulacji.
- „Zapisz” pomija miesiąc zmieniony w trakcie przeliczania (np. zapisaną fakturą) i mówi o tym w komunikacie.
- Porównanie r/r do dziś: efekt baterii obu lat z tych samych dni, bez niepełnego dnia bieżącego.
- Najlepszy i najsłabszy miesiąc uwzględniają efekt baterii.
- Dane CPI: GUS zmienił nazwę pliku — adres CSV jest teraz czytany ze strony publikacji (z adresem zapasowym).
  Plik obejmujący krótszy okres (z początku lub końca) nie nadpisuje dłuższej historii, a przestarzałe dane są oznaczane „szacunek od RRRR-MM”.
- ROI realny liczony w złotych z miesiąca uruchomienia: dawniejsze oszczędności ważą więcej, dotacja nie jest
  pomniejszana, bieżący miesiąc jest wliczony. **Wartość `real_roi_pct` i `real_total_savings` zmieni się skokowo.**
- „vs Obligacje”: po stronie PV same oszczędności, bez dotacji (obligacja startuje od wkładu po dotacji).
  **Wartość `vs_bond_delta` zmieni się skokowo** (spadnie o kwotę dotacji).
- Rachunek bez PV to rachunek z PV plus oszczędności miesiąca, więc suma zgadza się z oszczędnościami.
- NPV/IRR: uwzględniony miesiąc uruchomienia; bieżący miesiąc liczony prognozą zamiast zera.

## [1.0.0] — 2026-12-24

### Dodane
- Prognoza kwoty do zapłaty następnej faktury: karta „Następna faktura” (energia, dystrybucja, opłaty stałe,
  minus depozyt; oznaczona jako szacunek) i nowa encja `sensor.pv_roi_tracker_pv_next_invoice_amount`
  („PV Next Invoice Amount”, PLN). Na 13 fakturach 10.2025–10.2026 mediana błędu 0,64%.
- Magazyn +5 kWh: rozładowanie w tabeli w trzech strefach (szczyt przedpoł., popoł., poza szczytem).

### Zmienione
- Cennik z okresu nowszego niż ostatnia faktura wygrywa z fakturą (po 1.01 encje stawek przechodzą na 2027 bez
  czekania na pierwszą fakturę); baner rozjazdu porównuje fakturę z cennikiem z jej okresu.
- Wykres zakupu z sieci i eksport CSV mają trzy strefy. **CSV:** kolumnę „Zakup szczyt kWh” zastępują
  „Zakup szczyt przedpol. kWh” i „Zakup szczyt popol. kWh”.

### Naprawione
- Miesiąc rozliczony kilkoma fakturami: opłaty stałe są sumowane z części.
- Fałszywy baner rozjazdu opłat stałych za listopad 2026.

## [0.66.0] — 2026-12-24

### Dodane
- Cennik Tauron na 2027 (taryfy zatwierdzone przez Prezesa URE 17.12.2026, obowiązują 1.01–31.12.2027): nowe stawki
  dystrybucji, opłaty jakościowej, OZE, kogeneracyjnej, sieciowej stałej i abonamentu (7,07 zł/mies. netto).
  Ceny energii bez zmian. G13s ma stawki dystrybucji 2027; cena energii i opłata handlowa zostają z 2026
  jako niepotwierdzone.

### Zmienione
- Pozycja „Abonament dystrybucyjny” nazywa się teraz „Abonament” (w 2027 jest częścią taryfy sprzedaży).

## [0.65.0] — 2026-12-12

### Dodane
- Faktury → Depozyt: karta „Symulacja depozytu w Tauronie” — następna faktura (ile depozytu zdejmie i ile zostanie),
  bilans sezonu od ostatniego zimowego wyzerowania, tabela cienia (symulacja wobec faktur) i dzienna linia salda
  („W Tauronie” i „Wypracowane”) za 12 miesięcy. Wartości z niepublikowanej jeszcze ceny są oznaczone jako szacunek
  albo niepełne.
- Trzy sensory: `sensor.pv_roi_tracker_pv_deposit_next_invoice_use`, `..._pv_deposit_after_next_invoice`,
  `..._pv_deposit_month_accrual_est` (PLN).
- `/api/data` → `deposit.shadow`, `deposit.next_invoice`, `deposit.season`, `deposit.daily`.

### Naprawione
- Miesiąc z kilkoma fakturami (np. po zmianie taryfy) zdejmuje z księgi depozytu sumę ze wszystkich faktur, a nie
  tylko z jednej; saldo modelu było przez to zawyżone.
- Kafel „Saldo depozytu” w podsumowaniu faktur pokazuje saldo, a pod nim kwotę zdjętą w ostatnim miesiącu.

## [0.64.2] - 2026-12-05

- Ikona w pasku bocznym HA: `fav:solar-power` zamiast `mdi:solar-power-variant`. Wymaga własnego zestawu ikon `fav:` w Home Assistant; bez niego pozycja menu nie ma ikony.

## [0.64.1] — 2026-12-05

### Naprawione
- Eksport faktur Tauron: gdy kwoty z zaimportowanych rekordów nie uzgadniają się z brutto z eBOK, kwota przelewu
  pochodzi z blankietu „Do zapłaty” w lokalnym PDF (jeśli jest niższa od brutto; przy kilku blankietach zostaje brutto), zamiast samego brutto.

## [0.64.0] — 2026-12-04

### Dodane
- Opcja `payment_reminders` (domyślnie włączona): wyłączenie pushy o terminie płatności faktur z eBOK, np. gdy
  pilnuje ich Budżet. Pasek płatności, rozbieżności wpłat i błędy eBOK działają bez zmian.

## [0.63.0] — 2026-12-04

### Dodane
- Eksport faktur Tauron do `/share/faktury/tauron` (`faktury.json` + PDF-y) dla magazynu faktur w Budżecie:
  po synchronizacji eBOK, po dodaniu, usunięciu i treningu faktury oraz przy starcie. Kwota to kwota przelewu
  (po depozycie prosumenckim), `brutto` osobno, gdy się różni.
- Synchronizacja eBOK dociąga brakujące PDF-y (do 15 na przebieg). Błąd logowania lub sieci kończy pobieranie,
  wcześniej nieudane dokumenty idą na koniec kolejki.
- Zadanie `invoice_feed` w stanie add-onu.

### Zmienione
- Gdy po ponownym logowaniu eBOK nadal zwraca stronę logowania, nie ma kolejnych prób z innym `docMode`.

## [0.62.0] — 2026-11-29

### Dodane
- Historia miesięczna: zakup w trzech kolumnach — „Szczyt przedpoł.”, „Szczyt popoł.”, „Poza szczytem” (taryfa G13),
  zamiast „Zakup szczyt / Zakup poza”. Starsze miesiące mają cały szczyt w pierwszej kolumnie (etykieta G12W),
  miesiąc mieszany ma etykietę G12W+G13.
- Zakładka Pompa ciepła: pobór z sieci w tabeli i na wykresie w tych samych trzech strefach.
- API `/api/data`: `records[].purchased_kwh_zones`; pompa ciepła: `kwh_grid_evening`, `hours_3zone`.

### Zmienione
- Rekonsyliacja faktur zapisuje podział na strefy (także z dwóch faktur w jednym miesiącu); `purchased_kwh_peak/offpeak`
  są wtedy zgodne ze strefami.
- Gdy liczniki stref pokrywają mniej niż 90% importu, podział na strefy nie jest zapisywany (ostrzeżenie w logu).

Bez zmian: eksport CSV (kolumny), wykres „szczyt vs poza” na stronie głównej, tabela magazynu.

## [0.61.1] — 2026-11-25

### Naprawiono
- **Widok faktur: szczegóły dla każdej faktury miesiąca rozliczonego kilkoma fakturami.** Wiersze „FAKTURA 1/2…” (części miesiąca) były nieklikalne i bez rozwinięcia — szczegóły (sprzedaż energii, dystrybucja, opłaty stałe, depozyt, import/eksport per strefa, ostrzeżenia parsera) miała tylko ostatnia faktura. Teraz każda część rozwija się po kliknięciu i ma przyciski „↻ PDF” oraz „Trenuj”.

## [0.61.0] — 2026-11-25

### Dodano
- **Stawki stref G13 z faktury jako bieżące stawki (jak G12W dla szczytu/poza szczytem).** Stawki brutto stref z najnowszej faktury G13 obowiązują od jej okresu dalej, aż przyjdzie nowsza faktura lub ręczna korekta; bez faktury stawki pochodzą z katalogu. Nowe czujniki `pv_rate_morning_gross`, `pv_rate_evening_gross`, `pv_rate_other_gross` (przedpołudniowa / popołudniowa / pozostałe); dotychczasowe `pv_rate_peak_gross` i `pv_rate_offpeak_gross` bez zmian.
- **Ostrzeżenie o zmianie stawek (dryf) dla G13.** Zakładka Taryfa porównuje stawki trzech stref z najnowszej faktury z katalogiem (próg 0,02 zł/kWh) i pokazuje różnice w banerze i w statusie taryfy.
- **Pompa ciepła: miesiące G13 z fakturą wyceniane stawkami stref z faktury** (dotąd z katalogu). Godziny taryfy dwustrefowej w tym samym miesiącu i miesiące bez faktury bez zmian.

### Bez zmian
- Wycena ROI, autokonsumpcji, symulacje i bateria dalej liczą z katalogu taryf (tak jak dla G12W); kontrola zgodności faktury z katalogiem (tolerancja 2%) działa jak dotąd.

## [0.60.3] — 2026-11-25

### Naprawiono
- **Tabela faktur: stawki taryfy G13 (trzy strefy).** Faktura G13 (np. 2/2 za listopad) nie pokazywała stawek, bo tabela miała na sztywno kolumny „Szczyt” i „Poza szczytem”, a API nie wysyłało pól stref. Teraz jedna kolumna „Stawki brutto zł/kWh” pokazuje tyle stref, ile ma taryfa faktury (G13: przedpołudniowa / popołudniowa / pozostałe; G12W: szczyt / poza). Panel szczegółów faktury G13 podaje import, eksport, energię i dystrybucję zmienną per strefa; brakująca stawka strefy pokazuje „—”, a G13 rozpoznawane jest po taryfie faktury. API: wiersz i `parts[]` mają `morning_gross`, `evening_gross`, `other_gross` oraz pola stref G13 wiersza głównego.

## [0.60.2] — 2026-11-25

### Zmieniono
- **Miesiąc z kilkoma fakturami — kaskada.** Główny wiersz to miesiąc z sumami w kolumnach (import, eksport, Δ, do zapłaty, depozyt); pod nim faktury składowe w tym samym formacie i na tym samym poziomie („FAKTURA n/N”, okres i taryfa pod numerem, stawki, ostrzeżenia, PDF/Usuń). API: `parts[]` ma `deposit_used`, `peak_gross`, `offpeak_gross`, `warnings_count`; `month_total.deposit_used`.

## [0.60.1] — 2026-11-25

### Naprawiono
- **Opłata abonamentowa 0,00 zł od 2026-10-01.** Faktury 0020/26, 0021/26 i 0022/26 mają stawkę abonamentu 0,00 (wcześniej 4,56). Katalog taryf ma nowy okres od 2026-10-01 (`inherits` z okresu od lutego, `subscription_dist: 0.0`); opłata stała G12w spada z 39,47 do 34,91 zł netto/mies. Kontrola `invoice_check` dla października przechodzi, a okres od lutego do września potwierdza się osobno.

### Zmieniono
- **Miesiąc z kilkoma fakturami (zmiana taryfy)** pokazuje nagłówek z sumami (import, eksport, do zapłaty) i faktury w kolejności chronologicznej jako „FAKTURA n/N” z okresem i taryfą, zamiast jednej „głównej” z doczepioną „częścią”. Magazyn faktur bez zmian.

## [0.60.0] — 2026-11-25

### Dodano
- **Parser faktur G13 (trzy strefy).** Faktura 0022/26 (G13, okres częściowy) jest rozpoznawana z układu: nowe pola `energy/dist_var/*_gross/imported/exported_kwh` dla stref `_morning`/`_evening`/`_other`, VAT z „Rozliczenie VAT”, brak fałszywych ostrzeżeń dwustrefowych (pola peak/offpeak dla G13 = brak).
- **Kontrola stawek per strefa** (`tariff_invoice_check`) wg okresu faktury, nie miesiąca: stawki stref, opłaty jakościowa/OZE/kogeneracyjna, stała sieciowa proporcjonalnie do dni. Moc umowna/mocowa nie jest porównywana.

### Naprawiono
- Jedna definicja okresu trzystrefowego (`three_zone_tariff_over`) w wycenie faktury; logi zamiast cichych `except`; log miesięcy G13 wykluczonych z pompy ciepła.
- Usunięcie części faktury przy niepełnej pozostałej części przywraca historic ze snapshotu (z logiem); trening faktury rekonsyliuje z danych miesiąca (części), a korekty/noty nie rekonsyliują historic (jak ingest).

## [0.59.0] — 2026-11-20

### Naprawiono
- **Licznik oszczędności z autokonsumpcji nie maleje już w nocy.** `sensor.pv_roi_tracker_pv_self_consumption_savings` mnożył miesięczne kWh przez średnią ważoną cenę *importu*, więc tani nocny pobór obniżał całą sumę. Teraz bieżący miesiąc jest liczony godzina po godzinie: Σ max(0, produkcja − eksport) × cena strefy danej godziny (moduł taryf). Brak danych godzinowych lub ceny → dotychczasowa metoda; rekord ma nowe pole `sc_pricing` (`hourly_zone` / `monthly_avg`).
- **Arbitraż baterii bez chwilowych spadków.** Gdy `sensor.battery_grid_charge_off_peak_monthly` jest przez chwilę niedostępny, kWh arbitrażu pochodzą ze statystyk długoterminowych (zamiast zerowania składnika, jak 17.11 o 16:18: −34,30 PLN). Zapasowy sensor o innej semantyce tylko gdy oba źródła są puste.

### Dodano
- **Przeliczenie historii wyceny autokonsumpcji po strefach** (`sc_reprice`): `POST /api/historic/simulate-sc-reprice` (tylko odczyt, diff per miesiąc) i `POST /api/historic/apply-sc-reprice` (kopia `historic.json.bak-<UTC>` przed zapisem, zmienia wyłącznie `self_consumed_savings_pln` i `sc_pricing`, idempotentne). Miesiące z fakturą zachowują kWh z faktury, kształt godzinowy z LTS; miesiące bez danych godzinowych zostają bez zmian. Apply nakłada zmiany na świeży dokument, a chwilowy brak danych nie degraduje wcześniejszej wyceny `hourly_zone` (dotyczy też `rebase`).
- `rebase` przenosi `sc_pricing`; rozliczenie faktury skaluje PLN dla miesięcy `hourly_zone`.

### Uwaga
- Przeliczenie historii nie uruchamia się samo — wymaga ręcznego `simulate` → przeglądu → `apply`.

## [0.58.2] — 2026-11-17

### Naprawiono
- **Pusta lista „do zapłaty” z eBOK = wszystko opłacone.** Gdy eBOK poprawnie zwraca brak faktur do zapłaty, tracker uznaje za opłacone wszystkie wpisy stanu płatności, także stare snapshoty niewidoczne już w pobraniu (np. `K1NBN567872/037`, 1,31 zł). Wcześniej taki wpis wisiał na pasku jako alarm „po terminie” bez przypomnienia. Błąd pobrania listy „do zapłaty” nie uruchamia tej reguły (nowy znacznik `EbokClient.unpaid_list_empty`, `refresh_payment_state(settle_all=…)`). Dotyczy dziennego sprawdzenia 07:00 i synchronizacji eBOK.

## [0.58.1] — 2026-11-17

### Naprawiono
- **Faktura częściowa nie nadpisuje już miesiąca.** Faktura obejmująca tylko początek miesiąca (np. 01–02.11 przy zmianie taryfy na G13) nie rekonsyliuje rekordu historycznego, dopóki nie przyjdzie reszta: wcześniej zamknięcie miesiąca podmieniłoby kWh i cenę rekordu danymi z 2 dni i zawyżyło oszczędności. Przy dwóch fakturach miesiąca kWh są sumowane, cena zostaje z wyceny cennikowej, a `purchased_kwh_peak + purchased_kwh_offpeak` zawsze równa się `purchased_kwh`.
- **Faktura z okresu G13 bez stawek dwustrefowych.** Parser nie wpisuje już do faktury G13 szczytu/doliny G12w (pola stref i stawki `peak_gross`/`offpeak_gross`/`blended_gross` zostają puste, `tariff` = taryfa okresu, ostrzeżenie „stawki stref z cennika”). Decyduje taryfa na początek i koniec okresu faktury, więc faktura 01–02.11 (G12w) zostaje dwustrefowa.
- Pompa ciepła: miesiące G13/G13s nie biorą stawek z faktury ani z rekordu, tylko cenę godzinową z modułu taryf.
- Okresy niekalendarzowe faktur (np. 02.07–31.07) rekonsyliują się jak dotąd.

### Do zrobienia (E5b)
- Parser trzech stref z prawdziwej faktury G13 (spodziewana ok. 5–8.12.2026).

## [0.58.0] — 2026-11-17

### Naprawiono
- **Poranny szczyt G13 wyceniany stawką popołudniową.** `buy_price_pln_kwh`, koszt zakupu i oszczędności z autokonsumpcji liczą teraz średnią ważoną po strefach (poranny 0,9048, wieczorny 1,4960, pozostałe 0,6257 zł/kWh brutto) zamiast pary szczyt/dolina; w listopadzie 2026 cena zakupu spada o ok. 0,04 zł/kWh. Dotyczy rekordu bieżącego miesiąca, zamknięcia miesiąca i porównania rok do roku. Miesiąc przejściowy G12w→G13 wycenia stare liczniki stawkami G12w. Taryfy dwustrefowe (G11/G12/G12w) liczą jak dotąd.
- Pompa ciepła i symulacja magazynu wyceniają godzinę ceną z modułu taryf dla G13/G13s (bez miesięcy z fakturą w pompie ciepła).
- **Koniec katalogu cenników (2026-12-31).** Dni po końcu ostatniego okresu dostają ostatni okres z `confidence: "assumed"`: encje `pv_dyn_a_price` / `pv_dyn_b_price`, harmonogram JIT (`schedules`, mosty) i ceny baterii nie przestają działać. Dni sprzed początku katalogu nadal dają błąd. Symulacja kosztów taryf nadal kończy się na katalogu.
- Ręczne korekty cennika (`tariff_overrides`) trafiają teraz też do cen dynamicznych, harmonogramu JIT i wejść symulacji — wcześniej wpływały tylko na `pv_tariff_price`.

### Dodano
- Atrybuty `fixed_monthly_net` i `fixed_monthly_gross` (zł/mies., abonament + sieciowa + mocowa z katalogu) na encji `sensor.pv_roi_tracker_pv_tariff_zone`. Brak opłat w katalogu → `null`, strefa i cena nadal się publikują.
- `TariffModule.zone_rates` i `zone_prices_for_month`, `live_reader.weighted_buy_price`, `tariff_catalog.period_for_assumed` / `catalog_end`.

## [0.57.0] — 2026-11-09

### Dodano
- Encje MQTT `sensor.pv_roi_tracker_pv_dyn_a_price` i `sensor.pv_roi_tracker_pv_dyn_b_price`: cena brutto (PLN/kWh) bieżącej godziny dla taryf dynamicznych dyn_a i dyn_b, liczona tą samą funkcją co symulacja taryf (`hourly_series`), bez osobnego wzoru. Atrybuty: strefa, składniki (energia, dystrybucja, opłaty), `confidence` (`rdn` / `rdn_fallback_7d` / `kompas` / `unavailable`) i harmonogram 48 h. Cena dyn_a to cena godziny, bez miesięcznej podłogi średniej używanej w rozliczeniu miesiąca. Brak danych (RDN, strefa Kompasu, okres przed ofertą) → stan `unknown`, nigdy zero; po błędzie wyceny encje przechodzą w `unknown` zamiast trzymać ostatnią cenę.
- Wiersze godzinowe taryf dynamicznych w `hourly_series` mają klucz `components`.

## [0.56.6] — 2026-11-09

### Dodano
- `GET /api/tariff/schedule` przyjmuje opcjonalny parametr `start=YYYY-MM-DDTHH` (domyślnie bieżąca pełna godzina): harmonogram stref i cen można pobrać także dla przeszłości (np. do wyceny historii przez zewnętrznych odbiorców). Zły format lub data sprzed katalogu taryf → 400 z opisem; `hours` nadal 1–168.

## [0.56.5] — 2026-11-05

### Naprawiono
- Miesiąc rozliczony dwiema fakturami (zmiana taryfy w trakcie miesiąca, np. G12W → G13) nie traci już pierwszej faktury: druga faktura rozliczeniowa o innym numerze nie nadpisuje poprzedniej (wcześniej obie dostawały klucz `YYYY-MM`, pierwsza przestawała być „znana” i mogła wracać w pętli importu). Wcześniejsza (wg początku okresu, bez dat — wg kolejności napływu) trafia pod `YYYY-MM~cz~<numer>` razem z PDF-em; ten sam numer nadal nadpisuje w miejscu, a ten sam początek okresu przy innym numerze traktowany jest jak ponowne wystawienie (nadpisanie).
- Uzgodnienie z historią (`historic.json`) i różnica kWh w zakładce Faktury liczą się z SUMY kWh obu faktur miesiąca.
- Usunięcie jednej z dwóch faktur miesiąca nie cofa już historii do stanu sprzed uzgodnienia (liczy ją ponownie z pozostałej), a po usunięciu głównej pozostała część awansuje na główną — wcześniej zostawała niewidoczna i nieusuwalna.

### Dodano
- Zakładka Faktury: część miesiąca jako pod-wiersz „CZĘŚĆ MIESIĄCA” pod fakturą miesiąca (okres, kWh, kwota, PDF, Usuń).

### Znane ograniczenia
- Koszty/depozyt miesiąca i taryfa w historii pochodzą z faktury późniejszej (kWh są sumowane); strefy peak/offpeak sumują się mimo różnych taryf.

## [0.56.4] — 2026-11-05

### Naprawiono
- Faktura za część miesiąca (np. końcowa przy zmianie taryfy: opłaty stałe za ułamek miesiąca, ilość `0,067 mc`) nie była w pełni rozpoznawana: parser pomijał opłatę mocową, składnik stały sieciowy i abonament, bo wzorce przyjmowały tylko całkowitą ilość miesięcy. Skutek: ostrzeżenia „nie znaleziona”, brak `fixed_total_net` i flaga `needs_training`, przez którą faktura wyglądała w zakładce Faktury jak nierozpoznany plik („wymaga treningu”, nazwa pliku zamiast miesiąca) i nie była uzgadniana. Ilość `mc` może być teraz ułamkowa (`[\d,]+`) — także dla opcjonalnych opłat przejściowej, handlowej i akcyzy, które przy ułamku wypadały po cichu, bez ostrzeżenia. Test: `TestPartialMonthFixedFees`.

## [0.56.3] — 2026-11-05

### Naprawiono
- Przy każdym starcie add-onu znikały z magazynu faktur rekordy z `needs_training` pod prawdziwym kluczem miesiąca (np. 2024-01, 2026-11): ponowny parsing zapisywał rekord i od razu usuwał go tym samym kluczem. Sync eBOK importował je więc od nowa po każdym restarcie. Nowe `invoice_store.promote_stub` usuwa stary klucz tylko wtedy, gdy różni się od nowego.

## [0.56.2] — 2026-11-05

- **eBOK: odporniejsza lista „do zapłaty”.** Jedno ponowienie po błędzie połączenia; przy porażce wynik synchronizacji ma `unpaid_failed`, ostrzeżenie w logu i wzmiankę w stanie zadania (stan płatności nie jest kasowany).
- **eBOK: lista brakujących dokumentów w synchronizacji.** Wynik i log zawierają zamaskowaną listę (miesiąc, sygnatura z cyframi jako `<n>`, rodzaj, źródło) — pozwala ustalić, dlaczego część dokumentów wraca do importu przy każdej synchronizacji.
- **eBOK: PDF dokumentu z listy „do zapłaty”.** Po porażce pobrania próby z `docMode` 0 i 2 (tylko dla takich dokumentów).

## [0.56.1] — 2026-11-05

- **eBOK: diagnostyka nieudanego pobrania PDF.** Gdy Tauron zwraca błąd zamiast PDF, w logu pojawia się zamaskowany kształt odpowiedzi (`docType`, `docMode`, nazwy pól, słowo `Status`, długości wartości; bez numerów, sum kontrolnych i treści). Pozwala ustalić, czemu jeden dokument z listy „do zapłaty” nie daje się pobrać.

## [0.56.0] — 2026-11-05

- **eBOK: import faktur nierozliczonych.** Archiwum dokumentów pokazuje tylko faktury rozliczone, więc nowa nieopłacona faktura nie była importowana, a pasek płatności i przypomnienia jej nie widziały. Synchronizacja dociąga teraz listę „do zapłaty” (strona Faktury → `GetInvoices`, z paginacją), łączy ją z archiwum (przy duplikacie wygrywa archiwum) i traktuje jako aktywną płatność z terminem i linkiem do PDF. Błąd tego źródła nie psuje importu archiwum. Rozpoznawany jest też numer w formacie `K1N…/NNN`.
- **Taryfa G13: bezpieczniejszy odczyt bieżącego miesiąca.** Brak encji strefy G13 w statystykach jest logowany (raz na encję). Bieżący miesiąc nie używa już zamrożonych `sensor.monthly_energy_*`: bez statystyk stref podział peak/offpeak zostaje pusty, a zamknięcie miesiąca nie zapisuje wtedy niepełnego rekordu.
- Poprawka sondy: zdublowana definicja wyrażenia GUID zmieniała wynik diagnostyki E0j.

## [0.55.14] — 2026-11-05

- **Diagnostyka eBOK: źródło parametrów listy faktur do zapłaty.** `diag` pokazuje, gdzie na stronie Faktury i w odpowiedzi listy występują GUID-y i 64-znakowe tokeny (tag i atrybut, bez wartości), klucze view-modelu przypominające identyfikator źródła lub sumę kontrolną (kształt zamaskowany) oraz kod wokół `GetInvoices`. Tylko odczyt.

## [0.55.13] — 2026-11-05

- **Diagnostyka eBOK: ukryte szczegóły punktu poboru.** `diag` opisuje kontenery `row-details-container` i wiersze z `data-charge-id` w odpowiedzi listy faktur (szkielet, liście z maską kształtu, nazwy `data-*`); bez kwot, numerów i identyfikatorów. Tylko odczyt.

## [0.55.12] — 2026-11-05

- **Diagnostyka eBOK: handler rozwijania punktu poboru.** `diag` zwraca fragmenty kodu JS strony „Faktury” wokół rozwijania szczegółów (selektory, nazwy zdarzeń i ścieżki `/api/sitecore/…` z samymi nazwami parametrów; pozostałe literały i cyfry zamaskowane) oraz nazwy atrybutów `data-*` przycisków rozwijania z maską kształtu wartości. Tylko odczyt.

## [0.55.11] — 2026-11-05

- **Diagnostyka eBOK: blok faktury wybierany po liczności `ReturnedCount`.** Sonda listy faktur opisuje powtarzający się kontener o tylu wystąpieniach, ile zwrócono faktur, i jego liście (ścieżka, zamaskowany kształt, etykiety tylko ze stałej listy słów UI); bez kwot i numerów w wyniku `diag`.

## [0.55.10] — 2026-11-05

- **Diagnostyka eBOK: szkielet bloku faktury w układzie `dl/dt/dd`.** Sonda listy faktur opisuje powtarzający się blok (znaczniki, klasy, etykiety pól UI) i zamaskowany kształt wartości (cyfry → 9, litery → a); żadnych kwot ani numerów w wyniku `diag`.

## [0.55.9] — 2026-11-05

- **Diagnostyka eBOK: sonda listy faktur z `serializedViewModel` jako obiektem.** Obiekt JS ze strony Faktury jest wyciągany dopasowaniem nawiasów i wysyłany jak `jQuery.param` (`parentViewModel[...]`); domyślny rodzaj medium z `#SearchType`. Do wyniku `diag` trafiają tylko liczba kluczy i rodzaj medium (krótkie słowo), kontekst kodu jest maskowany.

## [0.55.8] — 2026-11-05

- **Diagnostyka eBOK: sonda listy faktur jak w JS strony.** `GET api/ebok/diag` → `invoice_list` robi POST `LoadMoreInvoicesProducts` z `serializedViewModel` odczytanym ze strony Faktury (wartość nie opuszcza metody) i zwraca tylko kształt odpowiedzi (klucze, liczności, szkielet wiersza tabeli, liczba sygnatur). Bez `serializedViewModel` POST jest pomijany, a w wyniku jest kontekst kodu bez treści literałów.

## [0.55.7] — 2026-11-05

- **Diagnostyka eBOK: sonda listy faktur, poprawka.** Kontekst wywołania `LoadMoreInvoicesProducts` jest szukany także w skryptach inline strony Faktury, a szkielet dotyczy wiersza tabeli `<tr><td>` (nie pozycji menu). Odpowiedź HTML dostaje histogram znaczników. Nadal tylko odczyt, bez kwot, numerów i płatnika.

## [0.55.6] — 2026-11-05

- **Diagnostyka eBOK: sonda listy faktur.** `GET api/ebok/diag` zwraca dodatkowo `invoice_list` (jedno wywołanie `LoadMoreInvoicesProducts`: status, typ i kształt odpowiedzi) oraz w `invoices_page` fragmenty JS wokół tego wywołania i szkielet wiersza `data-item`. Tylko odczyt; w wyniku są wyłącznie typy, nazwy pól i słowa statusu (bez kwot, numerów, płatnika i checksum). Powód: poznać format listy faktur nierozliczonych przed ich importem.

## [0.55.5] — 2026-11-05

- **Diagnostyka eBOK: sonda strony „Faktury”.** `GET api/ebok/diag` zwraca sekcję `invoices_page` (status, rozmiar, ścieżki `/api/sitecore/…` ze strony i jej skryptów, nazwy atrybutów `data-*`, sygnatury nieobecne w archiwum). Tylko odczyt, bez numeru płatnika i checksum. Powód: nowa, nierozliczona faktura nie pojawia się w archiwum dokumentów (`GetDocuments` zwraca tylko opłacone/rozliczone), więc import jej nie widzi.

## [0.55.4] — 2026-11-05

- **Taryfa G13: pobór peak/offpeak liczy się z trzech stref.** Rola „peak” = stary `sensor.daily_energy_peak` + `sensor.g13_energia_morning_peak` + `sensor.g13_energia_evening_peak`, rola „offpeak” = stary `sensor.daily_energy_offpeak` + `sensor.g13_energia_other`. Stare liczniki G12w są zamrożone (historia zostaje w statystykach), brak encji jest pomijany. Dotyczy okna energii, miesiąca ze statystyk i bieżącego miesiąca.
- Znane długi (nieblokujące): fallback REST `sensor.monthly_energy_*` przy braku statystyk stoi po zamrożeniu liczników; brakująca encja strefy G13 jest pomijana bez ostrzeżenia; brak testów `get_energy_window` i `read_current_month` dla sumy G13.
- Testy: 1350 passed (23 skipped).

## [0.55.3] — 2026-11-02

- **Formularz nowego okresu cennika zapisuje tylko zmienione stawki (d).** Do tej pory każde pole było wysyłane z wartością wstępną, więc zapis „zamrażał” wszystkie stawki okresu. Teraz do korekty trafiają wyłącznie pola, które edytowano; zapis do miesiąca z istniejącą korektą scala się z nią (pozostałe pola zostają), a brak zmian daje komunikat „Nic nie zmieniono”. Backend odrzuca patch bez żadnej liczby.
- **Walidacja kształtu korekty (c).** `energy_net`, `dist_var_net`, `dynamic_dist_var_net`, `fixed_net` i opłaty skalarne muszą mieć kształt z katalogu `tauron.json`; błędny kształt (np. `energy_net` jako liczba) nie wywala już modułu taryf.
- **Uszkodzony plik korekt nie jest po cichu kasowany (b).** Zapis (okres, korekta, usunięcie) przy uszkodzonym `tariff_overrides.json` zwraca 409 z komunikatem zamiast nadpisać plik pustą listą; lista korekt zgłasza `corrupt: true`, a zakładka Taryfa pokazuje ostrzeżenie.
- **Kwarantanna nie gubi kolejnych uszkodzeń (7).** Gdy kopia `.corrupt` już istnieje, nowe uszkodzenie trafia do `.corrupt.<RRRRmmddGGMMSS>` (identyczna treść nie jest kopiowana ponownie).
- Testy: 1348 passed (23 skipped); wynik zestawu taryf bez zmian.

## [0.55.2] — 2026-11-01

- **Import faktur z eBOK czyta nowy szablon „Korekta do faktury VAT”.** Korekta depozytu po przeliczeniu ceny RCEm przez PSE (układ Mój TAURON) była odrzucana jako „wymaga treningu”, bo parser szukał tylko starego nagłówka i etykiety „Pobrano z sieci”. Parser rozpoznaje teraz nagłówek (tylko jako osobną linię), energię pobraną „po korekcie”, energię oddaną jako sumę stref z bloku licznika (oddanie), numer korekty, dokument korygowany i przyczynę. Przy niepełnych albo mieszanych strefach nie zgaduje sumy, tylko zgłasza błąd.
- Testy: nowa klasa `TestKorektaDoFakturyVat` (zanonimizowany układ, rozróżnienie wartości przed/po, taryfa jednostrefowa, separator tysięcy, strefy niejednoznaczne, wzmianka o korekcie w treści zwykłej faktury).

## [0.55.1] — 2026-10-29

- **Encje taryfy zmieniają strefę równo z godziną.** `tariff_zone` / `tariff_price` publikowały się tylko w cyklu odpytywania (co 30 min), więc po zmianie strefy cena mogła się spóźnić do pół godziny. Dodane zadanie `tariff_feed` o pełnej godzinie (minuta 0 i 5); publikacja nadal tylko przy zmianie.

## [0.55.0] — 2026-10-29

Moduł taryf: jedno źródło cen dla pv_roi, Heiko i (po okresie zgodności) panelu Energia.

- **Moduł taryf: kontrola faktur, strażnik cenników i formularz nowego okresu; zakładka Taryfa przebudowana** (Teraz / Stawki / Rozbicie / Porównania / Źródła, z dotychczasową zawartością). Kontrola faktur porównuje stawki z faktury per strefa z modułem (±2%, ustawienia użytkownika uwzględnione) i powiadamia o rozbieżności; powiadomienie jest ponawiane po błędzie wysyłki. Strażnik raz w tygodniu sprawdza listy dokumentów TD/URE (baner przy nowym dokumencie). Brak okresu na dziś → ostatni okres z pewnością „assumed”, widoczny w UI i w encji.
- Poprawki po przeglądzie: pewność `invoice` trafia też do encji MQTT, `legacy_rates` loguje (raz) nieoczekiwany błąd katalogu zamiast cicho zwracać puste stawki, uproszczenia bez zmiany zachowania.
- **Moduł taryf: przejrzystość (backend T6).** Trzy nowe endpointy tylko do odczytu: `GET /api/tariff/rates` (cennik wierszami: okresy katalogu i korekty ręczne, filtry taryfa/strefa/składnik/daty/źródło/pewność/`q`, limit 2000 wierszy, brak danych jako `null`, nigdy zero), `GET /api/tariff/breakdown` (rozbicie ceny godziny albo kosztu doby/miesiąca/faktury na składniki, z wyborem `include` i `basis=net|gross`) oraz `GET /api/tariff/compare` (porównanie taryf A↔B, oś czasu okresów cennika, dokument↔faktura składnik po składniku z progiem 2% jak w kontroli faktur). Stawki zawsze z modułu taryf; błędne parametry dają 400.
- **Moduł taryf: encje MQTT i API harmonogramu.** Nowe sensory `sensor.pv_roi_tracker_pv_tariff_zone` (stan = strefa bieżącej godziny; atrybuty: `tariff`, `is_peak`, `level`, `gross_per_kwh`, `confidence`, `next_change`, `period_from`, `generated_at`, `schedule` na 48 godzin) i `sensor.pv_roi_tracker_pv_tariff_price` (cena brutto zł/kWh). Publikacja tylko przy zmianie (godzina, okres, ustawienia) lub po nieudanej próbie; zadanie `tariff_feed` w zdrowiu add-onu. `/api/tariff_now` liczy z modułu taryf (ten sam kształt + `level`, `confidence`, `period_from`); nowy `GET /api/tariff/schedule?hours=48&tariff=`.
- **Moduł taryf: jedno źródło stawek (katalog + korekty), `tariff_config.json` zastąpiony `tariff_overrides.json`; stawki baseline 2025 z katalogu zamiast stałych 1,23/0,63.** Stawki bazowe dla ROI, baterii, pompy ciepła, rekonsyliacji faktur i zakładki Taryfa pochodzą z `TariffModule` (katalog dokumentów URE/TD); ręczne wpisy z zakładki Taryfa zapisują się jako korekty w `/data/tariff_overrides.json`. Przy pierwszym starcie stary `tariff_config.json` jest migrowany (kopia `tariff_config.json.pre-tariff-module`); wpis zasiany przy instalacji (1,23/0,63) jest pomijany, bo katalog daje praktycznie te same ceny. Kształty odpowiedzi API (`/api/tariff_config*`) i pola `latest_invoice_rates` bez zmian; GET dodatkowo zwraca wpis okresu katalogu (`source: catalog`).

## [0.54.0] — 2026-10-29

- **Zignoruj rozbieżność wpłat:** przy każdej linii „⚠ Rozbieżność wpłat” w panelu jest przycisk „Zignoruj” (`POST /api/ebok/payment-status/dismiss`). Zignorowana rozbieżność znika z panelu i nie wraca w kolejnych przebiegach joba. Jeśli kwoty rozliczenia lub faktury się zmienią, pojawia się ponownie i daje nowe powiadomienie; odrzucenie przetrwa też przebieg, w którym rozbieżności chwilowo nie widać.

## [0.53.0] — 2026-10-27

Wpłaty z „Mój TAURON” i kontrola depozytu, utwardzenie przed zmianą taryfy.

- **Wpłaty i depozyt:** add-on czyta historię wpłat z portalu (13 miesięcy), rozlicza je z fakturami i pokazuje w sekcji „eBOK i faktury” ostatnią wpłatę oraz kwotę pokrytą depozytem. Rozbieżność między rozliczeniem a kwotą z PDF faktury daje jedno powiadomienie. Faktura z nieznanym statusem portalu, a w pełni rozliczona wpłatą, jest traktowana jako opłacona. Zmiana układu odpowiedzi portalu kończy się błędem joba, nie pustą listą.
- **Historia taryf:** uszkodzony `tariff_periods.json` trafia do kopii `.corrupt` i nie jest nadpisywany; opcja `current_tariff_override` uwzględniana w strefach szczytu; wykrycie zmiany taryfy od razu przelicza symulację.
- **Zmiana wyników symulacji G12:** strefa `day` jest teraz szczytem także w cenach godzinowych (jedno źródło `is_peak_zone`), więc symulacje G12 mogą się nieznacznie zmienić.
- **Harmonogram JIT:** „tania” cena okna to średnia najtańszych godzin potrzebnych do naładowania, nie minimum; brak połączenia MQTT nie jest już raportowany jako sukces.
- Katalog taryf G13/G13s sprawdzony z oficjalną taryfą 2026 — bez zmian.

## [0.52.0] — 2026-10-27

Harmonogram mostów JIT dla taryf strefowych — dane dla automatyzacji ładowania baterii w HA.

- **Czujnik `sensor.pv_roi_tracker_pv_jit_schedule`:** stan = bieżąca taryfa (albo `unknown`), atrybuty = harmonogram dla G12w, G13 i G13s na dziś i jutro: szczyty (`peaks`) oraz mosty (`bridges`) — tanie okno ładowania przed szczytem (`charge_start`, `charge_end`, `gap_end`), najniższa cena okna, średnia cena szczytu, marża na kWh (po sprawności cyklu i koszcie degradacji z konfiguracji magazynu) i flaga `profitable`. Czasy w ISO ze strefą Europe/Warsaw. Ile ładować, liczy automatyzacja w HA.
- **Zadanie `jit_schedule`:** publikacja w każdym cyklu poll, w osobnym bloku; błąd harmonogramu jest zapisany w zdrowiu add-onu i nie zatrzymuje reszty publikacji.
- **Usunięto przestarzały alias:** `saving_vs_g12w`, `saving_vs_g12w_b`, `saving_vs_g12w_c` w payloadzie symulacji taryf oraz czujnik `tariffsim_saving_vs_g12w` (zastępuje go `tariffsim_saving_vs_baseline`; retained discovery starego czujnika jest czyszczone). Czujniki `*_g12w` (koszt taryfy G12w) zostają.

## [0.51.0] — 2026-10-27

Baza porównań symulacji taryf = bieżąca taryfa (zamiast sztywnego G12w). Koszty faktyczne z faktur zostają w taryfie okresu faktury.

- **Wykrywanie taryfy:** job 07:00 czyta umowę z „Mój TAURON” (taryfa, moc umowna, rozliczenie), dopisuje zmianę do historii okresów (`/data/tariff_periods.json`, data zmiany = dzień wykrycia) i wysyła powiadomienie. Nowa opcja `current_tariff_override` (awaryjnie, gdy wykrywanie zawiedzie), czujnik `current_tariff`. Blokada logowania w odczycie umowy nie jest już połykana.
- **Baza = bieżąca taryfa:** `tariff_history.current` (okresy z portalu albo override), brak historii = G12w (jak dotąd). Payload ma `baseline_tariff` oraz `last12.saving_vs_baseline[_b|_c]`; stare `saving_vs_g12w[_b|_c]` zostają z tą samą wartością (przestarzałe). Rekomendacje i teksty (np. „względem G13 A”) używają nazwy bazy.
- **Rozjazd symulacji z fakturą:** taryfa symulacji wg historii w 1. dniu miesiąca; miesiąc ze zmianą taryfy w środku jest pomijany.
- **API:** `GET/PUT /api/tariff_periods` (edycja historii taryf z walidacją, zapis przelicza symulację w tle); `/api/tariff_now` liczy strefę bieżącej taryfy.
- **Sensory HA:** nowe `tariffsim_baseline_tariff`, `tariffsim_month_baseline`, `tariffsim_12m_baseline`, `tariffsim_12m_c_baseline`, `tariffsim_saving_vs_baseline`; `tariffsim_saving_vs_g12w` jest aliasem (do migracji dashboardów). Sensory `*_g12w` nadal oznaczają koszt taryfy G12w.
- **Strefy wg okresu taryfy:** godzinowe symulacje baterii i pompy ciepła liczą szczyt wg taryfy obowiązującej w danym dniu (`tariff_zones`, G12w/G12/G13/G13s/G11), a dystrybucja i opłaty dyn_a/dyn_b — wg taryfy bazowej. Brak historii okresów = dotychczasowe G12w.

## [0.50.0] — 2026-10-27

Przejście eBOK na portal „Mój TAURON” (stare strony i CSV Taurona przestały działać, joby eBOK padały od 26.10).

- **Import faktur z JSON API:** lista dokumentów (`GetDocuments`, filtr po dacie wystawienia) i pobranie PDF zamiast CSV/archiwum HTML. Status „Opłacona”/„Rozliczono” = zapłacona; nieznany status z terminem płatności = niezapłacona (logowany, żeby poznać słownik).
- **Bezpiecznik importu:** więcej niż 5 brakujących dokumentów w jednym przebiegu → nic nie jest importowane, przychodzi powiadomienie z listą sygnatur.
- **Płatnik:** pusta opcja `ebok_payer_id` wybiera jedynego klienta konta; przy kilku płatnikach job zgłasza błąd z prośbą o ustawienie opcji.
- **Diagnostyka:** `GET /api/ebok/diag` (tylko odczyt) zwraca liczbę dokumentów, najnowsze sygnatury, zbiór statusów i dokumenty, które zaimportowałby sync; usunięto `diag-page`.

## [0.49.3] — 2026-10-27

- **Diagnostyka eBOK:** `/api/ebok/diag-page` zwraca dodatkowo zamaskowany fragment HTML wokół numeru płatnika i początek odpowiedzi CSV faktur (po zmianie Taurona CSV nie zawiera już rozpoznawalnych wierszy po samym zalogowaniu). Wersja 0.49.2 była wydana z niepodbitym plikiem wersji — użyj 0.49.3.

## [0.49.1] — 2026-10-27

Naprawa logowania do eBOK Taurona.

- **Wybór płatnika:** Tauron zwraca teraz po zalogowaniu stronę główną zamiast listy klientów (klient wybierany automatycznie), przez co joby eBOK padały z „Płatnik … nie znaleziony na /wyborKlienta” (stan `degraded`). Gdy listy nie ma, a strona zawiera numer płatnika, klient jest uznawany za wybrany.
- **Diagnostyka:** `GET /api/ebok/diag-page` (tylko odczyt) zwraca zarys strony głównej eBOK (tytuł, linki, fragmenty o taryfie i liczniku, bez numeru płatnika) — do sprawdzenia, skąd odczytać aktualną taryfę.

## [0.49.0] — 2026-10-27

Sugestie ładowania magazynu z sieci, wyjaśnienie wariantów A/B/C i poprawka wariantu C.

- **Karta „Jak ustawić ładowanie z sieci” pokazuje sugestie** dla każdej taryfy, sezonu i typu dnia: okno ładowania z sieci, docelowy SoC (krok 10%), strefy rozładowania i szacowaną oszczędność na rok względem wariantu B. Gdy zysk jest poniżej 20 zł/rok albo przy tym koszcie zużycia się nie opłaca, komórka mówi „Nie ładuj z sieci” z kwotą. Sugestia to prosta reguła do przeniesienia do własnej automatyki; add-on niczego nie steruje.
- **Linia „Pułap (C)”** pod tabelą: roczny zysk wariantu C (pełna wiedza o dobie) względem B, dla porównania z sugestiami.
- **Legenda A/B/C** przy przełączniku wariantu: A bez magazynu, B magazyn jak dziś (ładowanie z PV), C magazyn plus ładowanie z sieci.
- **Poprawka wariantu C:** C nie jest już gorszy od B. Stan naładowania przechodzi między dobami (wcześniej resetował się o północy), a w miesiącu liczony jest lepszy z planowania dobowego i ciągłej polityki B. Wartości `gross_c` mogą się zmienić względem 0.48.0.
- **API** `/api/tariff_sim`: `plans[taryfa][grupa]` ma teraz `charge_window`, `target_soc_pct`, `discharge_zones`, `saving_vs_b_pln_year`, `worth_it`, `days_total`; usunięte pola `charge_hours`, `discharge_hours`, `days`, `avg_saving_pln`, `avg_grid_kwh`.
- Ranking roczny: brak błędu przy pustej wartości kosztu.
- Dokumentacja: `docs/ROADMAP_GRIDCHARGE_SUGGEST.md`.

## [0.48.0] — 2026-10-26

G13s w symulacji taryf, planowanie ładowania magazynu z sieci i najlepszy wariant roczny.

- **Nowa taryfa G13s (oferta „Tanie godziny”)** w symulacji: strefy sezonowe (lato 1.IV–30.IX, zima 1.X–31.III; nocna 21–7, dzienna pozaszczytowa, szczytowa), 12 stawek sezon × dzień roboczy/wolny × strefa, opłata handlowa 23,49 zł brutto (19,10 netto, edytowalna w Ustawieniach: „Opłata handlowa G13s”). Dostępna od 2026-01; cennik oznaczony jako niepotwierdzony (źródło: oferta sprzedawcy), dostępność dla adresu niepotwierdzona.
- **Wariant C — ładowanie magazynu z sieci** dla G12, G12w, G13, G13s: dla każdej doby plan ładowania w najtańszej i rozładowania w najdroższej strefie (do 2 cykli na dobę, SoC 16→100%, sprawność i zużycie magazynu w koszcie). To pułap — plan zna dobę z góry. Wariant B (bez optymalizacji) liczy się teraz z dolnym SoC 16%, więc jego wartości mogą się zmienić względem 0.47.0.
- **Karta „Jak ustawić ładowanie z sieci”** w Symulacji: godziny ładowania i rozładowania per taryfa, sezon i typ dnia, oszczędność doby oraz roczna z optymalizacją i bez.
- **Sekcja „Najlepszy wariant w skali roku”**: ranking taryfa × wariant (A/B/C) z oszczędnością względem G12w (wariant A), ostrzeżenia o niepotwierdzonym ccenniku i o zmianie grupy raz na 12 miesięcy.
- **API** `/api/tariff_sim`: `months[ym][taryfa].c`, `last12.gross_c/cheapest_c/saving_vs_g12w_c`, `plans`, `variant_c_note`, `best_year`, `recommendation.C` i `recommendation.best_year`; `/api/tariff_settings` przyjmuje `sales_fee_g13s_net`.
- **Nowe sensory MQTT:** `tariffsim_month_g13s`, `tariffsim_12m_g13s`, `tariffsim_12m_c_g12`, `_c_g12w`, `_c_g13`, `_c_g13s`, `tariffsim_best_variant`, `tariffsim_best_cost`, `tariffsim_best_saving`.
- Dokumentacja: `docs/ROADMAP_G13S_GRIDCHARGE.md`.

## [0.46.5] — 2026-10-26

Diagnostyka błędu „Płatnik nie znaleziony na /wyborKlienta”.

- Gdy po poprawnym logowaniu strona `/wyborKlienta` nie zawiera płatnika, add-on loguje ostrzeżenie z tytułem strony, długością, liczbą wierszy i linków klienta oraz informacją, czy numer płatnika występuje w HTML (bez samego numeru i danych osobowych). Zachowanie poza logiem bez zmian.

## [0.46.4] — 2026-10-22

Ceny energii G12w 2025 wg faktur (potwierdzone w historii faktur add-onu).

- **G12w 2025 strefowo tam, gdzie tak rozlicza faktura:** I–VI 0,7591/0,4153 zł/kWh netto (faktury: 0,7641/0,4203 z akcyzą), X 0,756/0,430 (faktura: 0,761/0,435). VII–IX i XI–XII płasko 0,50 w obu strefach (faktury: 0,505 z akcyzą). Wcześniej model dawał strefie pozaszczytowej 0,462–0,50, co zawyżało V–VI o 11–12%.
- **Okres X 2025 wydzielony z Q4:** XI–XII zostają płasko 0,50. Taryfy G11/G12/G13 bez zmian (brak faktur do weryfikacji).
- **Akcyza 0,005 zł/kWh potwierdzona liniami faktur** („od N kWh naliczono akcyzę w kwocie X zł”); cena maksymalna 0,5050 netto z faktur = 0,50 + akcyza.
- Dokumentacja: `docs/ROADMAP_TARIFFS.md`, `docs/TARIFF_PRICES_AUDIT_2026-10-22.md`.

## [0.46.3] — 2026-10-22

Q4 2025 wraca do cen z faktur.

- **Energia IV kw. 2025:** płasko 0,50 zł/kWh netto (jak przed 0.46.2). Model min(cena strefy z pkt 5.1b; 0,50) pogarszał zgodność z fakturami G12w do −6…−8% (X–XII), a płasko 0,50 daje ≤1,4%. Źródłem prawdy dla G12w są faktury.
- Bez zmian: akcyza 0,005 zł/kWh i energia I–IX 2025 = min(cena strefy; 0,50) (poprawia V–VII 2025).

## [0.46.2] — 2026-10-22

Audyt cen symulacji taryf Tauron.

- **Akcyza:** 0,005 zł/kWh netto wliczona do opłat zmiennych (ceny sprzedaży w taryfie są bez akcyzy). G12w w szczycie 2026-03: 1,2304 zł brutto, jak na fakturach (1,23 zł).
- **Energia 2025:** niższa z ceny strefy i ceny maksymalnej 0,50 zł/kWh (wcześniej płasko 0,50); okres 2025 podzielony na I–IX i IV kwartał (osobne ceny stref od 1.10.2025).
- **Stawki dystrybucji I–VI 2025:** potwierdzone w taryfie z 16.12.2024, bez zmian.
- **Otwarte:** faktury G12w 2025 pokazują strefowo 0,76/0,42, czego model nie odtwarza; zgodność za 2025 do sprawdzenia po wydaniu.

## [0.46.1] — 2026-10-22

Poprawka zgodności symulacji G12w z fakturami 2025.

- **Opłaty stałe 2025 wg faktur:** I–VI 14,90 zł (sieciowa + abonament, bez opłaty mocowej), VII–XII 30,91 zł (z mocową, bez przejściowej). Wcześniej katalog liczył 31,24 zł w każdym miesiącu. Opłaty są wspólne dla wszystkich taryf, więc rekomendacja się nie zmienia.
- **Zgodność z fakturami:** miesiące z niepotwierdzonym cennikiem (energia 2025 to szacunek 0,50 zł/kWh) oznaczone „cennik niepotwierdzony” i wyłączone z podsumowania „w ±3%” oraz maksymalnego rozjazdu.

## [0.46.0] — 2026-10-21

Nowa zakładka **Symulacja taryf**: ile kosztowałby ten sam pobór w G11, G12, G12w, G13 oraz w dwóch ofertach dynamicznych (A, B).

- **Tabela 12 miesięcy × 6 taryf**, podsumowanie ostatnich 12 miesięcy, miesiąc bieżący i rekomendacja z progiem (domyślnie 100 zł/rok) — „zmień” tylko, gdy oszczędność przekracza próg.
- **Wariant A / B:** B uwzględnia moduł magazynu przeliczony pod strefy i ceny każdej taryfy (wynik = A − oszczędność modułu).
- **Stawki** wyłącznie z katalogu `tariffs/tauron.json` (bez założeń); brak stawki lub marży to błąd, nigdy cicho zero. Po ostatnim okresie cennika (do 2026-12-31) liczymy do jego końca i pokazujemy komunikat.
- **Rozliczenie z fakturami:** zgodność symulacji G12w z fakturami (±3%).
- **Ustawienia symulacji:** liczba faz, próg mocy umownej, opłata handlowa, próg rekomendacji (`/api/tariff_settings`; zapis częściowy zachowuje pozostałe pola); ceny RDN/Kompas pobierane i cache'owane.
- **Sensory MQTT** `tariffsim_*` z kosztami i rekomendacją.
- Usunięta jednorazowa migracja `drop_bounce_corrections` z 0.45.12 (wykonana, kopie `.pre-0.45.12` zostają na dysku).
- Testy: 819 passed, 27 skipped.

## [0.45.12] — 2026-10-20

Sprzątanie po błędzie parsera RCEm z 0.45.10.

- **Historia cen RCEm sierpnia 2026:** błąd września-jako-sierpnia zostawił w
  `rcem_corrections.json` fałszywą „korektę" (362,27 → 425,19 → 362,27 zł/MWh) i status
  „updated". Jednorazowa migracja przy starcie usuwa historię korekt tego miesiąca, ale tylko
  gdy zawiera cenę z błędu, a ostatni wpis wraca do pierwszego (prawdziwa korekta PSE
  zostaje nietknięta).
- **Bezpieczeństwo:** kopia pliku jako `rcem_corrections.json.pre-0.45.12` (służy też za znacznik wykonania — migracja uruchamia się najwyżej raz);
  jej błąd nie blokuje startu. Ceny w `rcem_history.json` i
  `historic.json` bez zmian.
- Testy: `tests/test_rcem_scraper.py` (usunięcie, idempotencja, prawdziwa korekta, brak pliku).

## [0.45.11] — 2026-10-20

Scraper RCEm: wrzesień nie był rozpoznawany.

- **Przyczyna:** `_match_month()` szukała nazwy miesiąca jako fragmentu tekstu, a skrót `sie`
  (sierpień) mieści się w słowie „wrzesień". Wiersz września był czytany jako sierpień: wrzesień
  nigdy nie trafiał do historii, a cena sierpnia mogła zostać nadpisana ceną września
  (2026-08: 0,4252 zamiast 0,3623 zł/kWh brutto).
- **Poprawka:** dopasowanie po początku nazwy (`startswith`). Strona PSE parsuje się do 52 miesięcy
  (było 47), wrzesień każdego roku trafia pod właściwy klucz.
- **Skutek po wdrożeniu:** najbliższy przebieg scrapera (co 2 h w dniach 11–20) zapisze brakujące
  ceny września i przywróci sierpień 2026, jeśli został nadpisany (zapisze się to jako korekta w
  `rcem_corrections.json`).
- Testy: `tests/test_rcem_scraper.py` (nazwy wszystkich miesięcy, sierpień i wrzesień osobno).

## [0.45.10] — 2026-10-19

eBOK: ponawianie zapytań po timeoucie.

- **Ponawianie GET:** jednorazowy `ReadTimeout` na `/wyborKlienta` (19.10.2026) kończył synchronizację
  błędem, powiadomieniem i health `degraded` do następnego zadania (do tygodnia). Zapytania GET
  klienta eBOK (strona logowania, wybór płatnika, CSV, archiwum) są teraz ponawiane po timeoucie
  i błędzie połączenia: 3 ponowienia po 10, 30 i 90 s (każde zapisane ostrzeżeniem w logu);
  dopiero po czwartej nieudanej próbie działa dotychczasowa obsługa błędu.
- **POST logowania bez ponowień:** powtórki zbliżałyby konto do blokady logowań po stronie Taurona.
- Najgorszy przypadek jednego zapytania to ok. 5 min (4 × 45 s + 130 s oczekiwania); ręczna
  synchronizacja z UI może wtedy trwać dłużej.

## [0.45.9] — 2026-10-19

Pasek płatności po imporcie + ostatni duplikat korekty.

- **Pasek płatności:** stan (`ebok_payment_state.json`) odświeżał się tylko w zadaniu 07:00, więc
  świeżo zaimportowana faktura nie pojawiała się na pasku do następnego dnia. `ebok_sync`
  odświeża go teraz ze świeżego CSV (bez dodatkowego logowania do eBOK); przypomnienia idą
  raz (flagi `reminded_before/due`). Wspólna funkcja `payment_reminders.apply_refresh`.
- **Migracja `dedupe_corrections_v2`:** w `_same_document` brak wartości po jednej stronie
  (kopia z wcześniejszej wersji parsera) nie jest już konfliktem; luki w rekordzie docelowym
  uzupełniane z usuwanej kopii. Kopie z różnymi niepustymi wartościami nadal nie są scalane.
- Zabezpieczenia migracji (z code-review): kopia `invoices.json.pre-dedupe-v2` (nie nadpisuje kopii
  z v1); kopie scalane tylko gdy zgodne wzajemnie i przy ≥3 porównywalnych polach; PDF usuwanej kopii
  przenoszony, gdy zachowywany go nie ma; PDF-y ruszane po udanym zapisie, bez kasowania celu przeniesienia;
  więcej niż 20 usunięć naraz przerywa migrację bez zmian; plan w logu przed zapisem.
- Stan płatności: zapis atomowy (plik tymczasowy + `os.replace`), blokada między zadaniem 07:00
  a synchronizacją; błąd odświeżenia po synchronizacji trafia do health (`ebok_payment`).
- Testy: `apply_refresh`, zapis atomowy, migracja v2 (luki, konflikt, PDF, backup v1, próg, nietranzytywność).

## [0.45.8] — 2026-10-19

Naprawa skutków ponownego importu starych dokumentów (0.45.3–0.45.6).

- **Przyczyna:** korekty/noty ze starszych układów PDF nie mają numeru faktury w rekordzie,
  więc `_make_key` nadawał im klucz z timestampem. Każdy import dokładał kopię, a klucz
  timestampowy mógł wygrać wybór „ostatniej” korekty miesiąca (sortowanie po kluczu):
  w jednym z miesięcy 2023 depozyt wrócił do wartości starszej z dwóch kolejnych korekt.
- `invoice_store._make_key`: bez numeru sufiksem jest znormalizowana sygnatura z nazwy pliku
  (`ebok_T-K1-…-24.pdf` = `T_K1_…_24.pdf`) — ten sam dokument nadpisuje ten sam klucz.
- `effective_by_month`: obowiązująca korekta wybierana łańcuchowo (`corrects_number`,
  `prev_deposit_previous_pln` ↔ `deposit_previous_pln`); przy braku łańcucha lub kilku
  „głowach” zostaje dawna reguła (ostatni klucz).
- `invoice_store.dedupe_corrections`: jednorazowa migracja przy starcie, przed uruchomieniem
  serwera (znacznik `migrations` w `invoices.json`). Scala kopie tej samej korekty/noty (ta sama
  sygnatura w nazwie pliku, która wygląda jak sygnatura dokumentu, i zgodne pola liczbowe);
  zostaje rekord o największym stanie, przeniesiony pod klucz kanoniczny razem z PDF.
  Kopia `invoices.json.pre-dedupe` przed zmianą, PDF-y usuwane dopiero po udanym zapisie.
  Nazwy ogólne (`scan.pdf`) i dokumenty o różnych wartościach nie są ruszane.
- Dedup eBOK porównuje znormalizowane sygnatury (`/`, `-`, `_` równoważne), także po
  nazwach plików wgranych ręcznie.
- Testy: klucze, wybór łańcuchowy (łańcuch dwóch korekt), migracja i jej idempotencja.

## [0.45.7] — 2026-10-19

- `/api/ebok/diag`: dodatkowo `csv_total` i `csv_unknown` — dokumenty z CSV, których dedup
  nie rozpoznaje (wróciłyby do importu). Tylko odczyt.

## [0.45.6] — 2026-10-19

Poprawka eBOK: faktura `0018/26` (wystawiona 07.10, termin 21.10) była niewidoczna.

- **Przyczyna (potwierdzona `/api/ebok/diag`):** Tauron filtruje CSV i archiwum po zakresie dat
  tak, że z `dataDo` = jutro pomija faktury z późniejszym terminem płatności; z `dataDo` = dziś+30
  CSV zawiera `0018/26`. Portal sam używa `dataDo` rok do przodu. Nowa faktura była więc
  niewidoczna do dnia terminu.
- `main.py` `_ebok_run`: `date_to = dziś + 365 dni`.
- Dedup: `known_signatures()` uznaje dokument za znany także po nazwie pliku
  `ebok_<sygnatura>.pdf` (starsze układy PDF nie dają `invoice_number`, przez co 32 dokumenty
  z lat 2023–25 wracały do importu przy każdym pełnym CSV).
- Test `known_signatures`.

## [0.45.5] — 2026-10-19

Diagnostyka eBOK (tylko odczyt).

- Nowy `GET /api/ebok/diag?needle=0018/26`: loguje się do eBOK i sprawdza, czy dokument jest
  w CSV (dla dwóch wartości `dataDo`), w archiwum HTML (365 dni / 120 dni / od 2022) i na
  innych stronach płatności (statusy, liczba pozycji, linki). Nic nie importuje, nie wysyła
  pushy, nie zmienia health. Zwraca tylko liczby, sygnatury i adresy — bez kwot.
- `EbokClient.diagnose()` + test.

## [0.45.4] — 2026-10-19

Poprawka 0.45.3: nowe żądanie o archiwum HTML przekraczało timeout (60 s) przy zakresie
dat od 2022 i — jako błąd `requests`, nie `EbokError` — przerywało całą synchronizację
(push „nieoczekiwany błąd”).

- `main.py` `ebok_sync`: archiwum HTML pytane tylko o ostatnie 120 dni; każdy błąd tego
  źródła tylko loguje ostrzeżenie i synchronizacja idzie dalej na samym CSV.

## [0.45.3] — 2026-10-19

Poprawka eBOK: faktura wystawiona 07.10 (wrzesień, `0018/26`) nie została pobrana.

- **Przyczyna:** eksport CSV „archiwum faktur” zwrócił 8 wierszy (w spike'u Etapu 1 — 77)
  i nie zawierał nowej faktury, którą archiwum HTML (to samo, z którego add-on bierze
  numeryczne id do pobrania PDF) już pokazywało. `ebok_sync` ufał wyłącznie CSV, więc
  kończył się „brak nowych dokumentów” (health `ok`, bez pusha).
- `ebok_client.py`: `archive_page_ids()` (strona 1 archiwum HTML — najnowsze 50) oraz
  czysta funkcja `find_missing_signatures()` — dokumenty widoczne tylko w archiwum
  trafiają do importu razem z brakującymi z CSV.
- `main.py` `ebok_sync`: log `eBOK: CSV N dok., archiwum (str. 1) M, brakujących K`,
  ostrzeżenie z sygnaturami, których brakuje w CSV; wynik synchronizacji
  (`POST /api/ebok/sync`) zawiera `csv_rows`, `archive_page_rows`, `csv_latest`.
- Bezpieczniki: awaria archiwum HTML nie przerywa synchronizacji (degradacja do samego CSV);
  więcej niż 5 dokumentów tylko w archiwum naraz jest pomijane (podejrzenie niezgodności formatu).
- Testy: `archive_page_ids` (OK / zły status), `find_missing_signatures` (3 przypadki).

## [0.45.2] — 2026-10-01

Poprawka eBOK: fałszywy błąd „Płatnik … nie znaleziony na /wyborKlienta".

- **Przyczyna:** klient eBOK był trzymany w pamięci przez cały proces, a
  `login()` po pierwszym sukcesie był no-opem. Tauron wygasza sesję po swojej
  stronie, więc drugi job w tym samym procesie (dobę później) dostawał stronę
  logowania (status 200) zamiast listy płatników → parser nic nie znalazł.
  Pierwszy job po każdym restarcie działał, kolejne nie (01.10 07:00 i 07:30).
- `main.py` `_ebok_run`: świeży `EbokClient` (świeże logowanie) na każdy job.
- `ebok_client.py`: wszystkie zapytania po zalogowaniu idą przez `_get()` —
  na stronie logowania (`kc-form-login`) loguje się ponownie i powtarza raz;
  jeśli dalej strona logowania → czytelny `EbokError` „Sesja eBOK nie
  utrzymała się…" zamiast mylącego „płatnik nie znaleziony".
- `_notify_ha`: timeout 5 → 15 s (push o 07:00 padł na ReadTimeout).
- +2 testy (wygasła sesja → re-login; trwała strona logowania → błąd) — 657 zielonych.

## [0.45.1] — 2026-09-29

Porządki po 0.45.0 (`/simplify`), bez zmiany zachowania backendu.

- `main.py`: `ebok_sync` i `ebok_payment_check` korzystają ze wspólnego
  `_ebok_run(job, what, failed, body)` — konfiguracja, blokada 24h,
  logowanie/wybór płatnika, lista CSV i obsługa błędów w jednym miejscu.
  Teksty powiadomień, nazwy jobów w health (`ebok`, `ebok_payment`) i wyniki
  `POST /api/ebok/sync` bez zmian.
- `payment_reminders.py`: nowe `refresh_payment_state()` — scalanie flag
  przypomnień ze snapshotem terminu/kwoty (wcześniej w `main.py`).
- `ebok_client.py`: `_parse_ddmmyyyy` przez `strptime`.
- Pasek płatności: przy terminie za >1 dzień pokazuje „termin platnosci za N
  dni (DD.MM.YYYY)" zamiast dwukrotnie tej samej daty.
- +1 test (`refresh_payment_state`) — 655 zielonych.

## [0.45.0] — 2026-09-28

Termin płatności + status „zapłacona" z eBOK (Etap 3,
`docs/ROADMAP_EBOK_PAYMENT_STATUS.md`) — domyka podprojekt zaczęty tego samego
dnia po auto-imporcie faktur (0.44.0/0.44.1).

- `ebok_client.py`: `EbokDocument` dostaje `due_date` (`TERMIN PŁATNOŚCI`) i
  `paid` (`ZAPŁACONA == "zapłacona"`) z tego samego CSV, który już zasilał
  import — bez dodatkowego żądania.
- Nowy `payment_reminders.py` (czyste funkcje, bez I/O): `decide_reminders`
  (before/due, idempotentne przez `reminded_before`/`reminded_due`),
  `snapshot_documents` + `select_active_payment` (najbliższa niezapłacona
  pozycja dla UI), stan w `/data/ebok_payment_state.json` — osobno od
  `invoice_store` (rdzeń rekonsyliacji finansowej).
- Nowy codzienny job `ebok_payment_check` (07:00, samo CSV — bez PDF-ów, więc
  tani): przypomnienie `notify.kacper` dzień przed terminem i w dniu terminu,
  jeśli nadal niezapłacona; każde wysyłane raz.
- `GET /api/ebok/payment-status` + pasek statusu na górze strony głównej —
  czyta wyłącznie cache ostatniego joba, nigdy nie loguje się do eBOK z
  poziomu przeglądarki. Kolor rośnie z pilnością (neutralny/żółty/czerwony),
  ukryty gdy nic nie wymaga uwagi.
- 12 nowych testów (`test_payment_reminders.py`, `test_ebok_client.py`) — 654
  zielone razem, zero regresji.

## [0.44.1] — 2026-09-28

Bugfix parsera: **rozpoznanie „NOTA UZNANIOWA" (nota kredytowa)**. Pierwsza realna
synchronizacja eBOK (0.44.0) trafiła na dokument, którego parser nie rozpoznawał —
`invoice_parser.py` klasyfikował tylko `NOTA OBCI…` (nota debetowa) jako `doc_type='nota'`;
nota kredytowa (Tauron oddaje pieniądze, nagłówek `NOTA UZNANIOWA`, kwota podpisana
`Do zwrotu:` zamiast `Do zapłaty:`) leciała przez zwykły parser faktury i padała na braku
pól kWh (`Imported kWh (Pobrano z sieci) not found`).

- Klasyfikacja typu dokumentu i `_parse_nota()` rozszerzone o wariant `UZNANIOWA`/`Do zwrotu`
  obok istniejącego `OBCI…`/`Do zapłaty`. Oba kierunki mapują na `doc_type='nota'` (tak jak już
  dziś korekta noty debetowej) — noty i tak nigdy nie zasilają `deposit.calculate()`
  (`invoice_store.effective_by_month()` overlay'uje tylko korekty faktur, `~kor~`, nigdy
  `~nota~`), więc fix jest czysto kompletnościowy, nie zmienia żadnej liczby ROI/depozytu.
- **Automatyczny trening bez klikania w UI**: `main.py` uruchamia `_retry_stubs()` na każdym
  starcie add-onu — po tym wydaniu istniejący stub (`ebok_K1N0474969.pdf`, nota z 12.01.2024,
  „Obniżka kwoty należności wg Rozp. MKiŚ z 09.09.2023") zostanie promowany automatycznie,
  bez ręcznej interwencji.
- 12 nowych testów (`test_invoice_parser.py`): syntetyczny wariant „NOTA UZNANIOWA" (wzorem
  istniejącego `_make_nota_text`) + regresja na prawdziwym dokumencie (poza repo, jak istniejący
  `TestRealKorektaPdf`). 624 zielone razem, zero regresji na istniejącej „NOTA OBCIĄŻENIOWA".

## [0.44.0] — 2026-09-28

Auto-import faktur z eBOK TAURON (Etap 2, `docs/ROADMAP_EBOK_IMPORT.md`) —
wybrany przez użytkownika kolejny podprojekt po Zasilenie depozytu (0.43.0),
zastępuje wcześniejszy pomysł importu z IMAP.

- Nowy moduł `ebok_client.py`: logowanie Keycloak do `ebok.tauron.pl` (wzorem
  `PiotrMachowski/Tauron-AMIplus`), lista dokumentów przez eksport CSV
  (pełna historia w jednym żądaniu, windows-1250), mapowanie numeru dokumentu
  → numeryczne id przez paginowane archiwum HTML (max 50/stronę), pobranie
  PDF przez `/podgladFaktury/id/<id>`. Bez nowych zależności (tylko `requests`).
- Nowa opcja `ebok_username`/`ebok_password` (login do eBOK, to samo konto co
  `tauron_amiplus`) i opcjonalna `ebok_payer_id` — **puste domyślnie, auto-import
  wyłączony**, ręczny upload PDF bez zmian.
- `invoice_ingest.py`: wydzielona wspólna logika parsowania+zapisu PDF z
  `web.invoice_upload` — używana teraz też przez sync eBOK, żadnej duplikacji.
- `POST /api/ebok/sync` + przycisk „Pobierz brakujące z eBOK" w zakładce
  Faktury — pobiera tylko dokumenty, których jeszcze nie ma (dedup po numerze
  faktury), przez tę samą ścieżkę rekonsyliacji co ręczny upload.
- Harmonogram: codziennie 07:30 w dniach 1–15, plus raz w tygodniu (pon. 07:45)
  poza tym oknem — żeby złapać korekty/noty wystawiane poza cyklem rozliczeniowym.
- Push na `notify.kacper` tylko przy problemie (błąd logowania, blokada
  logowań Taurona — wtedy wstrzymanie prób na 24h w `/data/ebok_state.json`,
  dokument wymagający treningu parsera, nieznaleziony w archiwum). Czysty
  sukces jest cichy.
- 25 nowych testów (`test_ebok_client.py`, `test_invoice_ingest.py`) — fake
  HTTP session (bez nowej zależności typu `requests_mock`), plus regresja na
  realnych fixture'ach ze spike'a Etapu 1 (poza repo, jak istniejący wzorzec
  `TestRealPdf`). 612 zielone (+13 skip bez lokalnych plików realnych).

Etap 1 (spike logowania/API) opisany w `docs/ROADMAP_EBOK_IMPORT.md` — flow
logowania, format CSV/HTML, brak captchy/OTP w 5 testowych logowaniach.

## [0.43.0] — 2026-09-28

Podprojekt „Depozyt: zasilenie 2025-04/06 + B8" (`docs/ROADMAP_DEPOSIT_FEEDIN.md`) —
naprawa parsera faktur korygujących ("korekta"). Tauron wysłał 01.01.2026 masową serię
24 faktur korygujących ("aktualizacja wartości depozytu wg RCE + doliczenie
współczynnika ×1,23 wstecznie od 1.01.2025"). Każda korekta ma dwie sekcje —
"POLICZONO" (stara wartość) i "NALEŻAŁO POLICZYĆ" (nowa, poprawna) — a parser
próbował wyciąć tylko drugą, ale `pypdf.extract_text()` (tryb plain) dla tego
dwukolumnowego szablonu zwraca tekst w kolejności innej niż wizualna: stara wartość
POLICZONO potrafiła wylądować w strumieniu PO etykiecie NALEŻAŁO POLICZYĆ, przed
prawdziwą nową wartością — parser łapał starą. Potwierdzone na żywej korekcie
kwietnia 2025 (T/K1/BN567872/0010/25): `deposit_previous_pln` = 68,06 zł zamiast
poprawnych 74,31 zł.

- `invoice_parser.py`: nowa funkcja `_last_float_multi` — dla dokumentów korekty
  pola depozytu/kwoty do zapłaty biorą **ostatnie** dopasowanie regexu w pełnym
  tekście (nie pierwsze). Zweryfikowane na 6 żywych korektach (2025-02…2025-07):
  każde pole występuje 2× lub 4× w tekście (stara/nowa wartość, czasem powielone
  przez załącznik), a ostatnie dopasowanie jest zawsze tym poprawnym/końcowym.
  Zwykłe faktury mają jedno wystąpienie na pole — bez zmiany zachowania.
- Przy okazji naprawiony `correction_delta_pln`: regex nie obsługiwał znaku minus
  ("Zwiększenie wartości brutto: -6,25 zł" parsowało się jako `None`).
- 10 nowych testów: syntetyczny wariant symulujący reordering pypdf (uruchamiany
  zawsze) + 7 testów na prawdziwej korekcie kwietnia 2025 (uruchamiane, gdy plik
  PDF jest lokalnie dostępny, jak istniejący `TestRealPdf`). 587 razem.
- Wszystkie 24 faktury z korektą re-sparsowane (`/api/invoice/reparse`) po
  wydaniu, żeby poprawka zadziałała retroaktywnie na całej historii.

Śledztwo w `docs/ROADMAP_DEPOSIT_FEEDIN.md` pokazało też, że **maj/czerwiec 2025
NIE są objaśnione tym fixem** — korekta Taurona dla tych miesięcy nie zmieniła
wartości (POLICZONO = NALEŻAŁO POLICZYĆ), mimo że deklarowany zakres korekty
("od 1.01.2025") powinien je obejmować. To osobny, niedomknięty problem po
stronie Taurona — nie do naprawienia kodem; rekomendacja to kontakt z infolinią
Taurona, szczegóły w roadmapie.

## [0.42.0] — 2026-09-28

Etap 2 podprojektu „Dług depozytowy" (`docs/ROADMAP_DEPOSIT.md`) — poprawka
`deposit_capped` po odkryciu prawdziwej reguły Taurona w Etapie 1 (spike na
39 żywych fakturach, zero naruszeń): `deposit_used = min(saldo, energia_gross
− opłata_handlowa)`. "Opłata Handlowa" (28,86 zł netto / 35,50 zł brutto) jest
osobną, stałą pozycją wliczoną w wiersz "1. Sprzedaży energii elektrycznej",
ale nieuprawnioną do pokrycia depozytem (art. 4b OZE) — Tauron usunął ją z
faktury od ok. 2025-08 (fee=0 od tego miesiąca).

- `invoice_parser.py`: nowe pole `trade_fee_gross_pln` (domyślnie 0,0, gdy
  wiersz nieobecny — nigdy `None`).
- Poprawiony `deposit_capped = |used − (energy_sale_gross − trade_fee_gross)| ≤ 0,02`
  (był porównywany bez odjęcia opłaty — przez co 13 z 39 miesięcy, 2023-08…
  2025-07, było błędnie flagowanych jako "niezaczepione" i zanieczyszczało
  rekonsyliację/wykrywanie lagu księgowania w `deposit.py`).
- `deposit.py`: nowe pola jakości `verified_months`/`total_months` w
  `DepositResult` — licznik miesięcy z potwierdzonym (nie tylko dolną granicą)
  saldem na fakturze (`deposit_capped=False`).
- UI (zakładka Faktury): kafel "Stan bieżący" pokazuje "X z Y miesięcy
  potwierdzonych na fakturze", żeby saldo nie było prezentowane z fałszywą
  precyzją.
- 6 nowych testów (`test_invoice_parser.py`, `test_deposit.py`), 577 razem.
- Wszystkie 39 zapisanych faktur re-sparsowane (`/api/invoice/reparse`) po
  wydaniu, żeby poprawka zadziałała retroaktywnie na całej historii.

## [0.41.0] — 2026-09-28

Etap 3 (ostatni) — linia o pompie ciepła w pushu miesięcznym (`notify.family`,
opcja `monthly_notify`). Wzór: „Pompa ciepła: X kWh (grzanie Y / CWU Z),
z sieci Q zł (ekon. W zł), PV+bateria pokryły P%.". Przed wysłaniem świeży
`heatpump_job(fetch_lts=True)`, żeby linia opisywała właśnie zamknięty
miesiąc, nie wczorajszy cache; brak danych (funkcja wyłączona lub błąd
obliczenia) → linia po prostu pominięta, reszta podsumowania bez zmian.
Nowa czysta funkcja `_format_heatpump_push_line()` (main.py), 3 nowe testy
(571 razem). Zamyka podprojekt „Pompa ciepła × PV" (Etapy 1–3,
`pv_roi_tracker/docs/ROADMAP_HEATPUMP.md`).

## [0.40.1] — 2026-09-28

Fix: wykres miesięczny w zakładce „Pompa ciepła" (kWh wg źródła + linia
kosztu) czasem renderował się jako pusty canvas mimo poprawnych danych —
złapane w samoweryfikacji Playwright tego samego wydania (zniknął po
odczekaniu na animację, więc timing, nie logika). Fix: `animation: false`
(wykres nie musi się dorysowywać przy każdym przełączeniu zakładki — pojawia
się od razu) + jawny `type: 'linear'` na drugiej osi (zł), zamiast liczyć na
domyślne wnioskowanie typu przy mieszanym wykresie słupki+linia.

## [0.40.0] — 2026-09-28

Zakładka **🔥 Pompa ciepła** (Etap 2 — UI dla danych z 0.39.0/0.39.1).

- Kafle KPI sezonu w toku: koszt got./ekon., pokrycie PV+bateria %,
  podział grzanie/CWU, stopniodnie (HDD) i zł got./HDD.
- Wykres miesięczny: kWh pompy wg źródła (PV / bateria / sieć szczyt /
  sieć dolina, słupki skumulowane) + linia kosztu gotówkowego.
- Tabela **„Porównanie sezonów — do tej samej daty"** — uczciwe zestawienie
  wszystkich sezonów (łącznie z sezonem w toku) na ten sam dzień kalendarzowy,
  niezależnie od tego, jak mroźna była zima.
- Zwijana tabela **„Sezony zamknięte — pełne podsumowanie"** (tylko
  zakończone sezony).
- Zwijana tabela miesięczna ze wszystkimi źródłami/kosztami i flagą godzin-
  anomalii (⚠, licznik pompy poza torem pomiarowym licznika domu).
- Baner „jeszcze trwa pierwszy przebieg" vs „funkcja wyłączona" —
  rozróżnione nowym polem `heatpump_enabled` w `/api/data`.

Zero zmian w logice backendu — tylko UI nad istniejącym blokiem `heatpump`.
Playwright: screenshot desktop+mobile, konsola bez błędów.

## [0.39.1] — 2026-09-28

Ukryty ułomny sezon grzewczy, który powstawał na styku "sezon już zamknięty"
i "dane zaczęły się w środku sezonu" — licznik pompy ma historię od
2023-06, więc sezon 2022/23 (wrzesień–sierpień) wychodził jako sam
czerwiec–sierpień 2023 (bez rozbicia grzanie/CWU, bo `sensor.pompa_heating`/
`sensor.pompa_hot_water` mają historię dopiero od 2023-10). Zamknięty sezon
z danymi pokrywającymi mniej niż ~166 dni (4000 h) jest teraz pomijany
całkowicie zamiast pokazywać myląco niepełne liczby; sezon w toku pokazywany
zawsze, nawet z 1 dniem danych. 4 nowe testy (568 razem).

## [0.39.0] — 2026-09-28

Pompa ciepła × PV — prawdziwy koszt grzania i CWU (Etap 1: backend/dane;
UI w kolejnym wydaniu). Pełny opis, wzory i uzasadnienie decyzji projektowych:
`pv_roi_tracker/docs/ROADMAP_HEATPUMP.md`.

**Nowy blok `heatpump` w `/api/data`** (`null` dopóki `heatpump_energy_entity`
nie skonfigurowane lub jeszcze nic nie pobrano):
- Godzinowa atrybucja zużycia pompy do PV / baterii / sieci (szczyt/dolina)
  — pompa dostaje TAKI SAM miks źródeł co cały dom w danej godzinie
  (proporcjonalnie do jej zużycia względem zużycia domu); bateria ma
  własny koszt jednostkowy śledzony metodą średniej ważonej ładowań
  (z PV = koszt utraconej sprzedaży RCEm, z sieci = cena strefy tej godziny).
- Koszt w **dwóch wersjach obok siebie**: gotówkowej (PV = 0 zł, płaci się
  tylko za kWh z sieci) i ekonomicznej (każda kWh ma cenę — z PV/baterii po
  RCEm miesiąca, utracona sprzedaż).
- Podział kWh pompy na **grzanie / CWU / inne** godzinowo, wg udziału trybu
  pracy w danej godzinie (`sensor.pompa_heating`/`sensor.pompa_hot_water`).
- Agregaty **miesięczne** i **sezonowe** (sezon grzewczy wrzesień–sierpień):
  kWh, źródła, koszt got./ekon., % pokrycia PV+bateria, stopniodnie (HDD,
  baza 15°C domyślnie) i kWh/zł grzania na stopniodzień — do uczciwego
  porównania sezonów niezależnie od tego, jak mroźna była zima. Sezon w toku
  ma dodatkowo agregat „do tej samej daty" dla porównania z poprzednimi
  sezonami bez czekania na ich zamknięcie.
- Godziny, w których zużycie pompy przewyższa policzone zużycie całego domu
  (inny tor pomiarowy licznika pompy) są flagowane jako anomalia i liczone
  do sieci — nie zaniżają sztucznie kosztu.

Bez licznika ciepła — celowo brak COP i zł/kWh ciepła; porównanie sezonów
idzie przez stopniodnie, nie przez uzysk cieplny.

**Nowe moduły**: `pv_roi_tracker/heatpump.py` (czyste funkcje obliczeniowe,
47 nowych testów) + `pv_roi_tracker/heatpump_store.py` (cache godzinowy,
wzorzec `battery_store.py`) + `live_reader.get_heatpump_hours()` (godzinowe
LTS pompy, w paczkach miesięcznych — job `heatpump` codziennie o 05:45 +
przebieg w tle przy starcie; pierwszy start dociąga historię od 2023-06,
może potrwać kilka minut).

**Nowe opcje** (z sensownymi domyślnymi dla tej instalacji — puste
`heatpump_energy_entity` wyłącza funkcję): `heatpump_energy_entity`,
`heatpump_heating_hours_entity`, `heatpump_dhw_hours_entity`,
`heatpump_outdoor_temp_entity`, `heatpump_hdd_base_temp`.

Brak nowych sensorów MQTT w tym wydaniu — wyłącznie backend/dane.

## [0.38.0] — 2026-09-27

Kafel "Rok do roku" na stronie głównej — dane wprowadzone w v0.37.0 mają teraz UI.
Zastępuje wykres "Wachlarz spłaty" w tym miejscu; wachlarz przeniesiony do
zakładki **Wykresy** (pierwszy wiersz), bez zmian samej treści.

**Nowy kafel** (pełna szerokość, nad wykresem miesięcznych oszczędności):
- **MTD** — te same dni bieżącego miesiąca vs rok temu: kwota, Δ zł/%, rozbicie
  na 5 przyczyn (produkcja, autokonsumpcja, cena zakupu, cena RCEm, arbitraż),
  kontekst (produkcja/zużycie/autokonsumpcja r/r).
- **YTD** — tabela ten rok / rok temu / Δ (oszczędności, koszt netto sieci,
  produkcja, zużycie, autokonsumpcja), tempo roku (projekcja vs pełny rok
  poprzedni), zwijane rozbicie przyczyn.
- **Przełącznik metody wyceny eksportu** bieżącego miesiąca — "Szacunek RCE"
  (domyślny) / "RCEm rok temu"; przełącza wyłącznie już pobrane dane, bez
  ponownego zapytania do serwera.
- **Wykres wyścigu** narastająco (rok bieżący do dziś vs pełny rok poprzedni),
  przełącznik metryki: oszczędności / produkcja / koszt netto sieci.

Brak nowych sensorów MQTT — wyłącznie zmiana UI web (`/api/data`'s `yoy` już
istniał od v0.37.0). Pełny opis: `pv_roi_tracker/docs/ROADMAP_YOY.md`.

## [0.37.0] — 2026-09-27

Dane pod nowy kafel "Rok do roku" na stronie głównej (zastąpi wykres "Wachlarz
spłaty" w v0.38.0 — na razie tylko backend, zero zmian w UI). Pełny opis,
wzory i backtest: `pv_roi_tracker/docs/ROADMAP_YOY.md`.

**Nowy blok `yoy` w `/api/data`:**
- MTD — te same elapsed dni bieżącego miesiąca vs rok temu (np. 1–26 września
  obu lat, nie liczone niedokończone "dziś").
- YTD — od 1.01 do dziś vs tę samą liczbę dni rok temu (miesiące zamknięte
  sparowane rok do roku + okno MTD).
- Addytywne rozbicie Δ oszczędności na 5 przyczyn — produkcja (pogoda),
  autokonsumpcja, cena zakupu, cena RCEm, arbitraż baterii; suma pięciu
  efektów równa się Δ oszczędności co do grosza (tożsamość algebraiczna,
  potwierdzona testem).
- Projekcja tempa roku (pełny rok poprzedni × tempo YTD) i serie do wykresu
  "wyścigu" narastająco (rok bieżący vs poprzedni).
- Dwie metody wyceny eksportu bieżącego miesiąca, wybór w UI w v0.38.0
  (domyślnie `estimate`): cena RCE ważona profilem eksportu ze skorygowaną
  medianą z ostatnich 6 zamkniętych miesięcy, albo realna RCEm sprzed roku
  (empirycznie gorsza — zostawiona jako opcja, nie domyślna).

**Naprawione w trakcie budowy, przed wdrożeniem** (złapane na żywych danych,
nie w produkcji): pierwsza wersja szacunku RCEm liczyła prostą (nieważoną)
średnią z 24 godzin/dobę — zawyżała cenę eksportu bieżącego miesiąca ~2×,
bo nasz eksport PV skupia się wyłącznie w tanich południowych godzinach
nadpodaży słońca, a prosta średnia dobowa waży też drogie godziny
wieczorne/nocne. Poprawiona wersja reużywa istniejącą w module `rce_hourly`
metodę ważenia eksportem (`compare_month`), zweryfikowaną wprost na żywym
HA i oficjalnym API PSE — zgodność co do 4. miejsca po przecinku z liczbą,
którą add-on już wcześniej publikował gdzie indziej (`rce_comparison`).

Nowy moduł `pv_roi_tracker/yoy.py` (czyste funkcje, bez I/O) +
`live_reader.get_energy_window()` (godzinowe long-term-statistics dla
dowolnego okna dat) + `rce_hourly.estimate_current_month_feedin_price()`.
15 nowych testów (`tests/test_yoy.py`); pełny pakiet: 518 passed, 13 skipped.

## [0.36.0] — 2026-09-10

Zgłoszenie: w sekcji "Depozyt — faktury vs falownik (rekonsyliacja zasileń)"
2026-06/07/08 pokazywały "jeszcze niezaksięgowane", mimo że faktury za lipiec
i sierpień były już wgrane i sparsowane. Diagnoza na żywych danych produkcyjnych
(add-on 0.35.5) i na oryginalnych PDF-ach faktur — pełny opis w
`pv_roi_tracker/docs/BLUEPRINT.md`.

**Przyczyna źródłowa**: od ok. 2026-05 Tauron zaczął czasem drukować w polu
"Depozyt z okresów poprzednich" samą kwotę pobraną z rachunku za energię
("1. Sprzedaż energii elektrycznej"), zaczepioną na jego wartości — nie
prawdziwe saldo depozytu (dzieje się to, gdy realne saldo przewyższa rachunek,
czyli latem, gdy eksport > import). Potwierdzone na 4 kolejnych fakturach
(05-08/2026): obie liczby identyczne co do grosza. Skutki w rekonsyliacji:
- kolumna "Faktury (Tauron)" mierzyła rachunek za energię, nie zasilenie
  depozytu → fałszywe różnice +55%, +73%, +14,6% na miesiącach 2026-03..05;
- `anchor_balance` = 0,00 zł mimo `balance_model` = 329,45 zł (formuła
  `max(0, previous − used)` z zaczepionej faktury zawsze wychodzi 0);
- struktura wiekowa partii (`lots`) skalowana 0,74× do tej fałszywej kotwicy.

Osobno: detekcja "lagu księgowania" (ile miesięcy mija między eksportem a
zaksięgowaniem przez Taurona) systematycznie wybierała lag=3 zamiast
prawdziwego lag=1 — algorytm oparty na błędzie bezwzględnym (MAE) faworyzuje
większy lag na rosnącym szeregu (wiosna→lato 2026), bo porównanie ze starszą,
niższą wartością daje mniejszy błąd bezwzględny mimo gorszego dopasowania
proporcjonalnego.

### Fixed

- **`invoice_parser.py`**: nowe pole `energy_sale_gross_pln` (linia
  "1. Sprzedaż energii elektrycznej") i pochodna flaga `deposit_capped`
  (True gdy `deposit_used_pln` ≈ `energy_sale_gross_pln`). Genuinely
  opcjonalne — najstarszy layout faktury (2023-2025 Q1-Q3) nie ma
  pojedynczej linii sumarycznej, tylko rozbicie na strefy, więc brak nie
  generuje ostrzeżenia. Obie faktury (zwykła i korekta) liczone z tej samej
  scopowanej sekcji co reszta pól depozytu.
- **`invoice_layouts.py`**: `energy_sale_total` dodany do `LEARNABLE_FIELDS`
  — uczenie layoutów obejmuje też to pole.
- **`invoice_store.py`**: `effective_by_month()` przenosi `deposit_capped` i
  `energy_sale_gross_pln` z najnowszej korekty miesiąca (overlay spójny z
  resztą pól depozytu).
- **`deposit.py`**: wiersze rekonsyliacji dostają pole `status` —
  `'ok'` / `'capped'` / `'gap'` / `'unposted'` — zamiast jednej etykiety
  "jeszcze niezaksięgowane" dla wszystkich braków. Faktura capped (sama lub
  poprzednia w łańcuchu, od której zależy `after(M−1)`) pomija wpis zamiast
  publikować fałszywą liczbę. Miesiące `capped` wykluczone z sum Σ. Kotwica
  salda (`anchor_balance`/`balance_estimate`) = `None` z nowym polem
  `anchor_source: 'faktura'|'model'`, gdy najnowsza faktura jest capped —
  zamiast fałszywego 0 zł. Detekcja lagu: `DEFAULT_POSTING_LAG` 2→1
  (fizyczne minimum — RCEm za eksport M publikowane w połowie M+1), metryka
  MAE → mediana `|log(implied/accrued)|` (odporna na trend rosnącego
  szeregu; zweryfikowane niezależnie na syntetycznych danych, że stary
  algorytm MAE myli lag, nowy nie).
- **`static/app.js`**: trzy odrębne etykiety w tabeli rekonsyliacji zamiast
  jednej ("jeszcze niezaksięgowane" / "nie do odczytania z faktury" z
  tooltipem / "brak faktury w łańcuchu"), fallback lagu 2→1, KPI "Stan
  bieżący" rozróżnia "brak faktur" od "faktura nie pokazuje salda".

### Changed (świadomie, nie regresja)

- Σ "z faktur (Tauron)" w sekcji rekonsyliacji **spadnie** względem 0.35.5 —
  miesiące capped (od 2026-05) wypadają z sumy, bo nie są zasileniem
  depozytu, tylko rachunkiem za energię. "Różnica skumulowana" zmieni się
  analogicznie.
- `balance_estimate`/`anchor_balance` pokażą "—" zamiast liczby, gdy
  najnowsza faktura jest capped — świadomie, żeby nie publikować fałszywego
  salda.

### Verified

503 testy (501 w 0.35.5 + 2 nowe w `test_deposit.py`; 2 istniejące
zaktualizowane pod nowy fallback lagu). Dwa nowe testy regresyjne zweryfikowane niezależnie
przed wpisaniem na sztywno: `test_lag_detection_resists_trend_bias_from_absolute_error`
(sprawdzony osobnym skryptem: stary algorytm MAE na tych danych wybiera
lag=2, nowy poprawnie 1) i `test_capped_invoices_excluded_from_reconciliation_and_anchor`.
Sanity check na prawdziwych danych produkcyjnych (rekordy + faktury z
działającego add-onu, capped ustawione wg realnie sprawdzonych PDF-ów
05-08/2026): `posting_lag_months=1`, miesiące 2026-04..07 poprawnie
`status='capped'`, 2026-08 poprawnie `'unposted'`.

## [0.35.5] — 2026-08-10

Follow-up to 0.35.4, found during that release's own post-deploy
verification (not a fresh report) — comparing the live `/api/data` after
deploy against the audit's predicted numbers showed 2023-12's
`effective_gross_per_kwh` still at 0.39, unchanged despite 0.35.4's fix.

Root cause: 0.35.4 fixed the case where `energy_amount_net` was **missing**
(`None`) by reconstructing it from rate × kWh. 2023-12's `energy_amount_net`
wasn't missing — it was stored as a **parser artifact**, ~1.0 PLN net on a
1703 kWh month whose own `energy_peak_net` rate (0.698 PLN/kWh) implies
~1189 PLN. Since the field was non-`None`, the "reconstruct only when
missing" check never fired and kept the bad value. Confirmed via
`_build_cost_breakdown`'s parallel `energia` series, which showed the same
1.0 PLN outlier against neighboring months' 350-900 PLN range and a
dist_var/energia ratio of 0.0 versus ~2.5-2.6 everywhere else — this exact
same latent bug was already present in `_build_cost_breakdown`
(pre-existing, not introduced by 0.35.4), just never independently
verified against live data before.

### Fixed

- **`web.py`**: new shared `_pick_amount(inv, amount_field, fallback)`,
  used by both `_build_cost_breakdown` and `_build_rate_trend`. Prefers the
  stored "wartość netto" amount, but falls back to the rate×kWh
  reconstruction when the stored figure is both non-`None` **and**
  implausible — below 20% of what the invoice's own rate implies
  (`_IMPLAUSIBLE_STORED_RATIO`). A margin generous enough that a
  genuinely small real amount (e.g. a near-zero OZE rate, or a low-import
  month already separately flagged by `_LOW_VOLUME_KWH`) is never
  second-guessed — only replaces values that are off by 5-10× or more.

### Verified

501 tests passing (498 in 0.35.4 + 3 new: two in `test_web_cost_breakdown.py`
reproducing the exact 2023-12 numbers, one confirming a genuinely-small
stored value is left alone). Live: `sensor.pv_roi_tracker_health` = `ok`,
`cost_breakdown.energia['2023-12']` and `rate_trend` both confirmed correct
after deploy.

## [0.35.4] — 2026-08-10

Wynik pełnego audytu integralności danych i logiki, zlecony wprost przez
użytkownika (nie zgłoszenie błędu) — pierwsze systematyczne sprawdzenie od
0.35.0/0.35.1. Metoda: snapshot `/api/data` na żywym stanie produkcyjnym (39
miesięcy, 37 faktur), krzyżowo z LTS Home Assistanta i kodem. Pełny raport:
`pv_roi_tracker/docs/AUDIT_2026_08_10.md`.

**Znaleziona jedna realna korupcja danych** (nie tylko logiki): `consumed_kwh`
dla 2026-05 i 2026-06 było zapisane jako `produced + imported` zamiast
`self_consumed + imported` — dokładnie ten sam błąd, który 0.35.0 miało
naprawić rebase'em, ale 0.35.1 zamroziło go z powrotem w miesiącach
rozliczonych fakturą (patrz niżej). Naprawiono punktowo na żywych danych przez
`/api/historic/patch` w trakcie audytu (642,8 / 698,4 kWh — zweryfikowane:
`total_savings`, ROI i `payback_date` bez zmian, bo liczą się z
`self_consumed_savings_pln`/`feedin_revenue_pln`, nie z `consumed_kwh`;
`autarky_pct` 45,0 → 46,2, `bill_comparison.total_saved` 14 270,12 → 13 808,09).
Reszta historii (37/39 miesięcy) przeszła audyt bez zastrzeżeń: rekonsyliacja
faktur 37/37 z zerowym rozjazdem kWh, tożsamość `produced = exported +
self_consumed` co do 0,1 kWh, arytmetyka oszczędności co do grosza, `sensor.
pv_roi_tracker_health` = `ok` przez cały audyt.

### Fixed

- **`rebase.py`** — miesiące rozliczone fakturą przestają zamrażać
  `consumed_kwh` wholesale. To pole nie jest fakturowane przez żadną pozycję
  na Tauronie (w przeciwieństwie do `produced_kwh`/`exported_kwh`/
  `purchased_kwh`/cen, które faktura *rzeczywiście* stwierdza i które nadal
  są nietykalne) — `_freeze_month()` teraz przelicza je z już-zamrożonych
  `self_consumed_kwh + purchased_kwh`, dokładnie tak jak dla miesięcy
  nierozliczonych. Bez tego błąd zapisany przez wadliwy sensor pozostawał
  zamurowany na zawsze w każdym miesiącu, który się kiedykolwiek rozliczył.
  Zasada „faktura jest ostateczna" dotyczy tylko pól, które faktura faktycznie
  podaje.
- **`invoice_store.py`** — `needs_training` liczy się teraz z ostrzeżeń
  parsera zamiast być zawsze `False`. Faktura 2024-01 miała 5 ostrzeżeń o
  brakujących opłatach stałych (mocowa/abonament/składnik stały
  sieciowy/jakościowa/`fixed_total_net`) i mimo to nigdy nie trafiała do kolejki
  treningu layoutu — `cost_breakdown` dla tego miesiąca cicho zaniżał
  `grand_total_net` o te kwoty. Rozróżnia „pole naprawdę nieznalezione" (flaguje)
  od „pole nieznalezione, ale użyto sensownego domyślnego 0" i od `walidacja:`
  (kontrola wiarygodności wartości, którą parser znalazł — nie błąd parsowania).
- **`web.py` (`_build_rate_trend`)** — `effective_gross_per_kwh` rekonstruuje
  teraz brakujące składniki zmienne (energia/dist_var/jakościowa/OZE/
  kogeneracja) przez stawka×kWh, tym samym mechanizmem co `_build_cost_
  breakdown` już od dawna używa — wcześniej brakujący `energy_amount_net`
  liczył się cicho jako 0 (2023-12: 0,39 PLN/kWh przy 1703 kWh importu, gdy
  faktura implikowała ~1,20). Zwraca `None`, gdy składnik energii jest
  całkowicie nieodtwarzalny, zamiast dalej liczyć bez niego. Nowa flaga
  `low_volume` (< 30 kWh importu) oznacza miesiące, w których opłaty stałe
  rozłożone na garstkę kWh winduje wynik matematycznie poprawnie, ale
  nieprzydatnie (2024-06: 9 kWh → 5,26 PLN/kWh) — `latest_effective_gross_
  per_kwh` i `yoy_effective_gross_pct` pomijają takie miesiące zamiast
  publikować nagłówkowo skok wywołany wolumenem, nie ceną. Usunięto też
  martwy blok kodu (`vat_total`/`energy_net` liczone i odrzucane `pass`em).
- **`roi.py`** — `net_profit` nie jest już przycinane do `max(0, …)`. Ujemna
  wartość przed spłatą inwestycji jest poprawną informacją (już dostępną
  odwrotnie w `remaining_to_recover`) — przycięcie czyniło sensor
  nieodróżnialnym od „brak danych" przez lata. `months_to_payback`/
  `years_to_payback` liczą się teraz z tego samego sezonowego chodnika co
  `payback_date_seasonal`, zamiast z osobnej płaskiej średniej — obie miary
  różniły się na żywych danych o ~2 miesiące (28,8 vs ~31), dając dwa
  sprzeczne sensory na pytanie „kiedy zwrot". `degradation_analysis()`
  wyklucza z regresji trendu okno kroczące obejmujące niepełny miesiąc
  uruchomienia (2023-06, tylko 173,9 kWh — instalacja ruszyła 27/06) — ten
  jeden, skrajnie dźwigniowy punkt (leży na początku serii) winduje trend z
  realnych +3,29%/rok do +4,24%/rok na żywych danych; na instalacji z
  faktyczną degradacją mógłby analogicznie zamaskować `warranty_flag`.
- **`publisher.py`** — `state_class` sensora `net_profit` zmienione z
  `total_increasing` na `measurement` (może być teraz ujemne i
  nie-monotoniczne, co `total_increasing` odrzuca).

### Added

- `pv_roi_tracker/docs/AUDIT_2026_08_10.md` — pełny raport audytu: co
  zweryfikowano jako zdrowe (z dowodami), co naprawiono, co świadomie
  zostawiono do decyzji użytkownika (rozjazd `deposit.balance_model` vs
  `balance_estimate`, 236,36 vs 103,84 PLN — oba poprawne matematycznie,
  różna definicja „salda", nie błąd).
- 92 nowe/zmienione testy (406 → 498) pokrywające każdą z powyższych
  poprawek, w tym dwie dosłowne regresje odtwarzające rzeczywisty incydent:
  skorumpowany `consumed_kwh` na rozliczonym miesiącu (`test_rebase.py`) i
  skażony trend degradacji (`test_roi.py`).

## [0.35.3] — 2026-08-03

Follow-up do 0.35.1/0.35.2, znaleziony przez powiadomienie: *"Stan: degraded.
Problemy: energy_balance"*. Weryfikacja całego add-onu potwierdziła, że
wszystko inne działa poprawnie (poll co 30 min zielony, brak wyjątków w
logach, wersja/release zgodne) — jedyny problem to sam health-check.

0.35.2 nauczyło automatycznego healera, że rozjazd bilansu na miesiącu
rozliczonym fakturą jest diagnostyką, nie powodem do naprawy
(`_heal_action` → `skip_reconciled`). **Health-check (`balance.check_all()`,
wołany z `poll_and_publish()`) o tej regule nie wiedział** — nadal zgłaszał
te same 7 rozliczonych miesięcy (2023-06, 2025-01, 2025-10/11/12,
2026-01/02) jako `breach`, trzymając `sensor.pv_roi_tracker_health` w stanie
`degraded` **na stałe**, bo nic ich nigdy nie naprawi.

Drugi, niezależny defekt: próg 10% w `compute_balance()` był wyłącznie
względny. Wszystkie 7 spornych miesięcy to miesiące o niskiej produkcji
(174–368 kWh) z rozjazdem bezwzględnym 30–85 kWh — ten sam rozjazd w
miesiącu letnim (~850 kWh) daje <10% i nigdy nie alarmuje. Nawet po
naprawie pierwszego defektu, alarm wróciłby na żywym, jeszcze
nierozliczonym grudniu/styczniu.

Zbadano też *dlaczego* obie rodziny liczników produkcji się rozjeżdżają:
`sensor.energy_pv` (źródło „solar" w Energy Dashboard) całkuje metodą
`left` szablon, który mnoży moc DC falownika przez 0.90/0.95/0.98 zależnie
od pasma mocy — przy niskim nasłonecznieniu produkcja siedzi głównie w
pasmach ×0.90/×0.95, więc `energy_pv` strukturalnie zaniża, najmocniej
zimą. Potwierdzone zbiorczo: `total_produced_kwh` 21 746,6 kWh vs
`sensor.inverter_total_yield` 22 192,64 kWh na przestrzeni 2023-06..2026-07
= −446 kWh (−2,0%), skupione w miesiącach o niskiej produkcji. To
oczekiwane zachowanie łańcucha czujników, nie błąd danych — kWh
rozliczeniowe (eksport/import z licznika Tauron) są nietknięte. Żadna
konfiguracja HA (`template.yaml`, `sensors.yaml`, Energy Dashboard) nie
została zmieniona — decyzja użytkownika.

### Fixed

- `balance.compute_balance()`: breach wymaga teraz **obu** warunków —
  `diff_pct > 10%` ORAZ `|diff_kwh| > 100 kWh` (nowy `ALERT_MIN_ABS_KWH`).
  Ten sam próg obowiązuje automatycznego healera (przez
  `_heal_month_if_needed()`), więc nie przebuduje już żywego zimowego
  miesiąca z tego samego powodu.
- `balance.check_all()` przyjmuje teraz opcjonalny `reconciled: set[(year,
  month)]` i pomija te miesiące — dokładnie ta sama reguła co
  `_heal_action`'s `'skip_reconciled'`. `poll_and_publish()` w `main.py`
  przekazuje `_reconciled_months()`, tak jak robi to już healer.
  Domyślne `None` = bez zmian dla innych wywołań.

### Added

- `/api/data`: każdy miesiąc niesie teraz `cross_family_produced_kwh`,
  `balance_residual_kwh` i `balance_reconciled` — wcześniej te pola nigdy
  nie wychodziły przez API mimo że były liczone.
- Zakładka *Historia miesięczna*: zwijana sekcja *„Diagnostyka: rozjazd
  rodzin produkcji"* — tabela Δ kWh/Δ % dla miesięcy z policzoną drugą
  rodziną, miesiące rozliczone oznaczone. Wyłącznie informacyjne, nie
  wpływa na stan zdrowia.

## [0.35.2] — 2026-08-02

Follow-up do 0.35.1, znaleziony przez pytanie użytkownika wprost: "will rcem
updates or invoice corrections work - they wont be locked?" Sprawdzenie
każdej ścieżki zapisu do `historic.json` potwierdziło, że RCEm i korekty
faktur NIE są blokowane (piszą bezpośrednio przez `_mutate_month()`,
niezależnie od `rebase.py`) — ale ujawniło inny, realny problem: **automatyczny
healer startowy nie miał żadnej ochrony rozliczonych fakturą miesięcy.**

`_scan_and_heal_all_months()` odpala się na każdym starcie add-onu i przy
codziennej weryfikacji zamknięcia miesiąca; gdy `_heal_month_if_needed()`
wykryje rozjazd bilansu (>10% między dwiema rodzinami produkcji, patrz
`balance.py`), bezwarunkowo odtwarza cały miesiąc ze statystyk LTS przez
`replace_month()` — który zachowuje tylko `tariff`/`rcem_status`, nadpisując
resztę, w tym `produced_kwh`/`battery_*`/`specific_yield`.

Przed 0.35.1 to nie był problem: rozliczone miesiące miały
`cross_family_produced_kwh = None`, więc `compute_balance()` zwracał
`incomplete` i healer nigdy się nie odpalał na nich. **Rebase 0.35.1
uzbroił ten healer** — uzupełnił to pole na wszystkich 37 rozliczonych
miesiącach, a 7 z nich (2023-06, 2025-01, 2025-10/11/12, 2026-01/02)
przekracza próg 10%. Bez tej poprawki, przy najbliższym restarcie add-onu
te miesiące zostałyby cyklicznie nadpisywane — dokładnie to, czemu miał
zapobiec 0.35.1 ("invoice should be always final"). Nic nie zostało
uszkodzone — add-on nie restartował się między rebase'em a tą poprawką.

### Fixed

- `_scan_and_heal_all_months()` pomija naprawę (`replace_month`) dla
  miesiąca rozliczonego fakturą, jeśli powodem jest rozjazd bilansu —
  loguje ostrzeżenie i dodaje do nowej listy `skipped` zamiast nadpisywać.
  Miesiąc rozliczony fakturą, ale bez żadnych danych (`no_data`), nadal
  jest naprawiany — pusty wiersz nie ma nic finalnego do stracenia, a
  `reconcile_pending_invoices()` i tak zaraz potem nakłada rozliczone pola
  na tym samym starcie.
- `_heal_month_if_needed()` zwraca teraz `(kod, opis)` zamiast gołego
  zdania — `_scan_and_heal_all_months()` potrzebowała stabilnego kodu
  (`'no_data'`/`'balance_breach'`), nie tekstu do dopasowania.
- Nowa czysta funkcja decyzyjna `_heal_action(reason, reconciled)` —
  wydzielona z pętli healera specjalnie po to, żeby ta konkretna regresja
  była testowalna bez odpalania schedulera/live_reader (ta sama konwencja
  co reszta `main.py`'s testowalnych helperów).

482 testy przechodzą (478 + 4 nowe dla `_heal_action`).

## [0.35.1] — 2026-08-02

Poprawka na żądanie użytkownika po przejrzeniu wyników `simulate()` z 0.35.0:
"for the past data that exists on the invoices and is reconciled - I want to
keep it as final data, even if it's slightly off from inverter data. invoice
should be always final."

**Problem:** rebase 0.35.0 chronił przy `apply()` tylko pola faktycznie
rozliczone fakturą (`historic_store._RECONCILE_FIELDS`: import/eksport/
autokonsumpcja/ceny) — ale `produced_kwh`, `battery_charge_kwh`,
`battery_discharge_kwh` i `specific_yield` i tak dostawały świeżo przeliczoną
wartość z LTS, nawet dla miesięcy z rozliczoną fakturą. Symulacja na
realnych danych (38 miesięcy, 2023-06 do 2026-06, wszystkie rozliczone)
pokazała to wprost: `produced_kwh` zmieniało się mimo że miesiąc miał
zamknięty rachunek.

### Changed

- **Miesiąc rozliczony fakturą jest teraz zamrożony w całości**, nie tylko
  we wskazanych polach. `rebase._build()` w ogóle nie wywołuje już pełnego
  przeliczenia z wielu encji (`fetch_month`/`read_month_from_statistics`)
  dla takich miesięcy — zamiast tego kopiuje stary rekord bit w bit.
  Jedyny wyjątek: `cross_family_produced_kwh` (i wyliczone z niego
  `balance_residual_kwh`) — to pole diagnostyczne, nigdy nie było
  rozliczane fakturą ani używane do żadnej kwoty, więc jego odświeżenie nie
  narusza zasady "faktura jest ostateczna".
- Nowa, tania funkcja `live_reader.fetch_cross_family_produced()` —
  odczyt LTS dla jednej encji (`sensor.inverter_total_yield`) zamiast
  pełnego zestawu ról Energy Dashboard, właśnie do tego odświeżenia.
- Raport `simulate()`/`apply()` ma teraz pole `frozen: bool` na każdym
  miesiącu, żeby jawnie widzieć, które miesiące zostały zamrożone przez
  rozliczenie fakturą, a które przeszły pełny rebuild.
- Przy okazji: `_fetch_lifetime_month_stats`/`get_ha_tariff_stats` mają teraz
  ograniczony zakres zapytania (`[ten miesiąc, następny miesiąc)` zamiast
  bez końca aż do "teraz") — zapobiega zapytaniom >30s przy przeliczaniu
  starszych miesięcy z wieloma encjami naraz.

## [0.35.0] — 2026-08-02

Audyt na żądanie użytkownika: "make sure every kWh is accounted". Diagnoza
przeszła przez kilka poprawek własnego rozumowania po drodze — udokumentowane
tu w całości, łącznie z tym co się okazało nieprawdą, bo to ważne dla
zrozumienia dlaczego add-on teraz czyta encje inaczej.

**Co się potwierdziło:** `sensor.house_consumption_energy_monthly` (dotąd
źródło `consumed_kwh`) rozjeżdża się z własnym źródłem
`sensor.house_consumption_energy_total` o +12% do +82% w zależności od
miesiąca (gorzej w miesiącach z większą aktywnością baterii oddającej do
sieci). Przyczyna: `house_consumption_energy_total` to `state_class: total`
(nie `total_increasing`) — może chwilowo spadać, gdy bateria oddaje do sieci
szybciej niż rośnie produkcja. `utility_meter` HA traktuje każdy spadek
źródła jako "reset licznika" i po prostu kontynuuje sumowanie od nowej,
niższej wartości zamiast odjąć różnicę — więc każdy taki spadek w ciągu
miesiąca dolicza się na plus. Potwierdzone przez porównanie `utility_meter`
z jego własnym źródłem (nie z danymi historycznymi) dla tych samych miesięcy.

**Co się NIE potwierdziło (wycofane w trakcie sesji):** początkowa teza, że
`produced_kwh` był zaniżony nawet o 40% w niektórych miesiącach — to był
artefakt porównania *starych zapisanych danych* z *aktualnym stanem
sensorów*, nie uczciwe porównanie. Sprawdzone poprawnie (ten sam `utility_meter`
vs jego własne źródło, na żywo) różnica to normalne 0,6-6,5%.

**Największa korekta — dlaczego dobór encji się zmienił.** Pierwotna wersja
tej zmiany wybrała `sensor.inverter_total_yield` jako kanoniczne źródło
produkcji, dopasowując po nazwie. To było zgadywanie — `ha_manage_energy_prefs`
pokazał, że rzeczywisty HA Energy Dashboard używa **innej** encji
(`sensor.energy_pv`, różni się od `inverter_total_yield` o ~6,5% dla marca
2026 — to inny sensor integrujący inny odczyt mocy, nie "błąd"). Add-on teraz
**czyta konfigurację Energy Dashboard w czasie działania**
(`energy/get_prefs` przez WebSocket) zamiast zgadywać encję po nazwie — więc
zawsze podąża za tym, co użytkownik ma skonfigurowane, także po zmianie.

### Added

- `live_reader.get_energy_dashboard_sources()` — dynamicznie odczytuje role
  solar/grid_import/grid_export/battery_charge/battery_discharge z
  `.storage/energy`; fallback per-rola jeśli Energy Dashboard nie jest
  skonfigurowany. Odświeżane raz na start + raz dziennie (03:00,
  `energy_prefs_refresh_job`).
- `balance.py` — nowy, jedyny realny cross-check w tym kodzie: porównuje
  `produced_kwh` (rodzina Energy Dashboard) z `cross_family_produced_kwh`
  (rodzina `inverter_total_yield`) tego samego miesiąca; rozjazd >10%
  przełącza `sensor.pv_roi_tracker_pv_roi_tracker_health` na `degraded`.
  (Pierwsza wersja tego modułu liczyła dwa rezydua z `produced/exported/
  self_consumed/consumed/purchased` na jednym rekordzie — okazało się to
  tautologią: `self_consumed`/`consumed` są algebraicznie wyliczane z tych
  samych trzech wielkości co reszta, więc rezyduum zawsze wychodziło zero.)
- `rebase.py` — `simulate()`/`apply()`: przelicza każdy miesiąc z
  `historic.json` z liczników lifetime (dopasowanych do Energy Dashboard),
  pokazuje diff przed zapisem. `apply()` robi snapshot przed nadpisaniem i
  chroni pola rozliczone fakturą (faktura > sensor).
- Nowe endpointy `/api/historic/simulate-rebase` i `/api/historic/apply-rebase`.
- Nowy scheduled job `month_close_reconcile` (1. dnia miesiąca, 00:05) —
  bezwarunkowo nadpisuje prowizoryczny snapshot z 23:55 autorytatywnym
  odczytem z liczników lifetime.
- `misfire_grace_time=3600, coalesce=True` na każdym cron jobie (domyślny
  1 sekunda w APScheduler oznaczał, że każdy zator schedulera == pominięty
  bieg, bez ostrzeżenia).
- Healery (`_catch_up_missing_month_close`, `month_close_verify`) przelatują
  teraz WSZYSTKIE miesiące od pierwszego z danymi, nie tylko poprzedni —
  awaria trwająca ≥2 miesiące nie zostawia już starszej luki na zawsze.
- Nowe pola `MonthlyRecord` (schema_version 1→2, bez migracji — stare
  rekordy po prostu czytają się z tymi polami jako `None`):
  `self_consumed_source`, `balance_residual_kwh`, `battery_charge_kwh`,
  `battery_discharge_kwh`, `source`, `cross_family_produced_kwh`.

### Fixed

- **`consumed_kwh` już nie czyta się z `sensor.house_consumption_energy_monthly`**
  — liczony jako `self_consumed_kwh + purchased_kwh` z wielkości dopasowanych
  do Energy Dashboard. `self_consumed_kwh` jest teraz zawsze jawnie wyliczane
  (`produced − exported`), nie ma tu żadnego "zmierzonego" wariantu — ta
  instalacja nie ma osobnego licznika całego domu.
- Podział szczyt/pozaszczyt zakupu przełączony z `sensor.monthly_energy_peak`/
  `offpeak` na `sensor.daily_energy_peak`/`offpeak` (to one faktycznie
  odpowiadają wpisom `grid` w Energy Dashboard), więc suma podziału zgadza
  się z autorytatywnym importem co do grosza.
- `get_ha_tariff_stats` pytał statystyki HA od **północy UTC**, nie lokalnej
  — dla `Europe/Warsaw` to 01:00/02:00 czasu lokalnego, więc każdy
  odtworzony miesiąc tracił pierwsze 1-2 godziny (akurat w oknie taryfy
  pozaszczytowej i nocnego ładowania baterii).
- `get_hourly_energy`: ujemny `change` jest odrzucany (nie ucinany do zera),
  a godziny w dzień zmiany czasu na zimowy są sumowane, nie nadpisywane
  (dawniej gubiła się jedna godzina eksportu/importu co jesień).
- `_last_current` (cache ostatniego udanego odczytu bieżącego miesiąca) jest
  teraz przypięty do `(rok, miesiąc)` — nie może już podmienić właśnie
  zamkniętego, ewentualnie rozliczonego fakturą wiersza historycznego po
  przejściu na nowy miesiąc.
- Autarkia/wskaźnik autokonsumpcji ograniczone do 100% — przy mieszanych
  danych (stare nie przeliczone + nowe) mogłyby wcześniej pokazać >100% bez
  żadnego ostrzeżenia.

### Fixed (znalezione podczas własnego code review przed commitem)

- `read_current_month()` czytał szczyt/pozaszczyt z sensorów **dobowych**
  (`sensor.daily_energy_peak`/`offpeak`) przez zwykły odczyt stanu zamiast z
  LTS — te resetują się co dobę, więc odczyt dawał tylko "dziś", nie "od
  początku miesiąca". Potwierdzone na żywo 2 dni w sierpień 2026:
  `monthly_energy_offpeak`=7,58 kWh vs `daily_energy_offpeak`=2,49 kWh.
  Naprawione: te same liczniki dobowe, ale przez LTS `period=month` (co
  poprawnie integruje niezależnie od własnego cyklu resetu sensora), z
  fallbackiem na stare liczniki miesięczne gdy LTS zawiedzie.
- `rebase._merge_month()` zostawiał `consumed_kwh` niespójne z przywróconym
  (rozliczonym fakturą) `self_consumed_kwh`/`purchased_kwh` — te dwa pola są
  w `historic_store._RECONCILE_FIELDS` i wracają do wartości z faktury, ale
  `consumed_kwh` zostawało przy świeżo przeliczonej wartości z LTS, więc
  432,02+84,32 ≠ 520,20 dla przykładowego lipca. Naprawione: `consumed_kwh`
  jest teraz przeliczane z przywróconych wartości.
- `rebase.apply()` nie przyjmował `roi_kwargs` — `roi_before`/`roi_after` w
  raporcie po cichu używały domyślnych `GROSS_INVESTMENT`/`SUBSIDY` z `roi.py`
  zamiast realnie skonfigurowanych opcji add-onu.

478 testów (421 bazowych + 57 nowych), wszystkie zielone.

## [0.34.0] — 2026-08-01

Incydent produkcyjny tego samego dnia: po restarcie add-onu (aktualizacja HAOS)
z UI zniknęły dane za lipiec 2026 — ROI 82,06% → 81,48%, „pozostało do spłaty"
9312 → 9611 zł.

**Root cause:** `historic.json` od 2026-05-03 zawierał puste wiersze-placeholdery
dla całego pozostałego kalendarzowego 2026 roku (lipiec–grudzień) — artefakt
importu pivota CSV z Google Sheets, który zasiewa po jednym wierszu na każdy
miesiąc roku, także przyszłe, z pustymi komórkami produkcji odczytanymi jako
`None`. `historic_store.append_month()` sprawdzał tylko klucz `(rok, miesiąc)`,
nie treść — `month_close_job` 2026-07-31 23:55 zobaczył, że wiersz „już
istnieje" i pominął zapis prawdziwego odczytu (862 kWh produkcji). Do restartu
UI pokazywało lipiec z pamięci procesu (`_last_current`); restart wyczyścił
cache i pusty wiersz z pliku wypłynął na wierzch. Ten sam mechanizm czekał na
sierpień i każdy kolejny miesiąc do grudnia. Dane za lipiec odtworzone ręcznie
przez istniejący `/api/historic/reread-month` ze statystyk długoterminowych HA
(przeżyły reset licznika) — zweryfikowane restartem add-onu.

### Fixed

- **`historic_store.append_month()` nadpisuje puste placeholdery** zamiast je
  pomijać — nowy `has_energy_data()` odróżnia „wiersz istnieje" od „wiersz ma
  dane"; `overwrite_empty=True` domyślnie. To jest właściwa poprawka błędu —
  wszystkie inne zmiany poniżej to dodatkowe warstwy zabezpieczeń.
- **Startowy catch-up (`_catch_up_missing_month_close`) używa nowego
  `month_has_data()`** zamiast `month_present()` — placeholder przechodził
  starą kontrolę obecności, więc backfill ze statystyk HA się nie odpalał.
- **`historic_store.prune_future_months()`** — przy starcie usuwa puste
  wiersze dla przyszłych miesięcy (obrona w głąb, na wypadek innej ścieżki
  zapisu omijającej powyższą poprawkę).
- **Nowy job „Month-close verify"** (1. dnia miesiąca, 01:00) — sprawdza, czy
  poprzedni miesiąc rzeczywiście ma dane; jeśli nie, odtwarza je ze statystyk
  HA tak jak startowy catch-up. Łapie przypadek, w którym add-on działał
  ciągle przez 23:55, ale sam zapis się nie powiódł.
- **Miesięczne powiadomienie o zamknięciu** wysyła teraz jawne ostrzeżenie,
  gdy rekord miesiąca brakuje lub nie ma danych, zamiast mylącego
  „oszczędności 0 zł" (dokładnie to pokazało powiadomienie z 2026-07-31
  23:55:20, mimo że lipiec faktycznie wyprodukował ponad 800 kWh).

+15 testów (`test_historic_store.py`: `has_energy_data`, nadpisywanie
placeholderów, `prune_future_months`; `test_main.py`: `month_has_data`,
w tym test odtwarzający dokładnie scenariusz incydentu). 421 zielonych
łącznie.

## [0.33.0] — 2026-07-25

Etap 3 z przeglądu 0.31.0/0.32.0 — trzy funkcje "insight" oparte na module
NPV/IRR i module RCE godzinowej dodanych wcześniej. Zero nowych sensorów
MQTT — wszystkie trzy żyją wyłącznie w UI.

### Added

- **Alarm degradacji vs gwarancja producenta** — `degradation_analysis()`
  liczy teraz `warranty_flag` ('uwaga'/'ok') porównując nachylenie trendu
  kroczącego uzysku 12-mies. z `panel_degradation_pct_year` (ta sama opcja
  co już używana do prognoz NPV/IRR od 0.31.0 — jedna wielkość fizyczna,
  dwa zastosowania). Badge na wykresie degradacji (zakładka Wykresy)
  ostrzega, gdy realny spadek wydajności jest szybszy niż zakładany w
  gwarancji.
- **Doradca RCEm→RCE z uwzględnieniem depozytu** — dotychczasowa
  rekomendacja w zakładce RCE vs RCEm liczyła tylko różnicę przychodu ze
  sprzedaży. Nowa druga karta (`rce_hourly.switch_advisor()`) dolicza roczny
  efekt wyższego limitu zwrotu depozytu przy rozliczeniu godzinowym (30%
  zamiast 20% — druga symulacja `deposit.calculate(refund_cap=0.30)` obok
  istniejącej) i łączy oba efekty w jedną rekomendację, tymi samymi progami
  ±10 PLN/mies. Osobna karta, nie podmienia poprzedniej — obie widoczne
  równocześnie.
- **Prognoza wieloletnia (zakładka "Prognoza 25 lat")** — skumulowany zwrot
  rok po roku do końca zakładanej żywotności instalacji (domyślnie 25 lat),
  z pasmem niepewności P10/P50/P90 (ten sam mechanizm statystyczny co
  wachlarz spłaty). Nowa funkcja `roi.forecast_lifetime()` reużywa
  wyodrębniony z `calculate()` helper `_build_lifetime_cashflows()` — ta
  sama definicja miesięcznego przepływu co licząca NPV/IRR, więc zakładka i
  sensory NPV/IRR nie mogą się rozjechać.

### Changed

- `roi.py`: logika budowy wektora przepływów pieniężnych na potrzeby NPV/IRR
  wyodrębniona z `calculate()` do współdzielonego `_build_lifetime_cashflows()`
  — czysty refaktor, identyczne wyniki NPV/IRR (zweryfikowane testami).

+13 testów (`test_roi.py` degradacja/prognoza, `test_rce_hourly.py`
doradca). 406 zielonych łącznie.

## [0.32.0] — 2026-07-25

Kontynuacja przeglądu z 0.31.0 (Etap 2 z zaakceptowanego backlogu): front
offline-first, zero zmian funkcjonalnych — wyłącznie JAK pliki są serwowane.

### Changed

- **Cały dashboard wydzielony z `web.py` do osobnych plików statycznych** —
  dotąd ~4060-liniowy string `_HTML` (bez podświetlania składni, bez
  lintowania, bez testów JS) zastąpiony przez `static/index.html`,
  `static/app.js`, `static/app.css` — czytane raz przy starcie, serwowane
  jawnymi route'ami (`/app.js`, `/app.css`, `/vendor/<plik>`) zamiast
  Flaskowego folderu `static/` (który emitowałby ścieżki bezwzględne
  `/static/...` — pod dynamicznym prefiksem ingress HA to 404). Ekstrakcja
  zrobiona skryptem (nie ręcznie) i zweryfikowana bajt-w-bajt identycznie ze
  starą treścią. `web.py`: 5511 → 1497 linii.
- **Chart.js i chartjs-chart-sankey zwendorowane lokalnie** — dotąd ładowane
  z `cdn.jsdelivr.net` bez fallbacku; awaria WAN/DNS dawała pusty dashboard.
  Te same przypięte wersje (4.4.3 / 0.12.1), teraz w
  `static/vendor/` i serwowane z tego samego hosta co reszta add-onu —
  dashboard działa offline.
- **Nagłówki cache zgodnie z konwencją CLAUDE.md** — `Cache-Control: no-store`
  na `/` i `/api/*` (mobilny WebView Companiona cache'uje agresywnie i nigdy
  nie rewaliduje — bez tego stary dashboard zostaje w cache po force-close);
  `public, max-age=31536000, immutable` na statyki wersjonowane `?v=<wersja>`
  (bump wersji = nowy URL, bezpieczne do cache'owania na zawsze). Badge
  wersji w UI istniał już wcześniej — teraz konwencja domknięta w całości.
- **Serwer produkcyjny: Flask dev server → `waitress`** (pinned
  `waitress==3.0.2`) — dev server jawnie ostrzegał w logu, że nie nadaje się
  do produkcji; podmiana jednej funkcji (`start_server()`), bez zmian API.

### Fixed

- **Podwójny `charset=utf-8` w nagłówku `Content-Type`** dla `/` i teraz
  też `/app.css` — Werkzeug dokleja własny `; charset=utf-8` do typów
  `text/*` bezwarunkowo, nawet gdy jeden już jest w przekazanym mimetype;
  przeglądarki to tolerowały, ale nagłówek był nieprawidłowy. Naprawione
  przez przekazywanie samego typu bez jawnego charsetu.

+10 testów (`test_web_static.py`) — nagłówki cache, brak `{{VERSION}}` w
serwowanym HTML, brak ścieżek bezwzględnych (regression guard na ingress),
brak zdublowanego charsetu. 393 zielonych łącznie.

## [0.31.0] — 2026-07-25

Pełny przegląd kodu produkcyjnego (361 testów → wynik: kilka konkretnych
defektów, z czego dwa dawały złe liczby lub groziły utratą danych). Ten
release naprawia wszystkie ustalenia oznaczone jako krytyczne/wysokie/średnie
w przeglądzie; kwestia interpretacji zegara przedawnienia depozytu (art. 4
ust. 11 OZE) zostaje świadomie bez zmian do czasu potwierdzenia na fakturze.

### Fixed

- **NPV i IRR były matematycznie przypięte do zera** — wektor przepływów
  urywał prognozę w chwili, gdy `remaining_to_recover` osiągał 0, więc
  suma wpływów (`total_savings + remaining_to_recover`) była tożsamościowo
  równa wypływowi (`gross_investment − subsidy`) — NPV zawsze ujemne,
  IRR zawsze ~0%, niezależnie od tego, jak dobrze pracuje instalacja
  (na żywych danych: NPV −2604 zł, IRR −0,61% przy ROI 81,89%). Teraz
  przepływy liczone są w pełnym horyzoncie życia instalacji
  (`asset_lifetime_years`, domyślnie 25 lat) z roczną degradacją mocy
  paneli (`panel_degradation_pct_year`, domyślnie 0,5%/rok) — ten sam wzorzec
  co już działający `battery_sim.summarize()`. `payback_date` bez zmian.
  Sensory `pv_roi_tracker_npv` / `pv_roi_tracker_irr_pct` — nowe wartości
  po restarcie.
- **Okno cichej utraty całej historii przy crashu w trakcie zapisu** —
  `historic.json`, `invoices.json` i `invoice_layouts.json` zapisywały się
  przez `rename(plik → .bak)` PRZED zapisem nowej wersji: crash / OOM / kill
  add-onu dokładnie w tym oknie zostawiał BRAK obu plików, a kolejny odczyt
  cicho zwracał pustą historię — pierwszy zapis nadpisywał wtedy też `.bak`.
  Kolejność odwrócona: kopia bieżącego pliku na `.bak` (oryginał
  nietknięty), potem atomowy `rename(.tmp → plik)` — plik docelowy nigdy nie
  znika. `_load_document`/`_load_doc` sięgają teraz po `.bak` też wtedy, gdy
  plik w ogóle nie istnieje (dotąd tylko przy błędzie parsowania).
- **Brak nadrabiania nieudanego month-close** — zamknięcie miesiąca odpalało
  się wyłącznie o 23:55 ostatniego dnia; jeśli add-on akurat nie działał
  (aktualizacja, restart HA, reboot hosta), miesiąc nigdy nie trafiał do
  `historic.json`, a licznik zerował się o północy — luka była trwała. Przy
  każdym starcie add-on sprawdza teraz, czy poprzedni miesiąc jest obecny,
  i jeśli nie — odtwarza go ze statystyk długoterminowych HA (ta sama
  ścieżka co ręczny `/api/historic/reread-month`), zanim ruszy rekonsyliacja
  faktur (faktura dla brakującego miesiąca wcześniej nie miała czego
  nadpisać).
- **Bieżący miesiąc liczony po zaszytych stawkach 1,23/0,63 zł** — opcje
  `tariff_peak_price`/`tariff_offpeak_price` zostały usunięte z `config.yaml`
  w 0.22.0, ale `run.sh` nadal wpadał w zaszyty fallback dla `buy_price`
  bieżącego miesiąca i stawki arbitrażu baterii. Każda zmiana taryfy
  wpisana w zakładce Taryfa była więc po cichu ignorowana aż do nadejścia
  faktury. Teraz stawki pochodzą z `tariff_config.effective_baseline()` —
  tej samej ścieżki co symulacja magazynu i rekonsyliacja faktur.

### Changed

- **Zależności przypięte na sztywno** (`==`, nie `>=`) — `paho-mqtt>=1.6.1`
  cicho rozwiązywał się do 2.1.0 i zgłaszał `DeprecationWarning: Callback
  API version 1 is deprecated`; API v1 znika całkowicie w paho 3.x, więc
  zwykły rebuild bez żadnej zmiany w kodzie własnym mógłby przestać
  startować. Publisher zmigrowany na `CallbackAPIVersion.VERSION2`.

## [0.30.3] — 2026-07-16

### Fixed

- **Korekty i noty nie rekonsyliują już historic.json** — faktyczny root cause
  incydentu 2026-03, odkryty przy weryfikacji 0.30.2: noty (i korekty) są
  składowane z `reconciled=False` na stałe, więc pętla po
  `invoice_store.pending()` przy KAŻDYM starcie/month-close rekonsyliowała je
  jak faktury rozliczeniowe. Nota nie niesie kWh (eksport/import = 0), więc
  nota K1NBN567872/025 dla 2026-03 zerowała eksport miesiąca po każdym
  restarcie add-onu — dlatego majowa rekonsyliacja faktury ani ręczny reparse
  nie były trwałe. Teraz `reconcile_pending_invoices()` pomija stuby, korekty
  i noty w obu grupach (pending + diverged), a mechanizm diverged z 0.30.2
  sam naprawia wyzerowany miesiąc przy najbliższym starcie. +2 testy
  odtwarzające scenariusz incydentu.

## [0.30.2] — 2026-07-16

### Fixed

- **Rekonsyliacja faktur odporna na „stale" flagę `reconciled`** — przy starcie
  i month-close `reconcile_pending_invoices()` porównuje teraz kWh
  (eksport/import) każdej faktury rozliczeniowej z rekordem w `historic.json`
  i ponownie rekonsyliuje miesiące, które się rozjechały — zamiast ufać
  flagi `reconciled` ustawionej raz na zawsze. Domyka to incydent 2026-03:
  rekonsyliacja przeszła złym parsem (pierwsza faktura w nowym layoucie
  Taurona), poprawka po treningu trafiła tylko do invoice store, a historic
  do czasu ręcznego reparse pokazywał eksport 0 kWh (wiersz „Falownik (model)
  = 0 zł" w tabeli rekonsyliacji depozytu). Faktura jest źródłem prawdy dla
  zamkniętych miesięcy — rozjazd nadpisuje też ręczne patche
  exported/purchased z `/api/historic/patch`. Korekty, noty i stuby są
  pomijane (jak dotąd nie rekonsyliują historic); operacja jest idempotentna
  (po naprawie kolejny start niczego nie zapisuje). Bez nowych encji,
  endpointów i zmian w UI.

### Changed

Porządki po przeglądzie kodu 0.30.0 — bez zmian funkcjonalnych; wyniki symulacji
bitowo identyczne (zweryfikowane testem parzystości starej i nowej wersji na
37 miesiącach syntetycznych danych, oba tryby arbitrażu).

- **Deduplikacja:**
  - `_vat_factor` / `_MULTIPLIER_FROM` importowane z `rce_hourly` zamiast
    trzeciej kopii reguły VAT ×1,23 od 2025-02,
  - domyślne stawki G12w (1,23/0,63) z `tariff_analysis` zamiast czwartej kopii,
  - współczynniki sezonowe i CV rezyduów współdzielone z `roi.py` — jedna
    implementacja na parach `(miesiąc, oszczędność)`, kopie `_rows` usunięte
    (poprawki modelu prognozy, jak fix P10/P90 z 0.29.0, obowiązują odtąd
    automatycznie w obu miejscach),
  - wspólny handshake WebSocket `live_reader._ws_statistics()` dla
    `get_ha_tariff_stats` i `get_hourly_energy` (dotąd dwie rozbieżne kopie).
- **Wydajność:** pełny przebieg symulacji ~3× szybszy (2,1 s → 0,7 s przy
  27 tys. godzin) — parsowanie kluczy godzinowych wycinkami zamiast `strptime`,
  jeden sort kluczy dla S1+S2; „Zapisz i przelicz" nie pobiera już LTS
  z HA (zmiana parametrów nie zmienia zmierzonych godzin — liczy z cache,
  dociąganie danych zostaje w cronie i przy starcie).
- **Czystszy payload:** wiersze `s2_months` bez martwych pól S1
  (strefy G12w, arbitraż, `rcem_estimated` — zawsze zerowe w S2); usunięty
  martwy warunek `cls` w kartach KPI.

## [0.30.0] — 2026-07-09

### Added

- **Zakładka „🔋 Magazyn +5 kWh"** — symulacja opłacalności dokupienia drugiego
  modułu magazynu (np. Huawei LUNA2000-5-E0, 7 599 zł). Analiza **marginalna**
  na godzinowych statystykach liczników (LTS od 2023-06): wirtualny moduł
  (+5 kWh / +2,5 kW) ładuje się energią, która fizycznie wyszła do sieci
  (istniejący magazyn pełny albo na limicie mocy) i rozładowuje przeciw
  faktycznemu importowi. Marża = uniknięty zakup wg strefy G12w (z kalendarzem
  świąt PL) − utracona sprzedaż RCEm − straty sprawności.
  - **Scenariusze:** S1 G12w+net-billing (opcjonalny „maksymalny" arbitraż
    dolina→szczyt), S2 taryfa dynamiczna z rozliczeniem RCEh (ceny godzinowe
    z cache `rce_hourly.json`, ujemne → 0 zł wg art. 4b ustawy o OZE),
    S3 sprzedaż z magazynu — próg opłacalności ceny RCE (informacyjny).
  - **Dwie perspektywy:** retro („gdybym miał moduł od 2023-06, zarobiłby X")
    i prognoza — sezonowy payback P10/P50/P90 (reuse `roi._walk_payback`),
    NPV @4% i IRR w horyzoncie 10 lat gwarancji.
  - **Panel degradacji:** ekwiwalentne cykle/mies., koszt przerobu 1 kWh
    (cena ÷ cykle życiowe × pojemność) vs realna marża/kWh, ostrzeżenie
    o słabym wykorzystaniu modułu.
  - **Konfiguracja w UI** (`/data/battery_config.json`, bez restartu):
    cena, pojemność, moc, sprawność, cykle życiowe, początek symulacji,
    arbitraż on/off, składnik dystrybucyjny taryfy dynamicznej.
  - Nowe moduły: `battery_sim.py` (czysta symulacja, 17 testów),
    `battery_store.py` (konfiguracja + cache godzinowy `/data/battery_sim.json`);
    `live_reader.get_hourly_energy()` (WS LTS, period=hour); job APScheduler
    codziennie 05:15 + pierwszy przebieg przy starcie (w tle).
  - Nowe API: `GET /api/data` → pole `battery_sim`;
    `GET/POST /api/battery_config`.
  - Nowe sensory MQTT: `PV Battery Expansion Avg Savings` (PLN/mies.),
    `PV Battery Expansion Payback` (lata).

### Fixed

- **Backup do `/share`** obejmuje teraz także `tariff_config.json`
  (wcześniej ręczna taryfa nie była backupowana) oraz nowe pliki
  `battery_config.json` i `battery_sim.json`.

## [0.29.0] — 2026-07-02

### Fixed

- **Prognoza spłaty P10/P90 była odwrócona.** W `roi.py` scenariusz optymistyczny
  (P10) używał `z=-1.28` (niższe oszczędności → **późniejsza** spłata), a
  pesymistyczny (P90) `z=+1.28` — czyli etykiety w tabeli „Optymistyczny/
  Pesymistyczny" pokazywały daty na odwrót (P10 wypadał po P90). Wykres wachlarza
  spłaty był poprawny, więc tabela KPI i wykres się rozjeżdżały. Zamieniono znaki
  `z` (P10 = `+1.28`, P90 = `-1.28`) + test regresji `p10 ≤ P50 ≤ p90`.
- **Sensory stawek jednostkowych (`rate_*`, `PLN/kWh`) miały błędny
  `device_class: monetary`.** Klasa `monetary` w HA wymaga jednostki walutowej;
  `PLN/kWh` powodował ostrzeżenia i blokował statystyki długoterminowe. Usunięto
  `device_class` z 9 sensorów per-kWh (jednostka bez zmian); opłaty stałe
  `fixed_*` (całe PLN/mies.) pozostają `monetary`.

## [0.28.1] — 2026-07-02

### Added

- **`POST /api/historic/reread-month`** (`{year, month}`) — nadpisuje zerowy
  rekord miesiąca danymi z długoterminowych statystyk HA, bez dostępu do
  kontenera. Użyte do naprawy czerwca 2026 po błędzie strefy czasowej.

## [0.28.0] — 2026-07-01

### Fixed

- **Krytyczna poprawka: strefa czasowa — month_close strzelał po resecie liczników.**
  Obraz Docker (`python:3.12-alpine`) nie zawierał pakietu `tzdata`, a `run.sh` i `config.yaml`
  nie ustawiały `TZ`. W efekcie APScheduler i `date.today()` działały w UTC zamiast
  `Europe/Warsaw`. Cron `day='last', hour=23, minute=55` strzelał o 23:55 UTC (01:55 CEST),
  czyli ~2 h **po** resecie liczników `utility_meter` (reset = 00:00 lokalnie = 22:00 UTC).
  Skutek: czerwiec 2026 zapisany jako 0 kWh / 0 zł, powiadomienie z zerami.

  Naprawione przez:
  - `Dockerfile`: `apk add --no-cache jq tzdata` — dodanie systemowych danych stref.
  - `run.sh`: `export TZ=$(jq -r '.timezone // "Europe/Warsaw"' ...)` — przekazanie strefy do procesu.
  - `config.yaml`: nowa opcja `timezone: "Europe/Warsaw"` (pole opcjonalne `str?`).
  - `main.py`: `BlockingScheduler(timezone=ZoneInfo(os.environ.get('TZ', 'Europe/Warsaw')))` —
    jawna strefa przy okazji naprawiła też buketowanie statystyk w `live_reader.py`.

- **Zabezpieczenie przed zerowym snapshotem.**
  `live_reader.read_current_month()` teraz zwraca `None` (zamiast rekordu z zerami)
  gdy `produced_kwh ≤ 5.0 kWh` przy `today.day == 1`. To sprawia, że `month_close`
  pominie snapshot i **nie wyśle** powiadomienia z zerami, nawet jeśli cron spóźni się
  po resecie. Próg 5 kWh jest bezpieczny — każdy pochmurny czerwiec w Polsce daje >5 kWh.

### Added

- **`_build_record()` helper w `live_reader.py`** — wydzielona matematyka budowania `MonthlyRecord`
  z surowych kWh. Używana przez `read_current_month()` i nową funkcję `read_month_from_statistics()`.

- **`live_reader.read_month_from_statistics(year, month)`** — backfill miesiąca z
  długoterminowych statystyk HA (WebSocket `recorder/statistics_during_period`). Statystyki
  przeżywają reset `utility_meter`, więc możliwe jest odtworzenie czerwcowych sum po fakcie.

- **`historic_store.replace_month(record)`** — nadpisuje istniejący rekord lub dopisuje nowy
  (w odróżnieniu od `append_month`, który jest idempotentny). Zachowuje `tariff` i `rcem_status`
  ze starego rekordu jeśli nowy ich nie zawiera. Używane przez CLI `reread-month`.

- **Nowe polecenie CLI `reread-month YYYY-MM`** — jednorazowe narzędzie do naprawy zerowego
  rekordu bez potrzeby dostępu do archiwum Tauron:
  ```
  python -m pv_roi_tracker.cli reread-month 2026-06
  ```
  Odczytuje sumy z HA, nadpisuje rekord w `/data/historic.json`. Cena RCEm zostanie
  doliczona automatycznie ok. 11 lipca przez istniejący mechanizm `backfill_rcem`.

- **10 nowych testów jednostkowych** (`tests/test_timezone_fix.py`): `_build_record` (2),
  `read_current_month` guard zero-reset (4), `replace_month` (4).

### Entities / services touched

| Encja / akcja | Zmiana |
|---|---|
| Wszystkie sensory MQTT add-onu | Dane za czerwiec 2026 wrócą do wartości rzeczywistych po `reread-month` |
| Nowe polecenie CLI `reread-month` | Jednorazowy backfill miesiąca ze statystyk HA |

## [0.27.1] — 2026-06-19

### Fixed

- Wersja techniczna bez zmian funkcjonalnych (naprawiono problem z paczkowaniem).

## [0.27.0] — 2026-06-18

### Added

- **Rachunek „bez PV vs z PV" (zakładka Wykresy)** — nowy wykres `billChart` porównuje miesięczny rachunek hipotetyczny (cały dom z sieci) z rzeczywistym kosztem zakupu po odjęciu przychodu z eksportu. Dwie serie słupkowe (bez PV / z PV) + linia zaoszczędzonych PLN. 2 nowe KPI: „Zaoszczędzone na rachunku łącznie" i „Rachunek z PV (suma)".

- **Trend stawek jednostkowych + efektywna cena all-in 1 kWh (zakładka Faktury)** — nowa sekcja z wykresem liniowym ewolucji stawek (energia szczyt/poza szczytem, sieciowa zmienna, jakościowa, OZE, kogeneracja, efektywna brutto all-in). KPI „Efektywna all-in brutto" i delta r/r. Widoczna, gdy wgrana ≥ 1 faktura.

- **Alert „miesiąc poniżej oczekiwań" — sensor MQTT + badge w UI (ficzer C)** — porównuje produkcję ostatniego zamkniętego miesiąca ze średnią tego samego miesiąca z poprzednich lat. Badge `⚠ poniżej` w tabeli Historii gdy odchylenie ≤ −10%. Dwa nowe sensory MQTT:

  | Sensor | Opis |
  |---|---|
  | `sensor.pv_roi_tracker_underperformance_pct` | Odchylenie produkcji od oczekiwania sezonowego (%) |
  | `sensor.pv_roi_tracker_underperformance_flag` | Tekst `ok` / `uwaga` — do automatyzacji HA |

- **CO₂ — ekwiwalenty + skumulowany wykres w czasie (ficzer F)** — istniejąca karta CO₂ rozszerzona o ekwiwalenty drzew (≈21 kg CO₂/drzewo/rok) i km jazdy autem (≈0.21 kg CO₂/km). Nowy wykres `co2Chart` na zakładce Wykresy: kumulatywna emisja uniknięta (kg / t) i ekwiwalent drzew.

- **37 nowych testów jednostkowych**: `bill_comparison` (4), `underperformance_analysis` (6), `_build_rate_trend` (7) + przypadki brzegowe.

### Changed

- Payload `/api/data` → `summary` rozszerzony o: `underperformance_pct`, `underperformance_flag`, `underperformance_last_closed_ym`, `co2_factor_kg_kwh`, `bill_comparison` (sumy + avg%).
- Każdy rekord w `records` zawiera teraz `bill_without_pv` i `bill_with_pv` (PLN) dla miesięcy z pełnymi danymi.
- Nowy klucz `rate_trend` w payloadzie (obok `cost_breakdown`).

### Entities / services touched

| Encja | Zmiana |
|---|---|
| `sensor.pv_roi_tracker_underperformance_pct` | NOWY — odchylenie produkcji ostatniego mies. od oczekiwania sezonowego (%) |
| `sensor.pv_roi_tracker_underperformance_flag` | NOWY — `ok` / `uwaga` |

## [0.22.0] — 2026-06-17

### Added

- **Nowa zakładka UI «Taryfa»** — lista datowanych wpisów taryfy ręcznej, formularz dodawania/edycji/usuwania wpisów, badge statusu (override aktywny / baseline / bez faktur), adnotacja „publikacja MQTT przy najbliższym pollu (≤30 min)".
- **Nowy moduł `tariff_config.py`** — persystencja stawek w `/data/tariff_config.json` jako posortowana lista datowanych wpisów `effective_from` (format `YYYY-MM`). Obsługuje kolejne zmiany taryfy (2027→2028→…) bez nadpisywania historii. Funkcje: `load`/`save` (atomic write), `upsert_entry` (dedup po `effective_from`), `remove_entry`, `seed_if_missing`, `current_entry`, `override_rates`.
- **Mechanizm override — wypełnienie luki ogłoszenia taryfy**: gdy nowe stawki Tauron są znane z wyprzedzeniem (np. od 1.01.2027), ale faktura potwierdzająca je nadejdzie dopiero w lutym, można z góry wpisać wpis `effective_from=2027-01` → add-on użyje go jako override. Override **wygasa automatycznie** gdy pierwsza faktura za ten miesiąc zostanie wgrana — bez żadnej ręcznej akcji.
- **Nowe endpointy REST**: `GET /api/tariff_config`, `POST /api/tariff_config` (upsert), `POST /api/tariff_config/delete`.
- **Seed przy 1. starcie**: jeśli `/data/tariff_config.json` nie istnieje, tworzony jest z jednym wpisem `2026-02` zawierającym dotychczasowe litery (1.23/0.63 + stałe fixed). Nic nie ginie, nie wymagana żadna migracja ręczna.
- **21 nowych testów jednostkowych** (`tests/test_tariff_config.py`): pokrycie `current_entry`, `override_rates`, `upsert`/`remove`, `seed`, priorytetów w `latest_invoice_rates()`.

### Changed

- **Priorytet stawek w `latest_invoice_rates()`**: baseline z `tariff_config.current_entry()` < faktura (nadpisuje pola gdzie `not None`) < override z `tariff_config.override_rates()` (aktywny tylko w oknie luki). Schemat priorytetu dotyczy wyłącznie wartości stawek — logika wyboru najnowszej faktury (`_latest_real_invoice()`) bez zmian.
- **`_build_tariff_drift()`** porównuje stawki z faktury do **baseline z `tariff_config`** (pola `peak_gross`, `offpeak_gross`, `fixed_total_net`) zamiast dotychczasowych stałych globalnych `_tariff_peak/_offpeak/_FIXED_NET_EXPECTED`.
- **`test_web_invoice_rates.py`** zaktualizowany: fixture `_reset_paths` tworzy pustą `tariff_config.json` per test (brak baseline = izolacja testu); `test_tariff_drift_unaffected_by_stub_key` używa jawnego zapisu `tariff_config` zamiast usuniętego `set_tariff_config(peak, offpeak)`.

### Removed

- **Opcje konfiguracyjne `tariff_peak_price` i `tariff_offpeak_price`** usunięte z `config.yaml` i `schema:`. Wartości żyją teraz w zakładce Taryfa / `/data/tariff_config.json` (seed tworzy plik przy 1. starcie z wartościami z epoki add-onu).
- **Globalne `_tariff_peak`, `_tariff_offpeak`, `_FIXED_NET_EXPECTED`** usunięte z `web.py`.
- **`set_tariff_config(peak, offpeak)`** usunięte z `web.py`; zastąpione przez `set_tariff_config_path(path)`.

### Entities / services touched

| Encja / endpoint | Zmiana |
|---|---|
| `GET /api/tariff_config` | NOWY — lista wpisów taryfy + status override |
| `POST /api/tariff_config` | NOWY — upsert wpisu (walidacja: klucze ⊆ `_RATE_FIELDS`, wartości ≥ 0, format `YYYY-MM`) |
| `POST /api/tariff_config/delete` | NOWY — usuń wpis po `effective_from` |

> Sensory MQTT bez zmian (te same 42+13 encje). Wartości stawek mogą się zmienić gdy override jest aktywny i różni się od poprzednich stałych.

---

## [0.21.0] — 2026-06-17

### Added

- **Obsługa faktur korekt i not obciążeniowych** — parser rozpoznaje typ dokumentu (`FAKTURA VAT KOREKTA NR …`, `NOTA OBCI…`) i nadaje im unikalne klucze (`YYYY-MM~kor~<nr>`, `YYYY-MM~nota~<nr>`). Korekty zasilają `deposit.calculate()` przez `effective_by_month()`. Noty są tylko archiwalne.
- **Zagnieżdżone pod-wiersze korekt w UI** — badge KOREKTA/NOTA, „było → jest" dla depozytu, delta PLN, powód.

### Entities / services touched

> Sensory MQTT bez zmian — korekty i noty są pomijane przy wyborze najnowszej faktury rozliczeniowej.

---

## [0.20.1] — 2026-06-16

### Changed

- **Refactor (no behavior change)** — usunięto duplikację regexów wydobywających kwoty (`_dist_peak_amount`/`_dist_offpeak_amount` były prawie identyczną kopią `_dist_peak`/`_dist_offpeak`; połączone przez parametryzowaną transformację `_amount_pattern()`, zweryfikowaną jako bajt-identyczną przed zastosowaniem). Filtrowanie stubów `unparsed-...` przeniesione do `invoice_store.filter_real()`/`load_real()` — wcześniej rozproszone po `web.py`. `api_data()` wczytuje teraz `invoices.json` raz na żądanie (wcześniej 3 niezależne odczyty); `main.py` liczy `latest_invoice_rates()` raz na cykl (wcześniej dwa razy).

### Entities / services touched

> Brak zmian — czysto wewnętrzny refaktor wydajności/duplikacji kodu z `/simplify`.

---

## [0.20.0] — 2026-06-16

### Added

- **Najnowsza faktura jako jedno źródło prawdy dla stawek** — `latest_invoice_rates()` (i wewnętrzny `_latest_real_invoice()`, używany też przez detekcję driftu) udostępnia stawki netto + opłaty stałe z chronologicznie najnowszej przetworzonej faktury (wybór po kluczu `YYYY-MM`, niezależnie od kolejności wgrywania — wgranie starszej faktury po nowszej **nigdy** nie nadpisuje aktualnie używanych stawek).
- **13 nowych sensorów MQTT** publikujących stawki z najnowszej faktury: `sensor.pv_roi_rate_energy_peak_net`, `rate_energy_offpeak_net`, `rate_dist_var_peak_net`, `rate_dist_var_offpeak_net`, `rate_jakosciowa_net`, `rate_oze_net`, `rate_kogeneracja_net`, `fixed_mocowa_net`, `fixed_abonament_net`, `fixed_stalysieciowy_net`, `fixed_total_net`, `rate_peak_gross`, `rate_offpeak_gross`. Stan `unknown` gdy żadna faktura nie jest jeszcze wgrana.
- **`energy_simulation.yaml` (pakiet HA) czyta stawki z faktury** — opłaty OZE/jakościowa/kogeneracyjna oraz suma opłat stałych (abonament+składnik stały sieciowy+mocowa) są teraz odczytywane z sensorów `sensor.pv_roi_rate_*`/`sensor.pv_roi_fixed_*`, z **fallbackiem identycznym jak dotychczasowe stałe** (np. `0.0073`, `39.47`) gdy sensor nie istnieje/jest `unknown`. Formuły bez zmian — zmieniono tylko źródło wartości.
- **Analiza taryf zsynchronizowana z fakturą** — `compute_tariff_tab()` przyjmuje opcjonalne `fixed_gross_pln`/`peak_gross`/`offpeak_gross`, źródłowane z najnowszej faktury (fallback = stałe `FIXED_GROSS_PLN`/`1.23`/`0.63` jak dotychczas). Linie referencyjne na wykresie 7-dniowym i podsumowanie zakładki odzwierciedlają realne stawki z faktury. Baner driftu konfiguracji vs faktury zmienił charakter z ostrzeżenia (akcja wymagana) na informację (system już automatycznie synchronizuje się z fakturą; `config.yaml` to tylko wartość zapasowa).

### Fixed

- **Detekcja "najnowszej" faktury ignorowała kluczowanie stub-ów** — rekordy nieudanego parsowania (`unparsed-<epoch>-<nazwa>`) sortują się leksykograficznie *za* każdym realnym kluczem `YYYY-MM`, więc `max(stored)` mógł wybrać stub (bez pól stawek) zamiast realnej najnowszej faktury, cicho gubiąc detekcję driftu. Naprawione przez `_latest_real_invoice()`, który filtruje stuby przed wyborem `max()` — używane teraz przez `_build_tariff_drift()` i `latest_invoice_rates()`.

### Entities / services touched

| Encja | Zmiana |
|---|---|
| `sensor.pv_roi_rate_energy_peak_net` / `rate_energy_offpeak_net` | NOWA — stawka netto energii (zł/kWh) z najnowszej faktury |
| `sensor.pv_roi_rate_dist_var_peak_net` / `rate_dist_var_offpeak_net` | NOWA — składnik zmienny sieciowy netto (zł/kWh) |
| `sensor.pv_roi_rate_jakosciowa_net` | NOWA — stawka jakościowa netto (zł/kWh) |
| `sensor.pv_roi_rate_oze_net` | NOWA — opłata OZE netto (zł/kWh) |
| `sensor.pv_roi_rate_kogeneracja_net` | NOWA — opłata kogeneracyjna netto (zł/kWh) |
| `sensor.pv_roi_fixed_mocowa_net` / `fixed_abonament_net` / `fixed_stalysieciowy_net` / `fixed_total_net` | NOWA — opłaty stałe netto (zł/mc) |
| `sensor.pv_roi_rate_peak_gross` / `rate_offpeak_gross` | NOWA — stawki brutto G12w (zł/kWh) z faktury |

> Pozostałe sensory bez zmian.

---

## [0.19.0] — 2026-06-16

### Added

- **Składniki kosztów faktur** (zakładka Faktury) — nowa sekcja "Składniki kosztów — na co idą pieniądze": tabela sum per składnik (energia, składnik zmienny sieciowy, jakościowa, OZE, kogeneracja, mocowa, abonament, składnik stały sieciowy, + opłata przejściowa/handlowa/akcyza gdy występują) z udziałem % i sumą, oraz wykres słupkowy skumulowany per miesiąc. Przełącznik **Netto / Brutto** (×1,23 VAT); widok netto dodaje informacyjny wiersz VAT, tak by netto+VAT odtwarzało sumę brutto.
- **Parser faktur: realne kwoty złotówkowe** — `invoice_parser.py` wyciąga teraz kolumnę "wartość netto" (nie tylko stawkę jednostkową) dla energii, składnika zmiennego, jakościowej, OZE i kogeneracji, plus opłatę przejściową/handlową i akcyzę (rzadkie, brak ostrzeżenia gdy nieobecne). Gdy faktura była przetworzona przed tą zmianą lub kolumna wartości nie została odnaleziona, rozbicie kosztów dolicza się ze stawki × kWh (banner "część wartości oszacowana…" sygnalizuje to w UI).
- **Trwałe przechowywanie oryginalnych PDF-ów faktur** — wgrane pliki są teraz zapisywane w `/data/pdfs/<YYYY-MM>.pdf` (obok dotychczasowego `/data/invoices.json`). Nowe przyciski w tabeli faktur: **PDF** (otwiera oryginał) i **↻ PDF** (przelicza fakturę ponownie z zapisanego PDF-a — przydatne po poprawce parsera, bez konieczności ponownego wgrywania pliku). Usunięcie faktury usuwa też jej zapisany PDF. `invoices.json` `schema_version` 1→2 (zgodność wsteczna zachowana — starsze wpisy bez nowych pól nadal się wczytują).

### Entities / services touched

> Brak zmian w sensorach MQTT — ta wersja dotyczy tylko UI/parsera/przechowywania w add-onie.

---

## [0.18.1] — 2026-06-12

### Fixed

- **Detekcja lagu księgowania na oknie ostatnich 6 par** — globalna średnia błędu obejmowała miesiące 2023–24 z nasyconym depozytem i zbiorczymi księgowaniami, przez co wybierała lag 3. Bieżący rytm Taurona to lag 1 (trzy ostatnie dopasowania implied↔accrued **co do grosza**). Detekcja używa teraz ostatnich `_LAG_WINDOW = 6` par (min. 4; przy mniejszej liczbie — fallback 2 mies.). Efekt na danych referencyjnych: lag 3→1, estymat salda 238 zł → 89 zł (tylko realnie niezaksięgowane miesiące).

---

## [0.18.0] — 2026-06-12

### Fixed

- **Kotwica salda depozytu** — `balance_estimate` startował od `deposit_previous` z ostatniej faktury, ignorując że ta kwota została rozliczona (`deposit_used`) na tej samej fakturze. U Taurona `previous == used` praktycznie co miesiąc (depozyt konsumowany w całości), więc sensor `PV Deposit Balance Est` zaniżał stan. Nowa kotwica: **saldo po fakturze** (`max(0, previous − used)`) + zasilenia z falownika za miesiące eksportu jeszcze niezaksięgowane przez Taurona (wykrywany lag księgowania, domyślnie 2 mies.), łącznie z bieżącym częściowym miesiącem. Konsumpcja szacunkowa nie jest już odejmowana od estymatu — następuje dopiero przy fakturze.

### Added

- **Rekonsyliacja depozytu: faktury vs falownik** (zakładka Faktury) — odpowiedź na pytanie „czy symulacja z falownika pokrywa się z fakturami?". Z łańcucha sald fakturowych rekonstruowane są zasilenia implikowane (`implied(M) = previous(M) − saldo po fakturze M−1`), automatycznie dopasowywany jest lag księgowania (1–3 mies., ≥6 próbek; fallback 2), a tabela zestawia miesiąc-po-miesiącu wartość z falownika (eksport × RCEm ×1,23) z wartością z faktur — **bez kalibracji**, z różnicą w zł i % (wiersze >10% wyróżnione). KPI: Σ model, Σ Tauron, różnica skumulowana (zł i %), wykryty lag. Nowe pola w `/api/data` → `deposit`: `posting_lag_months`, `anchor_balance`, `unposted_accrual`, `reconciliation{rows, totals}`. KPI „Stan bieżący (estymat)" pokazuje rozbicie: saldo po fakturze + niezaksięgowane.
- **Przebudowany wykres „Produkcja miesięczna — ranking"** (Wykresy) — kolor słupka = rok (legenda u góry), wartości kWh zawsze widoczne na końcach słupków, medale 🥇🥈🥉 dla top 3, przerywana linia średniej z podpisem, wysokość dopasowana do liczby miesięcy (22 px/słupek), tooltip z pozycją w rankingu („#5 z 36 • powyżej średniej").
- **RWD — pełne wsparcie ekranów mobilnych** — zakładki przewijane poziomo (bez zawijania, ukryty scrollbar); gridy 2-kolumnowe (Analiza taryf) składane do 1 kolumny <700 px; breakpoint <640 px: ciaśniejsze karty/nagłówek/wykresy; tabele z przyklejoną pierwszą kolumną przy przewijaniu poziomym; modal treningu parsera mieści się w 96vw, panele 40vh na telefonie.

### Entities / services touched

| Encja | Zmiana |
|---|---|
| `sensor.pv_roi_tracker_deposit_balance_est` | POPRAWKA wartości — kotwica = saldo po fakturze + niezaksięgowane zasilenia (skok wartości po aktualizacji jest zamierzony) |

> Pozostałe sensory bez zmian. Nazwy/unique_id bez zmian — żadnych zmian w automatyzacjach nie trzeba.

---

## [0.17.0] — 2026-06-12

### Fixed

- **Ceny ujemne RCE liczone po 0 zł (art. 4b ustawy o OZE)** — symulacja RCE godzinowej wyceniała eksport surową ceną RCE, włącznie z cenami ujemnymi, zaniżając symulowany przychód i obciążając rekomendację przeciw przejściu na RCE. Teraz `p_eff = max(p, 0)` — ustawowa reguła domyślna dla prosumentów. Nowe pola per miesiąc: `neg_kwh`, `neg_share_pct`, `neg_saved_pln` (ile chroni reguła zera) + agregaty w podsumowaniu. Cache `rce_hourly.json` dostał wersjonowanie (`v: 2`) — zamrożone miesiące przeliczają się automatycznie wg nowej reguły (surowe ceny zostają).

### Added

- **Depozyt prosumencki: przedawnienie 12 mies. + limit zwrotu** — nowy czysty moduł `deposit.py`: ledger FIFO zasileń (feed-in revenue) i konsumpcji (faktury, fallback: szacunek z falownika), ustawowe 12-miesięczne przedawnienie każdej partii oraz zwrot nadpłaty ograniczony do `deposit_refund_pct` × zasilenie miesiąca (20% RCEm / 30% RCE godzinowa, art. 4 ust. 11 ustawy o OZE). Saldo kotwiczone na ostatniej fakturze (lag dopisywania depozytu przez Taurona 1–2 mies.). Zakładka Faktury: KPI (saldo, traci ważność za 1/3 mies., prognoza zwrot/umorzenie 12 mies.) + wykres saldo model/faktury/prognoza z słupkami przedawnień.
- **Nowe sensory MQTT (6)**: `PV Self-Consumption Rate` (%), `PV Autarky` (%), `PV CO2 Avoided` (kg, wskaźnik KOBiZE konfigurowalny), `PV YoY Yield Delta` (% r/r po sparowanych miesiącach), `PV Deposit Balance Est` (PLN), `PV Deposit Expiring 30d` (PLN).
- **Heatmapa eksport × cena RCE** (zakładka RCE vs RCEm) — siatka 24h × miesiąc z cache'owanych cen godzinowych i profilu eksportu; przełącznik cena/kWh; komórki z ceną ujemną na czerwono. Nowe pole `hours_profile` w wierszach miesięcznych.
- **Wachlarz spłaty (fan chart)** w Prognozie spłaty — skumulowany zwrot: historia + ścieżka sezonowa P50 z pasmem P10–P90 (czynniki sezonowe + residual CV z `roi.py`). Prognoza w tabeli też używa teraz ścieżki sezonowej zamiast płaskiej średniej.
- **Waterfall miesięczny** (Wykresy) — dekompozycja wybranego miesiąca: autokonsumpcja → sprzedaż → arbitraż → opłaty stałe (z faktury) → netto.
- **Sankey przepływu energii** (Wykresy) — produkcja → autokonsumpcja/eksport, zakup → zużycie; selektor roku; plugin `chartjs-chart-sankey` (przy braku CDN wykres jest ukrywany).
- **Oszczędności nominalne vs realne (CPI)** (Wykresy) — skumulowane oszczędności deflowane CPI GUS (`cpi_deflator` per miesiąc w `/api/data`).
- **Trend degradacji** (Wykresy) — kroczący uzysk 12-mies. (kWh/kWp) z dopasowaniem liniowym (%/rok) i delta r/r; nowa funkcja `roi.degradation_analysis()`. Karty: CO₂ uniknięte, Autokonsumpcja, Produkcja r/r.
- **Nowe opcje konfiguracyjne**: `co2_factor_kg_kwh` (domyślnie 0.597, KOBiZE dla odbiorców końcowych) i `deposit_refund_pct` (domyślnie 0.20).

### Entities / services touched

| Encja | Zmiana |
|---|---|
| `sensor.pv_roi_tracker_self_consumption_rate` | NOWA — autokonsumpcja % (produkcja zużyta na miejscu) |
| `sensor.pv_roi_tracker_autarky` | NOWA — autarkia % (zużycie pokryte z PV) |
| `sensor.pv_roi_tracker_co2_avoided` | NOWA — kg CO₂ unikniętego, `total_increasing` |
| `sensor.pv_roi_tracker_yoy_yield_delta` | NOWA — produkcja r/r % |
| `sensor.pv_roi_tracker_deposit_balance_est` | NOWA — szacowane saldo depozytu (PLN) |
| `sensor.pv_roi_tracker_deposit_expiring_30d` | NOWA — depozyt tracący ważność w ciągu mies. (PLN) |
| `sensor.pv_roi_tracker_health` | atrybuty: nowe zadanie `deposit` |

> Uwaga: HA skleja entity_id z nazwy urządzenia i encji — rzeczywiste id sprawdź w Ustawienia → Urządzenia → PV ROI Tracker.

---

## [0.16.1] — 2026-06-11

### Changed

- **Zakładka RCE vs RCEm — poprawione ostrzeżenie prawne** (źródło: lepiej.tauron.pl, nowelizacja ustawy o OZE z 27.11.2024): przejście na RCE godzinową jest **nieodwracalne** (oświadczenie w Strefie Prosumenta, powrót do RCEm niemożliwy); przy RCE godzinowej można wypłacić do 30% depozytu w 12 mies. (RCEm: 20%); współczynnik 1,23 od 2025-02 obowiązuje wszystkich prosumentów net-billing w obu trybach, więc nie wpływa na znak różnicy RCE−RCEm.
- Zaktualizowany docstring `rce_hourly.py` o podstawę prawną współczynnika 1,23 (potwierdza `_MULTIPLIER_FROM = 2025-02`).

### Entities / services touched

Brak — zmiana tekstów w UI i dokumentacji modułu.

---

## [0.16.0] — 2026-06-11

### Added

- **Zakładka „RCE vs RCEm"** — symulacja rozliczenia sprzedaży nadwyżek po cenie godzinowej RCE zamiast miesięcznej RCEm. Nowy moduł `rce_hourly.py`: godzinowy eksport z statystyk długoterminowych HA × ceny 15-min RCE; ceny dnia bieżącego z integracji `rce_pse` (atrybut `prices`), historyczne z oficjalnego REST API PSE (`api.raporty.pse.pl/api/rce-pln`, 1 request na miesiąc, cache w `/data/rce_hourly.json`). KPI, wykres przychodów, tabela miesięczna z pokryciem danych i rekomendacją (ROZWAŻ RCE / ZOSTAŃ PRZY RCEm / NEUTRALNA). Zamknięte i rozliczone miesiące są zamrażane w cache. Mnożnik VAT ×1.23 od 2025-02 — ta sama reguła co dla RCEm.
- **Sensor zdrowia `sensor.pv_roi_tracker_health`** (`ok`/`degraded`/`error`) z atrybutami per zadanie (poll, rcem, cpi, backup, rce_hourly, tariff_comparison, month_close) + jawna flaga `solcast_available` — koniec cichej degradacji projekcji Solcast. Nowa automatyzacja alertu w pakiecie `pv_roi_rcem_alert.yaml`.
- **Miesięczne podsumowanie push** po zamknięciu miesiąca (produkcja, oszczędności, ROI %, pozostało do spłaty, przewidywana spłata) przez `notify.family`. Nowa opcja `monthly_notify` (domyślnie `true`).
- **Konfigurowalny arbitraż baterii** — nowa opcja `battery_roundtrip_efficiency` (domyślnie 0.92). Add-on liczy oszczędności sam: `kWh z sensora battery_grid_charge_off_peak_monthly × (tariff_peak_price × sprawność − tariff_offpeak_price)`, zamiast czytać sensor szablonowy z zaszytą stawką 0.50 PLN/kWh (zostaje jako fallback).
- **Wersja add-onu w nagłówku UI** oraz w payload `/api/data` (`version`).
- **Kolumny r/r w Podsumowaniu rocznym** — produkcja i oszczędności rok-do-roku, liczone na bazie tych samych miesięcy (rok częściowy porównywany z tym samym wycinkiem roku poprzedniego).

### Fixed

- **`run.sh` nie eksportował `TARIFF_PEAK_PRICE` / `TARIFF_OFFPEAK_PRICE`** — opcje `tariff_peak_price`/`tariff_offpeak_price` z konfiguracji add-onu były ignorowane (zawsze działały wartości domyślne).
- **Parser CSV: etykieta `autokonsumpcja oszczędność` nie była rozpoznawana** — `_norm()` składa teraz znaki diakrytyczne (NFD, usunięcie Mn), więc warianty ę/e w etykietach arkusza nie psują dopasowania.

### Removed (porządki w repo — bez wpływu na działanie)

- Usunięte martwe duplikaty: `config.yaml`/`Dockerfile`/`build.yaml`/`run.sh`/`requirements.txt`/`pytest.ini`/`tests/` w katalogu głównym repo oraz 19 płaskich modułów `.py` (stan ~v0.15.4) w `pv_roi_tracker/`. **Uwaga:** przez te duplikaty pytest importował martwe kopie zamiast realnego pakietu — po sprzątnięciu suita testuje wydawany kod.

### Entities / services touched

| Encja / serwis | Rola |
|---|---|
| `sensor.pv_roi_tracker_health` | **NOWY** — zdrowie add-onu (MQTT discovery, atrybuty JSON) |
| `sensor.rce_pse_price` | **NOWE źródło** — dzisiejsza krzywa RCE (atrybut `prices`) |
| `sensor.power_meter_exported_energy_monthly` | statystyki godzinowe (WS `recorder/statistics_during_period`) dla symulacji RCE |
| `sensor.battery_grid_charge_off_peak_monthly` | **NOWE źródło** arbitrażu (kWh; PLN liczone w add-onie) |
| `sensor.battery_arbitrage_savings_monthly` | zdeprecjonowany fallback (zaszyta stawka 0.50 PLN/kWh) |
| `notify.family` | miesięczne podsumowanie po zamknięciu miesiąca |

---

## [0.15.6] — 2026-06-11

### Changed (refaktoryzacja wewnętrzna — bez zmian funkcjonalnych)

- **`web.py`:** usunięto zduplikowane `_MONTHS_PL` i `_month_label()` — używane są teraz wersje z `tariff_analysis.py` (jedno źródło prawdy dla etykiet miesięcy).
- **`live_reader.py`:** nagłówki autoryzacji REST (`Authorization: Bearer …`) budowane były identycznie w 3 funkcjach — wydzielono stałą modułową `_HEADERS`. Importy `json`/`websocket` przeniesione z wnętrza `get_ha_tariff_stats()` na poziom modułu (`websocket-client` jest już w `requirements.txt`).
- **`deposit.py` (kopia dev):** formuła aktualizacji salda depozytu FIFO (`available → consumed → balance`) powtarzała się w 5 miejscach (pętla główna, miesiąc bieżący, estymata fakturowa ×2, prognoza) — wydzielono helper `_apply_month()`. Ujednolicono zaokrąglanie `consumed` przed odjęciem (różnice < 1 grosz w estymacie fakturowej).

### Entities / services touched

Brak — czysta refaktoryzacja, payloady API i UI bez zmian.

---

## [0.15.5] — 2026-06-10

### Fixed

- **Wykres „Cena 1 kWh — ostatnie 7 dni" zawsze pokazywał dane z 03→04.06:** Przyczyną był brak parametru `end_time` w zapytaniu REST `/api/history/period/<start>`. HA domyślnie zwraca tylko 24 h od `start`, więc przy `start = now − 7 dni` okno wynosiło zawsze dobę sprzed tygodnia. Dodano `end_time = now` w `get_ha_history_7d()` (`live_reader.py`), co przywraca pełne 7 dni danych do chwili bieżącej.

### Changed

- **Usunięto wykres „Różnica dzienna G12w − Dynamiczna (7 dni)"** z sekcji TERAZ w zakładce Analiza taryf — redundantny wobec wykresu ceny.
- **Wykres „Cena 1 kWh — ostatnie 7 dni"** powiększony do pełnej szerokości zakładki (height: 320 px, poprzednio 220 px w układzie dwukolumnowym).

### Entities / services touched

| Encja | Rola |
|---|---|
| `sensor.calkowity_koszt_1_kwh_dynamiczna` | Cena dynamiczna (wykres 7-dniowy) |
| `sensor.power_tauron_g12w_current_price` | Cena G12w (wykres 7-dniowy) |
| `sensor.roznica_dzienna_g12w_vs_dynamiczna` | Różnica (backend — nadal pobierana, wykres usunięty z UI) |

---

## [0.15.1] — 2026-06-04

### Fixed

- **Zakładka "Analiza taryf" — sekcja HISTORIA:** W HA 2026.x usunięto REST endpoint
  `/api/recorder/statistics_during_period`; statystyki długoterminowe są dostępne
  wyłącznie przez WebSocket. `get_ha_monthly_stats()` w `live_reader.py` przepisano
  na transport WebSocket (`websocket-client`), zachowując identyczną sygnaturę i
  kształt wyniku. Dodano `websocket-client>=1.7` do `requirements.txt`.

- **Koszty G12w w zakładce taryf:** Dotychczas `compute_tariff_tab()` pobierał koszt
  G12w z wewnętrznych rekordów add-onu (`MonthlyRecord.purchase_cost_pln`). Zmieniono
  na `sensor.koszt_zmienny_g12w_miesieczny` — ten sam utility-meter co po stronie
  dynamicznej, jednolita metodologia dla obu taryf. Statystyki obu encji pobierane
  jednym zapytaniem WebSocket.

- **Parsowanie timestampów statystyk:** HA zwraca `start` jako epoch **milliseconds**
  UTC (nie sekundy). Poprzedni kod dzielił przez 1 i interpretował jako UTC, co
  dawało błędny miesiąc dla przejść UTC→CET/CEST (np. 30.11 23:00 UTC → grudzień
  w Warszawie, nie listopad). Poprawiono: `datetime.fromtimestamp(start_ms / 1000)`
  (lokalny TZ kontenera = Europe/Warsaw).

### Entities / services touched

| Encja | Rola |
|---|---|
| `sensor.symulacja_miesieczna_dynamicznej_faktura` | Miesięczny koszt zmienny taryfy Dynamicznej (źródło: HA Statistics) |
| `sensor.koszt_zmienny_g12w_miesieczny` | Miesięczny koszt zmienny taryfy G12w (źródło: HA Statistics) |

---

## [0.2.0] — 2026-05-03

### Added

- **`live_reader.py`** — reads six live HA entities via the Supervisor REST API (`SUPERVISOR_TOKEN`) and builds a `MonthlyRecord` for the current calendar month. Derived fields (`self_consumed_kwh`, `self_consumed_savings_pln`, `purchase_cost_pln`, `feedin_revenue_pln`, `specific_yield`) calculated internally.
- **`rcem_scraper.py`** — scrapes the PSE website for last month's RCEm feed-in price (PLN/MWh ÷ 1000 → PLN/kWh). Runs on days 11–20 at 20:00 UTC until the value is found. Persists to `/data/rcem_history.json`; on success calls `historic_store.backfill_rcem()` and triggers an immediate ROI recompute. Robust row-matching handles numeric (`2026-05`) and Polish month-name formats.
- **`month_close.py`** — APScheduler job firing at 23:55 on the last day of each month (before utility meters reset). Reads live HA values and appends the closing month to `historic.json` with `rcem_status='pending'`; the scraper backfills feed-in revenue later.
- **`publisher.py`** — MQTT discovery publisher. On connect: publishes 12 discovery payloads under one `PV ROI Tracker` device. On every recompute: publishes state for all 12 sensors with `retain=True`. LWT sets `pv_roi/availability` to `offline` if the add-on dies.
- **`main.py` steady-state loop** — APScheduler with three jobs (poll, month-close, RCEm). Startup RCEm catch-up: if today ≥ 11th and last month's price is missing, attempts an immediate scrape before the scheduler starts.
- `tzlocal` added to `requirements.txt` for APScheduler local-timezone cron triggers.

### Changed

- `live_reader.py` replaced the Phase 2 stub (`return None`) with real Supervisor REST calls.
- `config.yaml` and `__init__.py` bumped to `0.2.0`.

---

## [0.1.0] — 2026-05-03

### Added

- **`parser.py`** — pivot CSV parser supporting Polish metric row labels (NFC-normalised), Polish decimal comma format (`291,80 zł`, `4 249,56 zł` with NBSP thousands separator), Polish and English month abbreviations including `Paź` (October with `ź`), and full Polish month names. Skips the `SUMA` column to avoid double-counting. Handles the two-row summary block at the top of the export.
- **`models.py`** — `MonthlyRecord` dataclass with 11 metric fields and `rcem_status` (`confirmed` / `pending` / `missing`). `to_dict()` / `from_dict()` for JSON serialisation.
- **`historic_store.py`** — atomic write (`tmp` → rename) with `.bak` fallback on corrupt JSON. `load()`, `save()`, `append_month()` (idempotent), `backfill_rcem()` (touches only `feedin_price_pln_kwh`, `feedin_revenue_pln`, `rcem_status`).
- **`roi.py`** — pure ROI calculation. Formula matches the source spreadsheet: `ROI % = (subsidy + savings) / gross_investment × 100`. Outputs `RoiResult` with total return, payback months/years/date, monthly average savings, energy totals, and specific yield.
- **`concat.py`** — merges the frozen historic list with the volatile current-month record; current month wins on key collision.
- **`importer.py`** — fetches the Google Sheets published CSV with 3× exponential backoff; strips UTF-8 BOM.
- **`live_reader.py`** — Phase 1 stub returning `None`.
- **`cli.py`** — `import-csv`, `show`, `roi` subcommands.
- **`main.py`** — Phase 1 entry point: imports CSV on first start, then exits.
- **`config.yaml`**, **`Dockerfile`**, **`run.sh`** — HA add-on packaging for `aarch64`, `amd64`, `armv7`.
- 44 pytest tests covering parser, ROI engine, historic store, and concatenator.

### ROI formula detail

The spreadsheet defines:
- `status` = `dofinansowanie` (subsidy) + `oszczędności` (savings)
- `%` = `status / inwestycja` (gross investment)

This means the subsidy itself counts as a return on the gross investment. With data through 2026-04 the result is **80.94 %**, matching the spreadsheet exactly.
