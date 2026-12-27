# PV ROI Tracker — Home Assistant Add-on

Tracks the return-on-investment of a residential photovoltaic system (Polish net-billing market), publishes 47 sensors to Home Assistant via MQTT discovery (including the latest-invoice rate sensors consumed by `energy_simulation.yaml`) and serves a mobile-friendly ingress dashboard with ROI history, payback forecast (fan chart with P10–P90 band), Tauron invoice reconciliation, prosumer-deposit tracking with an invoices-vs-inverter reconciliation table, tariff analysis, degradation tracking with a warranty alert, an RCEm-vs-hourly-RCE settlement simulation (with a deposit-aware switch advisor) and an export×price heatmap, a battery-expansion payback simulator (is a second storage module worth buying?), and a 25-year cumulative-return forecast with a P10/P50/P90 uncertainty band.

## What it does

| Stage | What happens |
|---|---|
| **First start** | Fetches the historic Google Sheets CSV once, parses the Polish-format pivot table, and writes every month from 2023-06 into `/data/historic.json`. Never fetches the CSV again. |
| **Every 30 min** | Reads live HA sensors for the current month, runs the ROI calculation, publishes MQTT sensors, refreshes the tariff comparison and the RCE-hourly simulation, publishes the health sensor. |
| **11th–20th of each month, every 2 h 08–22 local** | Scrapes last month's RCEm feed-in price from the PSE website, back-fills `historic.json`, recomputes. |
| **1st of each month, 06:00 UTC** | RCEm correction scan (PSE may amend prices up to 12 months back). |
| **Last day of each month, 23:55 local** | Snapshots the current month into `historic.json` before utility meters reset (provisional — reads the monthly-resetting utility_meter sensors); sends a Polish summary push via `notify.family` (optional, `monthly_notify`). |
| **1st of each month, 00:05 local** (od v0.35.0) | Unconditionally overwrites the 23:55 provisional snapshot with an authoritative reread from HA long-term statistics (lifetime, never-resetting meters, matched to the Energy Dashboard's configured sources). |
| **1st of each month, 01:00 local** | Month-close verify: sweeps every month from the earliest one with data (not just the previous month, od v0.35.0) and repairs anything missing OR failing the cross-family production plausibility check. |
| **On every start** (od v0.31.0, broadened v0.35.0) | Same sweep as month-close verify runs at startup, so an outage spanning multiple months doesn't leave older gaps unnoticed. Runs before invoice reconciliation so a pending invoice for that month can still apply. |
| **16th of each month, 12:00 UTC** | Refreshes Polish CPI from GUS (inflation-adjusted ROI). |
| **Daily, 02:00 UTC** | Backs up all `/data` files to `/share/pv_roi_tracker`. |
| **Daily, 03:00 UTC** (od v0.35.0) | Refreshes the Energy Dashboard source configuration (in case you've reconfigured Settings → Energy). |

## Web UI (ingress)

Tabs: **Historia miesięczna** · **Prognoza spłaty** (wachlarz spłaty P10–P90) · **Podsumowanie roczne** (z kolumnami r/r) · **Wykresy** (m.in. waterfall miesięczny, Sankey przepływu energii, oszczędności nominalne vs realne CPI, trend degradacji kWh/kWp z alarmem gwarancyjnym, ranking produkcji miesięcznej z kolorem per rok i medalami top 3, rachunek bez PV vs z PV, skumulowane CO₂ z ekwiwalentami drzew/km) · **Faktury** (upload PDF Tauron z trwałym przechowywaniem oryginałów, trening parsera, składniki kosztów faktur, trend stawek jednostkowych + efektywna cena all-in 1 kWh, depozyt prosumencki z prognozą przedawnienia, rekonsyliacja faktury vs falownik) · **Analiza taryf** (G12w vs dynamiczna) · **RCE vs RCEm** (symulacja rozliczenia godzinowego + heatmapa eksport × cena + doradca z uwzględnieniem depozytu) · **Taryfa** (ręczne wpisy stawek z datą obowiązywania — zarządzanie luką ogłoszenia taryfy) · **Magazyn +5 kWh** (symulacja opłacalności dokupienia drugiego modułu magazynu — patrz niżej) · **Prognoza 25 lat** (skumulowany zwrot P10/P50/P90 do końca żywotności instalacji — patrz niżej). Nagłówek pokazuje wersję add-onu. The layout is responsive — tabs scroll horizontally and tables keep a sticky first column on phones.

### Prognoza następnej faktury i nowy cennik (od 1.0.0)

Karta **Następna faktura** szacuje kwotę do zapłaty: energia (cena z ostatniej faktury) + dystrybucja i opłaty stałe (cennik z prognozowanego miesiąca) − depozyt. Ta sama wartość trafia do `sensor.pv_roi_tracker_pv_next_invoice_amount`; brak danych daje brak wartości, nie 0. Gdy zaczyna obowiązywać cennik nowszy niż ostatnia faktura, encje stawek biorą cennik, aż przyjdzie faktura z nowego okresu.

### Trafność prognoz (od 1.4.0)

Każda prognoza faktury jest zapisywana w `/data/forecast_history.json`, a po przyjściu faktury oceniana (decyduje prognoza z ostatniego dnia miesiąca). Zakładka **Trafność prognoz** pokazuje błąd w zł i %, jego składniki, wnioski oraz działającą metodę liczenia zużycia (dzisiejsze tempo, kształt z zeszłego roku, ostatnie 7 dni) i ceny energii (ostatnia faktura, cennik, średnia z 3 faktur). Metoda zmienia się sama po co najmniej 6 wspólnych miesiącach, błędzie mniejszym o ≥10% i wygranej w ≥60% z nich; „Zawsze po staremu” wyłącza wybór. Endpointy: `GET /api/forecast_score`, `POST /api/forecast_method`.

### Faktury — składniki kosztów, korekty i trwałe PDF-y

Parser wyciąga z faktury Tauron nie tylko stawki jednostkowe, ale też realne kwoty złotówkowe ("wartość netto") dla energii, składnika zmiennego sieciowego, jakościowej, OZE i kogeneracji, oraz opłatę przejściową/handlową i akcyzę, jeśli występują. Zakładka Faktury pokazuje **rozbicie kosztów** — tabelę sum per składnik (z % udziału) i wykres słupkowy skumulowany per miesiąc, z przełącznikiem **Netto / Brutto**. Faktury przetworzone przed wprowadzeniem realnych kwot (lub bez odnalezionej kolumny wartości) dolicza się ze stawki × kWh — UI sygnalizuje to notatką.

Od v0.21.0 parser obsługuje trzy typy dokumentów Tauron:

| Typ | Rozpoznanie | Magazynowanie | Wpływ na ROI |
|---|---|---|---|
| **FAKTURA VAT** (rozliczeniowa) | domyślny | klucz `YYYY-MM` | pełny (jak dotychczas) |
| **FAKTURA VAT KOREKTA** | nagłówek `FAKTURA VAT KOREKTA NR` | klucz `YYYY-MM~kor~<nr>` obok oryginału | korekta depozytu (NALEŻAŁO POLICZYĆ) zasila `deposit.calculate()` przez `effective_by_month()` |
| **NOTA OBCIĄŻENIOWA** (debetowa) / **NOTA UZNANIOWA** (kredytowa, od v0.44.1) | nagłówek `NOTA OBCI…` / `NOTA UZNANIOWA` | klucz `YYYY-MM~nota~<nr>` | tylko zapis i podgląd (brak kWh/stawek) |

Korekty są wyświetlane jako **zagnieżdżone pod-wiersze** (badge KOREKTA/NOTA + „było → jest" dla depozytu + delta PLN + powód). Sensory stawek MQTT (źródło prawdy) pomijają korekty i noty — bazują wyłącznie na fakturach rozliczeniowych.

**v0.43.0 — poprawka wyciągania sekcji NALEŻAŁO POLICZYĆ.** `pypdf`'s domyślna
ekstrakcja tekstu (`extraction_mode='plain'`) dla dwukolumnowego szablonu korekty
potrafiła zwrócić tekst w kolejności innej niż wizualna — stara wartość
POLICZONO lądowała w strumieniu PO etykiecie NALEŻAŁO POLICZYĆ, przed prawdziwą
nową wartością, więc parser (mimo próby scope'owania po pozycji markera) łapał
starą. Od 0.43.0 pola depozytu/kwoty do zapłaty na korektach biorą **ostatnie**
dopasowanie w pełnym tekście zamiast pierwszego (zweryfikowane na 6 żywych
korektach: każde pole ma 2 lub 4 wystąpienia — stare/nowe, czasem powielone
przez załącznik — a ostatnie jest zawsze poprawne). Wszystkie 24 historyczne
faktury z korektą zostały re-sparsowane po wydaniu.

Oryginalne wgrane pliki PDF są **trwale przechowywane** w `/data/pdfs/`, obok `invoices.json`. Każdy wiersz faktury ma przyciski **PDF** (podgląd oryginału) i **↻ PDF** (przeliczenie faktury ponownie z zapisanego pliku — przydatne po poprawce parsera, bez ponownego wgrywania).

### Najnowsza faktura jako jedno źródło prawdy (+ zakładka Taryfa)

Stawki z **chronologicznie najnowszej** przetworzonej faktury (wybór po miesiącu rozliczeniowym, nie po kolejności wgrywania — wgranie starszej faktury po nowszej nigdy nie nadpisuje aktualnie używanych stawek) są publikowane jako 13 sensorów MQTT (`sensor.pv_roi_rate_*` / `sensor.pv_roi_fixed_*`, patrz tabela sensorów) i czytane:
- przez **pakiet `energy_simulation.yaml`** w głównej konfiguracji HA — opłaty OZE/jakościowa/kogeneracyjna, suma opłat stałych **oraz ceny brutto G12w/G12** w symulacji taryfy dynamicznej są odczytywane z tych sensorów, z fallbackiem identycznym jak poprzednie stałe wartości, gdy żadna faktura nie jest jeszcze wgrana;
- przez zakładkę **Analiza taryf** — referencyjne stawki G12w na wykresie 7-dniowym i w podsumowaniu pochodzą z faktury, nie z konfiguracji dodatku.

**Zakładka Taryfa** (od v0.22.0) uzupełnia jedno źródło prawdy o **wypełnienie luki ogłoszenia**: nowe stawki Tauron wchodzą 1 stycznia, ale faktura potwierdzająca je nadchodzi dopiero w lutym. W tym oknie add-on korzysta z ręcznego wpisu (`effective_from=2027-01`) jako override — automatycznie ustępuje, gdy pierwsza faktura za ten miesiąc zostanie wgrana. Priorytet: **ręczny baseline < faktura < override** (override aktywny tylko gdy wpisana data jest nowsza niż najnowsza faktura).

Sensory mają stan `unknown`, dopóki żadna faktura nie zostanie wgrana i brak wpisów w zakładce Taryfa — wszystkie powyższe miejsca działają wtedy identycznie jak przed tą funkcją (na stałych fallbackach w YAML).

### RCE vs RCEm

Simulates what feed-in revenue would have been under hourly RCE settlement instead of monthly RCEm: hourly export energy (HA long-term statistics) × 15-min RCE prices. Today's prices come from the `rce_pse` HA integration (`prices` attribute); historic months are fetched once from the official PSE REST API (`api.raporty.pse.pl/api/rce-pln`) and cached in `/data/rce_hourly.json`. Settled months are frozen. Gross ×1.23 VAT applies from 2025-02 (same rule as RCEm). **Negative RCE prices are replaced with 0 zł** in the simulation (art. 4b ustawy o OZE — the statutory default for prosumers); per-month columns show export volume in negative-price hours and how much the zero-floor rule protects. A 24h×month heatmap shows when you export vs when prices are high or negative. Produces a ROZWAŻ RCE / ZOSTAŃ PRZY RCEm / NEUTRALNA recommendation after ≥3 settled months.

**Doradca z uwzględnieniem depozytu** (od v0.33.0): druga karta obok powyższej rekomendacji. Przejście na RCE godzinową podnosi też limit zwrotu niewykorzystanego depozytu (30% zamiast 20%) — `rce_hourly.switch_advisor()` liczy roczny efekt tej zmiany drugim wywołaniem `deposit.calculate(refund_cap=0.30)` i dolicza go (÷12) do różnicy przychodu, stosując te same progi ±10 PLN/mies. Osobna, jawnie podpisana karta — nie podmienia rekomendacji opartej wyłącznie na różnicy przychodu.

### Magazyn +5 kWh — czy opłaca się dokupić drugi moduł? (od v0.30.0)

Symulacja **marginalna** rozbudowy magazynu (np. drugi Huawei LUNA2000-5-E0 za 7 599 zł) na godzinowych statystykach liczników (od 2023-06). Wirtualny moduł (+5 kWh / +2,5 kW, konfigurowalne w UI bez restartu) ładuje się wyłącznie energią, która **fizycznie wyszła do sieci** (istniejący magazyn był pełny albo na limicie mocy — eksport jest na to twardym dowodem) i rozładowuje przeciw **faktycznemu importowi**. Marża rozładowanego kWh = uniknięty zakup wg strefy G12w tej godziny (kalendarz dni roboczych uwzględnia polskie święta, z ruchomymi włącznie) − utracona sprzedaż RCEm − straty sprawności (√η na każdej nodze).

Trzy scenariusze: **S1** G12w + net-billing (opcjonalnie „maksymalny" arbitraż dolina→szczyt), **S2** taryfa dynamiczna z rozliczeniem godzinowym RCEh (ceny z cache `rce_hourly.json`, ujemne → 0 zł), **S3** informacyjny próg opłacalności sprzedaży z magazynu (RCEm + koszt przerobu, po sprawności). Dwie perspektywy: **retro** (skumulowane oszczędności od początku danych vs cena modułu) i **prognoza** (sezonowy payback P10/P50/P90 tym samym silnikiem co spłata PV, NPV @4% i IRR w horyzoncie 10 lat gwarancji). Panel degradacji zestawia realną marżę/kWh z **kosztem przerobu** (cena ÷ cykle życiowe × pojemność) i ostrzega przy słabym wykorzystaniu modułu (< ~0,3 cyklu/dzień).

### Prognoza 25 lat (od v0.33.0)

Skumulowany zwrot (subsydium + oszczędności) rok po roku do końca zakładanej żywotności instalacji (`asset_lifetime_years`, domyślnie 25 lat), z pasmem niepewności P10/P50/P90 — ten sam mechanizm statystyczny (`z=±1.28×cv`) co wachlarz spłaty w zakładce Prognoza spłaty. `roi.forecast_lifetime()` reużywa `_build_lifetime_cashflows()` — helper wyodrębniony z `roi.calculate()`, więc panel prognozy i sensory NPV/IRR liczą się z tej samej definicji miesięcznego przepływu i nie mogą się rozjechać. Roczna degradacja mocy paneli (`panel_degradation_pct_year`) obniża prognozowaną przyszłą produkcję; historia (lata już przeszłe) to rzeczywiste dane, nie prognoza. Skonfigurowane koszty wymiany baterii i falownika (`*_replacement_cost` / `*_replacement_year`) obniżają sumę skumulowaną od podanego roku; data spłaty ich nie zawiera.

### Alarm degradacji vs gwarancja producenta (od v0.33.0)

Wykres trendu degradacji (zakładka Wykresy) porównuje realne nachylenie krzywej krocząca-12-mies. z `panel_degradation_pct_year` — tą samą opcją co prognoza NPV/IRR i panel 25-letni (jedna wielkość fizyczna: zakładany roczny spadek mocy paneli, dwa zastosowania — założenie finansowe i punkt odniesienia gwarancji). Badge ostrzega, gdy realny spadek jest szybszy niż zakładany w gwarancji producenta.

### Depozyt prosumencki (12-month expiry)

A pure FIFO ledger (`deposit.py`) models the prosumer deposit: monthly accruals (= feed-in revenue), consumption (from invoices, or inverter estimate), the statutory **12-month expiry** of each month's accrual, and the refund cap on unused funds (`deposit_refund_pct`: 20% under RCEm, 30% under hourly RCE). The current-balance estimate anchors on the **post-invoice balance** of the latest invoice (`previous − used` — Tauron typically consumes the whole deposit on each invoice) plus inverter-computed accruals for export months the utility has not posted yet (posting lag auto-detected from the invoice chain, 1–3 months, default 1 — RCEm for export month M is published mid-M+1, so M+1 is the physical minimum).

Tauron sometimes prints, in the "deposit from previous periods" field, the same amount as the energy bill it's netted against ("capped") instead of the true carried balance — this happens once the real balance exceeds the bill (typically summer, export > import). Confirmed on 39 live invoices (2023-06…2026-08, docs/ROADMAP_DEPOSIT.md, "Wynik Etapu 1"), the actual Tauron rule is:

    deposit_used = min(available_balance, energy_sale_gross − trade_fee_gross)

where `trade_fee_gross` is a separate, fixed monthly "Opłata Handlowa" line-item (28.86 zł net / 35.50 zł gross) folded into "1. Sprzedaż energii elektrycznej" but *not* eligible for deposit coverage (Art. 4b OZE: the deposit only offsets energy cost, not commercial fees) — Tauron dropped this line from the invoice around 2025-08 (fee = 0 since). Zero rule violations across the full history. The parser now captures the fee (`trade_fee_gross_pln`, defaults to 0.0 when the line is absent) and flags `deposit_capped` against the fee-adjusted cap, not the raw energy bill (v0.42.0 — before this fix, 13 of 39 invoices, 2023-08…2025-07, were silently mis-flagged as "not capped" and polluted the reconciliation below); when the latest invoice is capped, the balance anchor falls back to the pure FIFO model (`anchor_source: 'model'`) instead of publishing a false near-zero balance. Since the fee-adjusted cap is hit in 20 of 39 months to date, only 19 give a fully verified balance reading (the rest are a lower bound); the "Stan bieżący" card shows this as **X z Y miesięcy potwierdzonych na fakturze** so the estimate isn't presented with false precision.

A **utility-side simulation** (v0.65.0) sits next to the ledger: a per-invoice shadow ledger snapped to every confirmed invoice, a next-invoice forecast, a season balance since the last winter drain and a 12-month daily balance line. It is display-only — nothing is written back to the invoice or history stores.

The Faktury tab additionally shows a **reconciliation table — invoices vs inverter**: implied utility accruals reconstructed from the invoice balance chain (`implied(M) = previous(M) − post-invoice balance(M−1)`), shifted by the detected posting lag and compared month-by-month with the model (export × RCEm ×1.23), with the difference in PLN and % — raw values, no calibration. Each row carries a `status` — `ok` (reconstructed), `capped` (invoice exists but its deposit line is capped on the energy bill — value unrecoverable, excluded from the KPI totals), `gap` (a missing invoice breaks the chain), or `unposted` (genuinely no invoice yet for that export month) — shown in the UI as three distinct labels rather than one blanket "not yet posted". KPI cards show both totals, the cumulative difference and the detected lag; two sensors expose the balance and the next-month expiry for automations.

## ROI formula

Matches the source spreadsheet exactly:

```
status = dofinansowanie + oszczędności
       = subsidy + (self_consumption_savings + feedin_revenue + battery_effect)
ROI %  = status / gross_investment × 100
```

Payback remaining:
```
remaining = max(0, gross_investment − status)
```
`months_to_payback`/`years_to_payback` (since v0.35.4) are derived from the
**same seasonal walk** that produces `payback_date_seasonal` — accumulating
month-by-month savings weighted by each calendar month's seasonal factor
(from `_seasonal_factors()`) until `remaining` is covered, then counting the
elapsed calendar months. Previously they came from a separate flat-average
division (`remaining / monthly_avg_savings`) that disagreed with
`payback_date` by up to a couple of months on real data — two sensors giving
different answers to "when do I break even?" (see `docs/AUDIT_2026_08_10.md`).

### Battery benefit (informational, since 1.2.0)

`value of discharge used at home × hour price − grid charging × hour price − (PV charging − battery export) × RCEm`.
It answers whether storing the surplus beats selling it. It is **not** part of savings or ROI and has no MQTT sensor.
Shown as a tile, a monthly table column and a chart series; months without full hourly data or RCEm show "—".

## Sensors published (MQTT discovery)

All sensors appear under one device **PV ROI Tracker** in HA Settings → Devices.

| Unique id | Friendly name | Unit | Notes |
|---|---|---|---|
| `pv_roi_tracker_roi_pct` | PV ROI | % | (subsidy + savings) / gross × 100 |
| `pv_roi_tracker_payback_years` | PV Payback Remaining | years | |
| `pv_roi_tracker_payback_date` | PV Payback Date | — | ISO date |
| `pv_roi_tracker_total_savings` | PV Total Savings | PLN | self-consumption + feed-in + battery effect |
| `pv_roi_tracker_self_consumption_savings` | PV Self-Consumption Savings | PLN | |
| `pv_roi_tracker_feedin_revenue` | PV Feed-in Revenue | PLN | |
| `pv_roi_tracker_net_investment` | PV Net Investment | PLN | gross − subsidy |
| `pv_roi_tracker_monthly_avg_savings` | PV Monthly Avg Savings | PLN | |
| `pv_roi_tracker_total_produced_kwh` | PV Total Produced | kWh | |
| `pv_roi_tracker_total_exported_kwh` | PV Total Exported | kWh | |
| `pv_roi_tracker_specific_yield` | PV Specific Yield | kWh/kWp | lifetime |
| `pv_roi_tracker_battery_arbitrage_savings` | PV Battery Arbitrage Savings | PLN | battery effect; may be negative |
| `pv_roi_tracker_net_profit` | PV Net Profit | PLN | `status − gross_investment`; negative before payback (since v0.35.4 — previously clamped to 0, indistinguishable from "no data"), `state_class: measurement` |
| `pv_roi_tracker_current_month_savings` | PV Savings This Month | PLN | |
| `pv_roi_tracker_rcem_scrape_status` | RCEm Scrape Status | — | ok / pending / retrying / error |
| `pv_roi_tracker_projected_month_kwh` | PV Projected Month kWh | kWh | Solcast-based |
| `pv_roi_tracker_projected_month_savings` | PV Projected Month Savings | PLN | Solcast × historic zł/kWh |
| `pv_roi_tracker_real_total_savings` | PV Real Total Savings | PLN | savings CPI-deflated to commissioning-month złoty |
| `pv_roi_tracker_real_roi_pct` | PV Real ROI | % | (subsidy + real savings) / gross investment, in commissioning-month złoty |
| `pv_roi_tracker_npv` | PV NPV | PLN | at `discount_rate_real`, over the rated asset lifetime (`asset_lifetime_years`, default 25 yr) with yearly panel degradation (`panel_degradation_pct_year`, default 0.5 %/yr) — **not** truncated at nominal payback (a payback-truncated horizon makes inflows equal the outflow by construction, pinning NPV/IRR near zero regardless of performance; fixed in v0.31.0). Includes the battery/inverter replacement costs when configured |
| `pv_roi_tracker_irr_pct` | PV IRR | % | same horizon and replacement costs as NPV above; `unknown` when no rate can be computed |
| `pv_roi_tracker_vs_bond_delta` | PV vs Bond Delta | PLN | savings to date − value of a `comparison_yield_rate` bond bought with the net investment (installation value not counted) |
| `pv_roi_tracker_cumulative_inflation` | PV Cumulative Inflation | % | GUS CPI |
| `pv_roi_tracker_self_consumption_rate` | PV Self-Consumption Rate | % | Σ self-consumed / Σ produced |
| `pv_roi_tracker_autarky` | PV Autarky | % | Σ self-consumed / Σ consumed |
| `pv_roi_tracker_co2_avoided` | PV CO2 Avoided | kg | Σ produced × `co2_factor_kg_kwh` (KOBiZE) |
| `pv_roi_tracker_yoy_yield_delta` | PV YoY Yield Delta | % | production year-over-year, paired months |
| `pv_roi_tracker_deposit_balance_est` | PV Deposit Balance Est | PLN | post-invoice balance + unposted inverter accruals |
| `pv_roi_tracker_deposit_expiring_30d` | PV Deposit Expiring 30d | PLN | deposit value hitting 12-month expiry next month |
| `pv_roi_tracker_deposit_next_invoice_use` | PV Deposit Next Invoice Use | PLN | forecast of the deposit the next invoice will use |
| `pv_roi_tracker_deposit_after_next_invoice` | PV Deposit After Next Invoice | PLN | forecast balance left after that invoice |
| `pv_roi_tracker_pv_next_invoice_amount` | PV Next Invoice Amount | PLN | estimated gross amount due on the next invoice |
| `pv_roi_tracker_deposit_month_accrual_est` | PV Deposit Month Accrual Est | PLN | estimated accrual of the current month |
| `pv_roi_tracker_battery_expansion_savings` | PV Battery Expansion Avg Savings | PLN | simulated avg monthly savings of a second storage module (12-mo window) |
| `pv_roi_tracker_battery_expansion_payback` | PV Battery Expansion Payback | years | simple payback of the second module at configured price |
| `pv_roi_tracker_underperformance_pct` | PV Underperformance | % | deviation of last closed month production vs seasonal expectation; `unknown` until ≥ 1 prior year of same calendar month |
| `pv_roi_tracker_underperformance_flag` | PV Underperformance Flag | — | `ok` / `uwaga`; `uwaga` when deviation ≤ −10% |
| `pv_roi_tracker_health` | PV ROI Tracker Health | — | `ok`/`degraded`/`error`; JSON attributes per job + `solcast_available`. Since v0.35.3 the `energy_balance` job skips invoice-reconciled months (see below) and requires >100 kWh absolute drift, not just >10% relative |
| `pv_roi_tracker_rate_energy_peak_net` / `rate_energy_offpeak_net` | PV Rate Energy Peak/Offpeak | PLN/kWh | net energy rate from the **latest parsed invoice** — `unknown` until one is uploaded |
| `pv_roi_tracker_rate_dist_var_peak_net` / `rate_dist_var_offpeak_net` | PV Rate Dist Var Peak/Offpeak | PLN/kWh | variable distribution component, latest invoice |
| `pv_roi_tracker_rate_jakosciowa_net` / `rate_oze_net` / `rate_kogeneracja_net` | PV Rate Jakościowa/OZE/Kogeneracja | PLN/kWh | latest invoice |
| `pv_roi_tracker_fixed_mocowa_net` / `fixed_abonament_net` / `fixed_stalysieciowy_net` / `fixed_total_net` | PV Fixed Mocowa/Abonament/Stały Sieciowy/Total Net | PLN | fixed monthly charges, latest invoice |
| `pv_roi_tracker_rate_peak_gross` / `rate_offpeak_gross` | PV Rate Peak/Offpeak Gross | PLN/kWh | computed gross marginal G12w rate, latest invoice |

## Live HA sensor mapping (current month)

Since v0.35.0, `produced_kwh`/`exported_kwh`/`purchased_kwh` and battery
throughput are **not** hardcoded by entity name — they're resolved at
runtime from whatever HA's own **Energy Dashboard** (Settings → Energy) is
configured to use (`energy/get_prefs`), so the add-on always tracks the same
production/import/export figures the Energy Dashboard shows, including if
you reconfigure it later. Falls back to the entities below if no Energy
Dashboard is set up, refreshed once at startup and daily at 03:00.

| Field | Source |
|---|---|
| `produced_kwh` | Energy Dashboard's configured **solar** source (fallback: `sensor.inverter_total_yield`) |
| `exported_kwh` | Energy Dashboard's configured **grid export** source(s), summed (fallback: `sensor.power_meter_exported`; also used for hourly statistics in the RCE simulation) |
| `purchased_kwh` | Energy Dashboard's configured **grid import** source(s), summed (fallback: `sensor.power_meter_consumption`) |
| `purchased_kwh_peak` / `purchased_kwh_offpeak` | `sensor.daily_energy_peak` / `sensor.daily_energy_offpeak` — ratio-split of the authoritative `purchased_kwh` total (not an Energy Dashboard concept; a tariff-billing split layered on top) |
| battery charge/discharge | Energy Dashboard's configured **battery** source(s) (fallback: `sensor.battery_total_charge` / `sensor.battery_total_discharge`) |
| `consumed_kwh` | **Derived**: `self_consumed_kwh + purchased_kwh` — this installation has no independent whole-house meter (see `balance.py`) |
| `self_consumed_kwh` | **Derived**: `max(0, produced_kwh − exported_kwh)` |
| `buy_price_pln_kwh` | blended peak/offpeak from `tariff_config.json` (od v0.31.0 — previously a hardcoded 1.23/0.63 fallback that never saw a tariff change until the invoice arrived); fallback `sensor.srednia_cena_energii_w_miesiacu` |
| `feedin_price_pln_kwh` | scraped from PSE (RCEm) |
| battery effect (`battery_arbitrage_savings_pln`, `battery_pricing`) | `hourly`: Σ (produced − exported + discharged − charged) × hour price − Σ max(0, produced − exported) × hour price, i.e. actual saving (house − import) minus PV self-consumption; includes losses, may be negative. Fallback `monthly_rate` when hourly data or a price is missing: `sensor.battery_grid_charge_off_peak_monthly` (kWh) × (peak × efficiency − offpeak), else `sensor.battery_arbitrage_savings_monthly`. History is repriced from Settings → „Przeliczenie historii” |
| Solcast projection | `sensor.solcast_pv_forecast_*` (7 days) |
| RCE today | `sensor.rce_pse_price` (attribute `prices`, integracja `rce_pse`) |

Since closed months are always rebuilt from HA long-term statistics (never-
resetting meters), a second, independently-sourced production figure
(`sensor.inverter_total_yield`'s own reading) is also fetched purely as a
plausibility cross-check — see `balance.py` and the `energy_balance` entry
in the health sensor's attributes. The two families genuinely diverge by a
few percent most months: `produced_kwh`'s Energy Dashboard source
integrates a template that discounts the inverter's raw DC power by
0.90/0.95/0.98 depending on power band, so it structurally under-reads
versus the inverter's own register, worst at low irradiance. Since v0.35.3
a breach requires **both** >10% relative drift *and* >100 kWh absolute
drift (`ALERT_MIN_ABS_KWH`) — a purely relative threshold false-positived
on low-production winter months — and invoice-reconciled months are
excluded from the health check entirely (the invoice is final; nothing
will ever rebuild them, so flagging them kept the sensor permanently
`degraded`). The per-month comparison is still shown, purely
informationally, in a collapsible section of the Historia tab.

## Installation

### Option A — local add-on (recommended)

1. In HA go to **Settings → Add-ons → Add-on store** → ⋮ → **Add local add-on repository**.
2. Enter the path to the `addons/` directory that contains this folder (e.g. `/config/addons`).
3. Find **PV ROI Tracker** in the store and click **Install**.
4. Configure options (see below), then click **Start**.

### Option B — from this GitHub repo

Add `https://github.com/miczu71/pv_roi_tracker` in **Settings → Add-ons → Add-on store → ⋮ → Repositories**.

## Configuration options

| Option | Default | Description |
|---|---|---|
| `gross_investment` | `51900.0` | Total project cost before subsidy (zł) |
| `subsidy` | `28714.0` | One-time government grant received (zł) |
| `system_kwp` | `6.72` | Installed peak power for specific-yield calculation |
| `poll_interval_minutes` | `30` | How often to recompute and publish |
| `mqtt_host` | `core-mosquitto` | MQTT broker hostname |
| `mqtt_port` | `1883` | MQTT broker port |
| `mqtt_user` / `mqtt_password` | `` | MQTT credentials (blank = no auth) |
| `log_level` | `info` | `debug` / `info` / `warning` / `error` |
| `backup_share` | `/share/pv_roi_tracker` | Daily backup target |
| `discount_rate_real` | `0.04` | Real discount rate for NPV |
| `battery_replacement_cost` | `0.0` | Battery replacement cost, gross, in today's złoty; `0` = none. Lowers NPV, IRR and the 25-year forecast, not payback or ROI |
| `battery_replacement_year` | `0` | Calendar year of the battery replacement (charged in January); `0` = none. Cost and year must both be set |
| `inverter_replacement_cost` | `0.0` | Inverter replacement cost, same rules as the battery |
| `inverter_replacement_year` | `0` | Calendar year of the inverter replacement; `0` = none |
| `inflation_rate_assumption` | `0.05` | Fallback inflation when GUS CPI unavailable |
| `comparison_yield_rate` | `0.055` | Alternative-investment yield (bond comparison) |
| `asset_lifetime_years` | `25.0` | Horizon for the NPV/IRR cashflow projection (od v0.31.0) |
| `panel_degradation_pct_year` | `0.5` | Assumed yearly panel output decay applied to projected NPV/IRR cashflows (od v0.31.0) |
| `battery_roundtrip_efficiency` | `0.92` | Battery round-trip efficiency for the `monthly_rate` fallback of the battery effect |
| `monthly_notify` | `true` | Push a Polish month-close summary via `notify.family` |
| `payment_reminders` | `true` | Push a Polish payment-due reminder for unpaid eBOK invoices (day before and on the due date); the status bar is unaffected |
| `co2_factor_kg_kwh` | `0.597` | Grid CO₂ emission factor for the avoided-emissions sensor (KOBiZE, end-user electricity) |
| `deposit_refund_pct` | `0.20` | Refund cap on expired deposit: `0.20` under RCEm, `0.30` under hourly RCE |
| `timezone` | `Europe/Warsaw` | Container timezone. Must match the HA host TZ so month-close fires **before** utility meters reset at midnight. |
| `heatpump_energy_entity` | `sensor.energia_pompa_ciepla_energy` | Heat pump lifetime energy meter (`total_increasing`); **empty disables the "Pompa ciepła" cost calculation entirely** (od v0.39.0) |
| `heatpump_heating_hours_entity` | `sensor.pompa_heating` | Daily-resetting `history_stats` counter for the heating mode (splits kWh into heating/DHW) |
| `heatpump_dhw_hours_entity` | `sensor.pompa_hot_water` | Same, for domestic hot water mode |
| `heatpump_outdoor_temp_entity` | `sensor.termometr_dwor_temperature` | Outdoor temperature source for degree-day (HDD) season comparison |
| `heatpump_hdd_base_temp` | `15.0` | HDD base temperature (°C) |
| `ebok_username` / `ebok_password` | `` | Login do `ebok.tauron.pl` (to samo konto co `tauron_amiplus`); **puste = auto-import wyłączony**, ręczny upload PDF działa jak dotychczas (od v0.44.0) |
| `ebok_payer_id` | `` | Numer płatnika (np. `60567872`) — tylko gdy konto ma więcej niż jeden punkt poboru na `/wyborKlienta`; puste = pierwszy/jedyny |

## Data files

| File | Description |
|---|---|
| `/data/historic.json` (+ `.bak`) | Frozen monthly records. A row existing for a month does not by itself mean it has data — see `historic_store.has_energy_data()` (v0.34.0) |
| `/data/rcem_history.json` | RCEm prices keyed `YYYY-MM` (PLN/kWh gross), last 60 months |
| `/data/rcem_corrections.json` | History of PSE price corrections |
| `/data/rce_hourly.json` | Hourly RCE price cache + frozen monthly RCE-vs-RCEm results |
| `/data/invoices.json` | Parsed Tauron invoices |
| `/data/forecast_history.json` | Zapisane prognozy faktury, tryb wyboru metody, wysłane powiadomienia o ocenie |
| `/data/tariff_config.json` | Ręczne wpisy stawek taryfy (lista datowanych wpisów; seed tworzony przy 1. starcie) |
| `/data/invoice_layouts.json` | Learned invoice parser patterns |
| `/data/cpi_history.json` | GUS CPI chain index |
| `/data/battery_config.json` | Parametry wirtualnego drugiego modułu magazynu (edycja w zakładce Magazyn) |
| `/data/battery_sim.json` | Cache godzinowego eksportu/importu z LTS dla symulacji magazynu |
| `/data/ebok_state.json` | Ostatnia synchronizacja eBOK + ewentualna blokada logowań (24h) — patrz niżej |
| `/data/ebok_payment_state.json` | Per-fakturze: termin płatności, status zapłacona, kwota, flagi wysłanych przypomnień — patrz niżej |

All files are backed up daily to `/share/pv_roi_tracker`.

## Rok do roku (YoY) — od v0.37.0

`/api/data`'s `yoy` key: porównanie MTD (te same elapsed dni bieżącego miesiąca
vs rok temu) i YTD (od 1.01 do dziś vs tę samą liczbę dni rok temu), z
addytywnym rozbiciem Δ oszczędności na 5 przyczyn (produkcja/pogoda,
autokonsumpcja, cena zakupu, cena RCEm, efekt baterii — suma == Δ
dokładnie), projekcją tempa roku i seriami do wykresu narastająco. Cena
eksportu bieżącego (niezamkniętego) miesiąca liczona dwiema metodami
(`yoy.METHODS`, wybór w `method_default`):
- `estimate` (domyślna) — cena RCE ważona profilem naszego eksportu
  (`rce_hourly.estimate_current_month_feedin_price()`), skorygowana medianą
  z ostatnich 6 zamkniętych miesięcy. Śr. błąd bezwzględny w backteście:
  ~15%, rosnący do 20–35% w miesiącach z gwałtowną zmianą cen.
- `prior_year` — realna RCEm z tego samego miesiąca kalendarzowego rok
  wcześniej. Empirycznie GORSZA (śr. błąd 22%, pojedyncze pudła do −50% przy
  skoku cen r/r) — zostawiona jako opcja wyboru w UI, nie jako domyślna.

`yoy` jest `null` 1. dnia miesiąca (okno MTD puste). Pełny kontekst, wzory i
backtest obu metod: [`pv_roi_tracker/docs/ROADMAP_YOY.md`](pv_roi_tracker/docs/ROADMAP_YOY.md).

Od v0.38.0: kafel "Rok do roku" na stronie głównej (zastępuje wykres „Wachlarz
spłaty" w tym miejscu — wachlarz przeniesiony do zakładki **Wykresy**), z
przełącznikiem metody wyceny eksportu i wykresem wyścigu narastająco.

## Pompa ciepła × PV — prawdziwy koszt grzania (od v0.39.0; UI od v0.40.0)

`/api/data`'s `heatpump` key (`null` dopóki `heatpump_energy_entity` puste lub
jeszcze nic nie pobrano): godzinowa atrybucja zużycia pompy do PV / baterii /
sieci — pompa dostaje taki sam miks źródeł co cały dom w danej godzinie,
proporcjonalnie do jej zużycia; bateria ma własny koszt jednostkowy śledzony
metodą średniej ważonej ładowań. Koszt w dwóch wersjach obok siebie:
**gotówkowej** (PV = 0 zł) i **ekonomicznej** (PV/bateria wyceniane po RCEm
miesiąca — utracona sprzedaż). Podział kWh na grzanie/CWU/inne, agregaty
miesięczne i sezonowe (sezon grzewczy IX–VIII) ze stopniodniami (HDD) do
uczciwego porównania mroźnych i ciepłych zim. Bez licznika ciepła — celowo
brak COP i zł/kWh ciepła. Pełny opis i uzasadnienie decyzji projektowych:
[`pv_roi_tracker/docs/ROADMAP_HEATPUMP.md`](pv_roi_tracker/docs/ROADMAP_HEATPUMP.md).

## Auto-import faktur z eBOK TAURON (od v0.44.0)

Zamiast ręcznie wgrywać PDF co miesiąc, add-on może samodzielnie logować się
do `ebok.tauron.pl` (Keycloak SSO, to samo konto co `tauron_amiplus`) i pobierać
faktury, korekty i noty — przez ten sam parser i tę samą ścieżkę rekonsyliacji
co ręczny upload. Wyłączony domyślnie (`ebok_username`/`ebok_password` puste).

Jak to działa:
1. **Lista dokumentów** — eksport CSV eBOK (`/content/platnosci/csv/...`)
   zwraca całą historię płatnika w jednym żądaniu; add-on porównuje numery
   dokumentów (`SYGNATURA`) z tym, co już ma w `invoices.json`, i pobiera
   **tylko brakujące** (dedup po numerze faktury, nie po dacie/kolejności).
2. **PDF** brakujących dokumentów pobierany przez `/podgladFaktury/id/<id>`
   (numeryczne id odczytywane ze stron archiwum HTML, max 50/stronę).
3. Harmonogram: codziennie 07:30 w dniach 1–15 (kiedy zwykle pojawia się nowa
   faktura rozliczeniowa) + raz w tygodniu (poniedziałek 07:45) poza tym oknem
   — żeby złapać korekty/noty wystawiane poza cyklem (jak masowy batch korekt
   Taurona z 01.01.2026, patrz `docs/ROADMAP_DEPOSIT_FEEDIN.md`). Przycisk
   **„Pobierz brakujące z eBOK"** w zakładce Faktury odpala synchronizację ręcznie.
4. **Push tylko przy problemie** (`notify.kacper`) — błąd logowania, blokada
   logowań (Tauron limituje próby; add-on wtedy wstrzymuje kolejne na 24h,
   stan w `/data/ebok_state.json`), dokument wymagający treningu parsera, lub
   nieznaleziony w archiwum. Czysty sukces jest cichy.

Szczegóły spike'a (potwierdzony flow logowania, format CSV/HTML, brak
captchy/OTP) i plan etapów: [`pv_roi_tracker/docs/ROADMAP_EBOK_IMPORT.md`](pv_roi_tracker/docs/ROADMAP_EBOK_IMPORT.md).

### Termin płatności i status „zapłacona" (od v0.45.0)

Ten sam CSV eBOK zwraca też `TERMIN PŁATNOŚCI` i `ZAPŁACONA` dla każdego dokumentu —
add-on to wykorzystuje do przypomnień, niezależnie od importu faktur:

- **Codzienny job** (07:00, samo CSV — bez pobierania PDF-ów, więc tani) sprawdza
  wszystkie niezapłacone dokumenty z terminem i wysyła `notify.kacper`:
  **dzień przed terminem**, i ponownie **w dniu terminu**, jeśli nadal niezapłacona.
  Każde przypomnienie wysyłane raz (stan w `/data/ebok_payment_state.json`), więc
  restart lub powtórne uruchomienie joba tego samego dnia nie duplikuje pushy.
- **Pasek statusu** na górze strony głównej (pod nagłówkiem) pokazuje najbliższą
  niezapłaconą fakturę z terminem — ukryty, gdy nic nie wymaga uwagi. Kolor rośnie
  z pilnością: neutralny (>1 dzień), żółty (jutro), czerwony (dziś lub po terminie).
  Dane pochodzą z cache'u ostatniego joba (`GET /api/ebok/payment-status`) — strona
  nigdy sama nie loguje się do eBOK.

Plan etapów: [`pv_roi_tracker/docs/ROADMAP_EBOK_PAYMENT_STATUS.md`](pv_roi_tracker/docs/ROADMAP_EBOK_PAYMENT_STATUS.md).

## Architecture

```
First start
  CSV (Google Sheets) → parser → historic.json
  (pivot export seeds one row per calendar month, including future ones —
   append_month() must overwrite these placeholders once real data arrives,
   not skip them; see the v0.34.0 incident note below)

Every 30 min
  Energy Dashboard prefs (cached) ┐
  historic.json                  ┤
  live HA reader                 ├→ concat → ROI engine → MQTT publisher → HA sensors
  rcem_history                   ┘            ├→ balance.py (cross-family plausibility check)
                                              ├→ tariff_analysis (HA statistics)
                                              ├→ rce_hourly (PSE API + rce_pse + HA statistics)
                                              └→ yoy (MTD/YTD rok do roku — patrz niżej)

23:55 last day of month
  live HA reader → historic.json (month-close, provisional) → notify.family summary

00:05, 1st of month (od v0.35.0)
  unconditional reread from HA long-term statistics → overwrite provisional snapshot

01:00, 1st of month
  month-close verify: sweep every month since the first with data →
  backfill/repair anything missing or failing the balance check

Days 11–20 / 1st of month
  PSE website → rcem_history.json → backfill historic.json → recompute

Daily 03:00 (od v0.35.0)
  refresh Energy Dashboard prefs cache (energy/get_prefs)

On startup
  prune_future_months() → drop data-less rows for months that haven't happened yet
  same sweep as month-close verify, across every month since the first with data
```

Dry-run rebase (od v0.35.0, freeze semantics od v0.35.1): `POST
/api/historic/simulate-rebase` re-fetches every historic month from the
Energy-Dashboard-matched lifetime meters and diffs every field against
what's stored, without writing anything; `POST /api/historic/apply-rebase`
snapshots `historic.json` and writes the rebased records. Invoice-reconciled
months are **frozen wholesale**, not just on the billed fields — an invoice
is always final, even where it slightly disagrees with a fresh inverter
reading (e.g. `produced_kwh`). The only thing still refreshed for a
reconciled month is the read-only `cross_family_produced_kwh` diagnostic
(single cheap LTS query), never a billed or stored-as-final figure.

**2026-08-01 incident:** a data-less placeholder row for July 2026 (seeded by
the initial CSV import back in May) silently absorbed month-close's real
snapshot, because the old `append_month()` only checked whether the
`(year, month)` key existed — not whether the row actually carried a
production reading. See [CHANGELOG.md](CHANGELOG.md#0340--2026-08-01) for the
full root-cause writeup and the four layers of fix (overwrite-empty,
data-aware catch-up, a monthly verify job, and startup pruning).

## Requirements

- Home Assistant with the **Mosquitto broker** add-on (or any MQTT broker) and the MQTT integration
- The live sensor entities listed above; `rce_pse` integration for the RCE-hourly tab
- Architecture: `aarch64`, `amd64`, or `armv7`

## Development

```bash
cd pv_roi_tracker          # the add-on directory inside this repo
pip install -r requirements.txt pytest
python -m pytest -q
```

421 tests covering the CSV parser, ROI engine (incl. the v0.31.0 NPV/IRR-horizon regression and the v0.33.0 warranty-degradation / lifetime-forecast logic), historic store (incl. crash-window safe-write regression and the v0.34.0 empty-placeholder-overwrite regression), concatenator, invoice parser/layouts/store, RCE-hourly comparison (incl. v0.33.0's deposit-aware switch advisor), timezone-fix regression, main.py's missed-month-close catch-up logic (incl. v0.34.0's data-aware `month_has_data` check), and (v0.32.0) the static-asset routes/cache headers.

### CLI tools

```bash
# Show all frozen monthly records
python -m pv_roi_tracker.cli show

# Backfill a month from HA long-term statistics (repair a zeroed record)
# Useful when month_close fired after utility_meter reset (timezone issue)
RCEM_HISTORY_PATH=/data/rcem_history.json \
HISTORIC_PATH=/data/historic.json \
python -m pv_roi_tracker.cli reread-month 2026-06
```
