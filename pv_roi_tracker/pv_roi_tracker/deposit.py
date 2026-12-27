"""Depozyt prosumencki — czysty ledger FIFO z 12-mies. przedawnieniem i limitem zwrotu.

Bez I/O i efektów ubocznych (styl jak roi.py).

Reguły (ustawa o OZE, art. 4 ust. 11):
  • środki przypisane do depozytu w miesiącu M są rozliczane przez 12 miesięcy
    od przypisania — konsumpcja zdejmuje najstarsze partie (FIFO);
  • po upływie 12 miesięcy niewykorzystana część partii staje się nadpłatą:
    sprzedawca zwraca maks. refund_cap × wartość energii wprowadzonej w miesiącu,
    którego dotyczy zwrot (20% standardowo; 30% przy rozliczeniu godzinowym RCE
    po nowelizacji z 27.11.2024), reszta jest umarzana.

Zasilenie miesięczne = feedin_revenue_pln (eksport × RCEm, ×1,23 od 2025-02).
Konsumpcja: faktyczna z faktur (deposit_used), a dla miesięcy bez faktury —
szacunek purchased_kwh × buy_price.

Uwaga na lag Taurona: depozyt jest dopisywany 1–2 mies. po miesiącu eksportu,
więc saldo modelowe rozjeżdża się z fakturowym miesiąc-po-miesiącu. Z łańcucha
faktur rekonstruujemy zasilenia implikowane (implied(M) = previous(M) − saldo
po fakturze M−1), dopasowujemy lag księgowania L do serii zasileń modelu
i porównujemy obie serie 1:1 — bez kalibracji, różnica ma być widoczna w %.

Stan bieżący: kotwica = saldo PO ostatniej fakturze (previous − used, nie samo
previous — Tauron zwykle konsumuje cały depozyt na tej samej fakturze)
+ nieskalowane zasilenia z falownika za miesiące eksportu jeszcze
niezaksięgowane (miesiące > miesiąc_faktury − L, z bieżącym częściowym).
Strukturę wiekową partii skalujemy proporcjonalnie do tego szacunku.

Symulacja Taurona (obok ledgera, bez przedawnienia): cień księgi per faktura
(start 0, zerowany do faktury na każdej potwierdzonej), prognoza następnej
faktury, bilans sezonu od ostatniego zimowego dołka i linia dzienna.
"""
from __future__ import annotations

import calendar
import logging
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import date, timedelta
from math import log
from statistics import mean, median, median_low
from typing import Optional

from dateutil.relativedelta import relativedelta

from .invoice_store import _period_range
from .models import MonthlyRecord

logger = logging.getLogger(__name__)

REFUND_CAP_DEFAULT = 0.20   # RCEm; 0.30 przy rozliczeniu godzinowym RCE
EXPIRY_MONTHS = 12
DEFAULT_POSTING_LAG = 1     # mies. między eksportem a dopisaniem depozytu (Tauron);
                            # RCEm za miesiąc M publikowane w połowie M+1, więc
                            # zasilenie za eksport M nie może trafić na fakturę
                            # wcześniejszą niż M+1 — 1 jest fizycznym minimum.
_MIN_LAG_SAMPLES = 4        # min. par implied↔accrued do detekcji lagu
_LAG_WINDOW = 6             # detekcja na ostatnich parach — liczy się bieżący rytm
                            # księgowania, nie historia (stare miesiące z nasyconym
                            # depozytem i zbiorczymi księgowaniami zaśmiecają średnią)
_ISSUE_DELAY_DAYS = 10      # brak daty wystawienia → tyle dni po końcu okresu faktury
_ISSUE_SAMPLES = 6          # tyle ostatnich faktur wyznacza typowy dzień wystawienia
_TROUGH_MONTHS = (12, 1, 2, 3, 4)
_TROUGH_MAX_PLN = 1.0       # saldo po fakturze poniżej tego = depozyt wyzerowany
_SEASON_FALLBACK_MONTH = 3


@dataclass
class _Lot:
    """Jedna partia depozytu (zasilenie z jednego miesiąca)."""
    ym: str           # YYYY-MM przypisania
    original: float   # pełne zasilenie (baza limitu zwrotu)
    remaining: float


@dataclass
class DepositResult:
    # Saldo
    balance_model: float                       # czysty model FIFO od początku
    invoice_latest_balance: Optional[float]    # dep_previous z ostatniej faktury
    invoice_latest_month: Optional[str]
    balance_estimate: Optional[float]          # saldo po fakturze + niezaksięgowane zasilenia
    # Przedawnienie — historia
    expired_refund_total: float                # zwrócone nadpłaty (model, dotychczas)
    expired_forfeit_total: float               # umorzone (model, dotychczas)
    # Przedawnienie — prognoza (saldo przeskalowane do balance_estimate)
    expiring_1m: float                         # partia tracąca ważność w przyszłym mies.
    expiring_3m: float
    projected_refund_12m: float
    projected_forfeit_12m: float
    refund_cap_pct: float
    # Struktura wiekowa bieżących partii (do wykresu)
    lots: list = field(default_factory=list)   # [{ym, expires, remaining, original}]
    # Prognoza miesięczna (do wykresu)
    forecast: list = field(default_factory=list)  # [{ym, accrued, consumed, expired_refund, expired_forfeit, balance}]
    months: list = field(default_factory=list)    # historia [{ym, accrued, consumed, expired_refund, expired_forfeit, balance, invoice_balance}]
    # Rekonsyliacja model (falownik) vs faktury (Tauron)
    posting_lag_months: int = DEFAULT_POSTING_LAG  # wykryty lag księgowania
    anchor_balance: Optional[float] = None         # saldo PO ostatniej fakturze (previous − used)
    anchor_source: str = 'faktura'                 # 'faktura' | 'model' — skąd wzięto saldo bieżące
    unposted_accrual: float = 0.0                  # zasilenia jeszcze niezaksięgowane przez Taurona
    reconciliation: dict = field(default_factory=dict)  # {rows: [{ym, model_accrued, tauron_implied, status, diff, diff_pct}], totals: {...}}
    # Jakość salda: ile miesięcy historii ma POTWIERDZONE saldo na fakturze
    # (deposit_capped=False — depozyt w pełni wyczerpany, previous==used<cap) vs
    # ile jest tylko dolną granicą (deposit_capped=True — ograniczone kosztem
    # energii, prawdziwe saldo mogło być wyższe) albo nieznane (brak faktury/flagi).
    # Patrz docs/ROADMAP_DEPOSIT.md, Wynik Etapu 1 (28.09.2026).
    verified_months: int = 0
    total_months: int = 0
    # Symulacja Taurona (daty jako 'YYYY-MM-DD' — całość idzie przez asdict do JSON)
    shadow: list = field(default_factory=list)     # wiersz na fakturę, patrz _shadow_ledger
    next_invoice: Optional[dict] = None            # None bez żadnej faktury
    season: Optional[dict] = None
    daily: Optional[list] = None                   # [{date, tauron, earned}]; None bez daily_export


def invoice_price(inv: dict) -> Optional[float]:
    """Cena energii brutto zł/kWh z faktury, albo None."""
    sale, imported = inv.get('energy_sale_gross_pln'), inv.get('imported_kwh')
    return sale / imported if sale is not None and imported else None


def _ym_str(d: date) -> str:
    return f'{d.year}-{d.month:02d}'


def _ym_shift(ym: str, delta: int) -> str:
    return _ym_str(date(int(ym[:4]), int(ym[5:7]), 1) + relativedelta(months=delta))


def _expire(lots: list[_Lot], current_ym: str, cap: float) -> tuple[float, float]:
    """Usuwa partie starsze niż EXPIRY_MONTHS; zwraca (zwrot, umorzenie)."""
    y, m = int(current_ym[:4]), int(current_ym[5:7])
    cutoff = date(y, m, 1) - relativedelta(months=EXPIRY_MONTHS)
    cutoff_ym = _ym_str(cutoff)
    refund = forfeit = 0.0
    keep: list[_Lot] = []
    for lot in lots:
        if lot.ym <= cutoff_ym and lot.remaining > 0:
            r = min(lot.remaining, cap * lot.original)
            refund += r
            forfeit += lot.remaining - r
        elif lot.ym > cutoff_ym:
            keep.append(lot)
    lots[:] = keep
    return refund, forfeit


def _consume(lots: list[_Lot], amount: float) -> float:
    """Zdejmuje FIFO; zwraca faktycznie skonsumowaną kwotę."""
    consumed = 0.0
    for lot in lots:
        if amount <= 0:
            break
        take = min(lot.remaining, amount)
        lot.remaining -= take
        amount -= take
        consumed += take
    lots[:] = [lot for lot in lots if lot.remaining > 0.005]
    return consumed


def _seasonal_factors(values: list[tuple[int, float]]) -> dict[int, float]:
    """{miesiąc: indeks sezonowy} z par (miesiąc, wartość>0)."""
    by_month: dict[int, list[float]] = {}
    for m, v in values:
        if v > 0:
            by_month.setdefault(m, []).append(v)
    if len(by_month) < 2:
        return {m: 1.0 for m in range(1, 13)}
    means = {m: mean(vs) for m, vs in by_month.items()}
    overall = mean(means.values())
    if overall <= 0:
        return {m: 1.0 for m in range(1, 13)}
    return {m: means.get(m, overall) / overall for m in range(1, 13)}


def _r2(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(v, 2)


def _settlement_list(invoice_data: dict) -> list[tuple[str, dict]]:
    """[(miesiąc rozliczeniowy, faktura)] chronologicznie, z częściami miesiąca."""
    out: list[tuple[str, dict]] = []
    for mk in sorted(invoice_data):
        rec = invoice_data[mk]
        if not re.fullmatch(r'\d{4}-\d{2}', mk) or not isinstance(rec, dict):
            continue
        out.extend((mk, s) for s in rec.get('settlements') or [{**rec, 'key': mk}])
    return out


def _shadow_ledger(settlements: list, accrued_by_ym: dict, lag: int) -> list[dict]:
    """Cień księgi Taurona. `available` i `used_shadow` to stan cienia PRZED
    zerowaniem do faktury (prognoza, którą faktura weryfikuje); `drift` =
    available − saldo z faktury; `diff` = used_shadow − used_invoice."""
    rows: list[dict] = []
    balance = 0.0
    posted: Optional[str] = None     # ostatni zaksięgowany miesiąc eksportu
    for mk, inv in settlements:
        target = _ym_shift(mk, -lag)
        accrued = 0.0
        if posted is None:
            accrued = accrued_by_ym.get(target, 0.0)
            posted = target
        elif target > posted:
            accrued = sum(v for ym, v in accrued_by_ym.items() if posted < ym <= target)
            posted = target
        available = round(balance + accrued, 2)

        previous = inv.get('deposit_previous_pln')
        used = inv.get('deposit_used_pln')
        sale = inv.get('energy_sale_gross_pln')
        fee = inv.get('trade_fee_gross_pln')
        skipped = 'brak_pol_depozytu' if previous is None and used is None else None
        cap = used_shadow = diff = drift = None
        snapped = False
        start = available
        if skipped is None:
            if sale is not None and fee is not None:
                cap = round(max(0.0, sale - fee), 2)
                used_shadow = round(min(available, cap), 2)
                if used is not None:
                    diff = round(used_shadow - used, 2)
            if inv.get('deposit_capped') is False and previous is not None:
                drift = round(available - previous, 2)
                start = previous
                snapped = True
        balance = round(max(0.0, start - (used or 0.0)), 2)

        rows.append({
            'ym': mk,
            'key': inv.get('key'),
            'invoice_number': inv.get('invoice_number'),
            'billing_period_raw': inv.get('billing_period_raw'),
            'accrued': round(accrued, 2),
            'available': available,
            'cap': cap,
            'used_shadow': used_shadow,
            'used_invoice': used,
            'diff': diff,
            'snapped': snapped,
            'drift': drift,
            'after': balance,
            'skipped': skipped,
        })
    return rows


def _billing_issue_dates(settlements: list, issue_dates: dict) -> dict:
    """Daty wystawienia tylko faktur rozliczeniowych (po jednej na miesiąc); bez żadnego
    dopasowania numerów — wszystkie znane daty."""
    numbers = {mk: inv.get('invoice_number') for mk, inv in settlements}
    own = {n: issue_dates[n] for n in numbers.values() if n in issue_dates}
    return own or issue_dates


def _expected_issue(billing_ym: str, issue_dates: dict) -> Optional[str]:
    """Typowy dzień wystawienia (mediana dolna) w miesiącu po rozliczeniowym."""
    recent = sorted(issue_dates.values())[-_ISSUE_SAMPLES:]
    if not recent:
        return None
    ym = _ym_shift(billing_ym, 1)
    y, m = int(ym[:4]), int(ym[5:7])
    day = min(median_low(d.day for d in recent), calendar.monthrange(y, m)[1])
    return date(y, m, day).isoformat()


def _unposted(accrued_by_ym: dict, cutoff_ym: str, current_ym: str,
              curr_accrual: Optional[float]) -> float:
    """Zasilenia z miesięcy po `cutoff_ym`, z bieżącym (szacunkiem) włącznie."""
    total = sum(v for ym, v in accrued_by_ym.items() if ym > cutoff_ym)
    if current_ym > cutoff_ym:
        total += curr_accrual or 0.0
    return total


def _next_invoice(
    shadow: list, settlements: list, records: list, accrued_by_ym: dict, lag: int,
    today: date, curr_accrual: Optional[float], issue_dates: dict,
    kwh_projection: Optional[float] = None, price_override: Optional[float] = None,
) -> Optional[dict]:
    """Prognoza następnej faktury. Czego nie da się policzyć, to None.
    `kwh_projection` i `price_override` podmieniają tempo i cenę (`forecast_methods`)."""
    if not shadow:
        return None
    last, last_inv = shadow[-1], settlements[-1][1]
    current_ym = _ym_str(today)
    billing_ym = _ym_shift(last['ym'], 1)
    accrual_ym = _ym_shift(billing_ym, -lag)
    estimated = accrual_ym == current_ym
    by_ym = {_ym_str(date(r.year, r.month, 1)): r for r in records}
    if estimated:
        accrued = curr_accrual
    else:
        # rekord bez feedin_revenue_pln (RCEm jeszcze nieopublikowane) → nieznane, nie 0
        rec = by_ym.get(accrual_ym)
        accrued = rec.feedin_revenue_pln if rec and accrual_ym < current_ym else None
    # ostatnia faktura bez pól depozytu: nie wiemy, ile zdjęła, więc salda nie zgadujemy
    known = accrued is not None and not last['skipped']
    available = round(last['after'] + accrued, 2) if known else None

    # Koszt energii: zużycie × cena z ostatniej faktury. Zamknięty miesiąc z rekordem
    # bierze jego zużycie, inaczej dzienne tempo z bieżącego miesiąca.
    y, m = int(billing_ym[:4]), int(billing_ym[5:7])
    kwh = basis_ym = kwh_to_date = days = None
    days_in_month = calendar.monthrange(today.year, today.month)[1]   # miesiąca bazowego tempa
    closed = by_ym.get(billing_ym) if billing_ym < current_ym else None
    curr = by_ym.get(current_ym)
    if closed is not None and closed.purchased_kwh is not None:
        kwh, basis_ym = closed.purchased_kwh, billing_ym
        kwh_to_date = kwh
    elif curr is not None and curr.purchased_kwh is not None:
        kwh_to_date, days = curr.purchased_kwh, today.day
        kwh = kwh_to_date / days * calendar.monthrange(y, m)[1]
        if kwh_projection is not None and billing_ym == current_ym:
            kwh = kwh_projection
        basis_ym = current_ym
    sale = last_inv.get('energy_sale_gross_pln')
    imported = last_inv.get('imported_kwh')
    price = invoice_price(last_inv)
    cost = round(kwh * sale / imported, 2) if kwh is not None and price is not None else None
    if price_override is not None:
        price = price_override
        cost = None if kwh is None else round(kwh * price, 2)

    used = after = pending_after = None
    if available is not None and cost is not None:
        used = round(min(available, cost), 2)
        after = round(available - used, 2)
        pending_after = round(after + _unposted(accrued_by_ym, accrual_ym, current_ym, curr_accrual), 2)

    return {
        'billing_ym': billing_ym,
        'accrual_ym': accrual_ym,
        'accrued': _r2(accrued),
        'estimated': estimated,
        'kwh': _r2(kwh),
        'basis_ym': basis_ym,
        'kwh_to_date': _r2(kwh_to_date),
        'days': days,
        'days_in_month': days_in_month,
        'price_per_kwh': None if price is None else round(price, 4),
        'price_invoice': last.get('invoice_number'),
        'available': available,
        'energy_cost_proj': cost,
        'used': used,
        'after': after,
        'pending_after': pending_after,
        'expected_issue': _expected_issue(billing_ym, _billing_issue_dates(settlements, issue_dates)),
    }


def _season(
    shadow: list, settlements: list, accrued_by_ym: dict, lag: int,
    today: date, curr_accrual: Optional[float], missing: set = frozenset(),
) -> dict:
    """Bilans od ostatniego zimowego wyzerowania depozytu (fallback: od 1 marca)."""
    may_year = today.year if today >= date(today.year, 5, 1) else today.year - 1
    trough = None
    for i, (row, (_, inv)) in enumerate(zip(shadow, settlements)):
        if (row['ym'] < f'{may_year}-05' and int(row['ym'][5:7]) in _TROUGH_MONTHS
                and inv.get('deposit_capped') is False and row['skipped'] is None
                and row['after'] < _TROUGH_MAX_PLN):
            trough = i

    current_ym = _ym_str(today)
    if trough is not None:
        start = _ym_shift(shadow[trough]['ym'], 1 - lag)
        after_trough = shadow[trough + 1:]
    else:
        year = today.year if today.month >= _SEASON_FALLBACK_MONTH else today.year - 1
        start = f'{year}-{_SEASON_FALLBACK_MONTH:02d}'
        after_trough = [r for r in shadow if r['ym'] >= start]

    accrued = _unposted(accrued_by_ym, _ym_shift(start, -1), current_ym, curr_accrual)
    now = cutoff = None
    # ostatnia faktura bez pól depozytu: nie wiemy, ile zdjęła, więc salda nie zgadujemy
    if shadow and not shadow[-1]['skipped']:
        cutoff = _ym_shift(shadow[-1]['ym'], -lag)
        now = shadow[-1]['after'] + _unposted(accrued_by_ym, cutoff, current_ym, curr_accrual)

    return {
        'start': start,
        'start_source': 'faktura' if trough is not None else 'fallback',
        'trough_ym': shadow[trough]['ym'] if trough is not None else None,
        'trough_invoice_number': shadow[trough]['invoice_number'] if trough is not None else None,
        'accrued': round(accrued, 2),
        'consumed': round(sum(r['used_invoice'] or 0.0 for r in after_trough), 2),
        'now': _r2(now),
        'missing_months': sorted(m for m in missing if m >= start or (cutoff and m > cutoff)),
    }


def _issue_date(mk: str, inv: dict, issue_dates: dict) -> date:
    known = issue_dates.get(inv.get('invoice_number'))
    if known:
        return known
    rng = _period_range(inv.get('billing_period_raw'))
    try:
        end = date(*rng[1])
    except (TypeError, ValueError):     # brak okresu albo niemożliwa data z PDF
        end = date(int(mk[:4]), int(mk[5:7]), 1) + relativedelta(months=1, days=-1)
    return end + timedelta(days=_ISSUE_DELAY_DAYS)


def _daily(
    shadow: list, settlements: list, lag: int, today: date,
    issue_dates: dict, daily_export: dict, price_by_month: dict,
) -> list[dict]:
    """12 miesięcy dzień po dniu: saldo w Tauronie (ostatnia wystawiona faktura)
    i wypracowane (+ eksport z miesięcy jeszcze niezaksięgowanych). `earned` = None,
    gdy brakuje ceny miesiąca albo eksport nie sięga początku tego okresu."""
    issued = [_issue_date(mk, inv, issue_dates) for mk, inv in settlements]
    export = sorted(daily_export.items())
    days = [day for day, _ in export]
    out: list[dict] = []
    d = today - relativedelta(months=12) + timedelta(days=1)
    while d <= today:
        last = next((shadow[i] for i in range(len(shadow) - 1, -1, -1) if issued[i] <= d), None)
        tauron = earned = None
        if last is not None and not last['skipped']:
            tauron = earned = last['after']
            first = date(int(last['ym'][:4]), int(last['ym'][5:7]), 1) + relativedelta(months=1 - lag)
            if first <= d and first < export[0][0]:
                earned = None
            else:
                for day, kwh in export[bisect_left(days, first):bisect_right(days, d)]:
                    if not kwh:
                        continue
                    price = price_by_month.get(_ym_str(day))
                    if price is None:
                        earned = None
                        break
                    earned += kwh * price
        out.append({'date': d.isoformat(), 'tauron': tauron, 'earned': _r2(earned)})
        d += timedelta(days=1)
    return out


def calculate(
    records: list[MonthlyRecord],
    invoice_data: dict,
    today: Optional[date] = None,
    refund_cap: float = REFUND_CAP_DEFAULT,
    forecast_months: int = 12,
    current_accrual_est: Optional[float] = None,
    issue_dates: Optional[dict] = None,
    daily_export: Optional[dict] = None,
    price_by_month: Optional[dict] = None,
    kwh_projection: Optional[float] = None,
    price_override: Optional[float] = None,
) -> DepositResult:
    """Ledger FIFO z przedawnieniem + prognoza.

    Args:
        records:      MonthlyRecords (historic + bieżący)
        invoice_data: invoice_store.load() — {YYYY-MM: dict} (+ klucze unparsed-*)
        refund_cap:   limit zwrotu nadpłaty (0.20 RCEm / 0.30 RCE godzinowa)
        current_accrual_est: szacunek zasilenia za bieżący miesiąc [zł]
        issue_dates:  {numer faktury: date wystawienia}
        daily_export: {date: kWh oddane do sieci}
        price_by_month: {YYYY-MM: zł/kWh} (RCEm lub szacunek bieżącego miesiąca)
        kwh_projection: zużycie bieżącego miesiąca zamiast dziennego tempa [kWh]
        price_override: cena energii zamiast ceny z ostatniej faktury [zł/kWh brutto]
    """
    if today is None:
        today = date.today()
    today_ym = (today.year, today.month)

    complete = sorted([r for r in records if (r.year, r.month) < today_ym],
                      key=lambda r: (r.year, r.month))

    lots: list[_Lot] = []
    expired_refund_total = expired_forfeit_total = 0.0
    months_out: list[dict] = []

    for r in complete:
        mk = f'{r.year}-{r.month:02d}'
        # 1. przedawnienie na początku miesiąca
        ref, forf = _expire(lots, mk, refund_cap)
        expired_refund_total += ref
        expired_forfeit_total += forf
        # 2. zasilenie
        accrued = r.feedin_revenue_pln or 0.0
        if accrued > 0:
            lots.append(_Lot(ym=mk, original=accrued, remaining=accrued))
        # 3. konsumpcja: faktura jeśli jest, inaczej szacunek z falownika
        inv = invoice_data.get(mk) or {}
        inv_used = inv.get('deposit_used_total_pln')   # suma wszystkich faktur miesiąca
        if inv_used is None:
            inv_used = inv.get('deposit_used_pln')
        want = inv_used if inv_used is not None else round(
            (r.purchased_kwh or 0.0) * (r.buy_price_pln_kwh or 0.0), 2)
        consumed = _consume(lots, want or 0.0)
        balance = round(sum(lot.remaining for lot in lots), 2)
        months_out.append({
            'ym': mk,
            'accrued': round(accrued, 2),
            'consumed': round(consumed, 2),
            'consumed_source': 'faktura' if inv_used is not None else 'szacunek',
            'expired_refund': round(ref, 2),
            'expired_forfeit': round(forf, 2),
            'balance': balance,
            'invoice_balance': inv.get('deposit_previous_pln'),
            'verified': inv.get('deposit_capped') is False,
        })

    balance_model = round(sum(lot.remaining for lot in lots), 2)
    verified_months = sum(1 for m in months_out if m['verified'])
    total_months = len(months_out)

    # ── Rekonsyliacja: zasilenia implikowane z łańcucha faktur ────────────────
    # after(M) = max(0, previous − used) — saldo po fakturze M;
    # implied(M) = previous(M) − after(M−1) — ile Tauron dopisał między fakturami.
    #
    # Od ok. 2026-05 Tauron czasem drukuje w polu "Depozyt z okresów poprzednich"
    # samą kwotę pobraną z rachunku (zaczepioną — deposit_capped=True), nie
    # prawdziwe saldo. To psuje implied(M) na dwa sposoby: (a) previous(M) samo
    # w sobie jest zaniżone, gdy faktura M jest capped; (b) after(M−1) wychodzi
    # ≈0 zamiast prawdziwego salda, gdy faktura M−1 jest capped — po obu stronach
    # implied(M) nie da się wyliczyć, więc pomijamy wpis i zapisujemy powód.
    inv_months = sorted(mk for mk, v in invoice_data.items()
                        if isinstance(v, dict) and v.get('deposit_previous_pln') is not None)
    invoice_latest_month = inv_months[-1] if inv_months else None
    implied: dict[str, float] = {}
    implied_status: dict[str, str] = {}   # tylko dla wpisów pominiętych — powód
    for i, mk in enumerate(inv_months):
        cur_capped = bool(invoice_data[mk].get('deposit_capped'))
        prev_v = invoice_data[mk].get('deposit_previous_pln') or 0.0
        if i == 0:
            if cur_capped:
                implied_status[mk] = 'capped'
            else:
                implied[mk] = round(prev_v, 2)   # założenie: saldo 0 przed pierwszą fakturą
            continue
        p_mk = inv_months[i - 1]
        if _ym_shift(mk, -1) != p_mk:
            implied_status[mk] = 'gap'           # luka w fakturach — implied nie do wyliczenia
            continue
        p_inv = invoice_data[p_mk]
        if cur_capped or bool(p_inv.get('deposit_capped')):
            implied_status[mk] = 'capped'
            continue
        p_after = max(0.0, (p_inv.get('deposit_previous_pln') or 0.0)
                      - (p_inv.get('deposit_used_pln') or 0.0))
        implied[mk] = round(prev_v - p_after, 2)

    accrued_by_ym = {m['ym']: m['accrued'] for m in months_out}

    # Lag księgowania L: implied(M) powinno odpowiadać accrued(M−L).
    # Miara log-ratio (nie MAE) — na rosnącym szeregu (sezon wiosna→lato) błąd
    # bezwzględny systematycznie faworyzuje większy lag (porównanie z niższą,
    # starszą wartością daje mniejszy |diff|, mimo że dopasowanie jest gorsze
    # proporcjonalnie). `implied` zawiera już tylko wpisy 'ok' (bez capped/gap).
    posting_lag = DEFAULT_POSTING_LAG
    best_err: Optional[float] = None
    for lag in (1, 2, 3):
        errs = [abs(log(v / accrued_by_ym[_ym_shift(mk, -lag)]))
                for mk, v in sorted(implied.items())
                if _ym_shift(mk, -lag) in accrued_by_ym
                and v > 0 and accrued_by_ym[_ym_shift(mk, -lag)] > 0][-_LAG_WINDOW:]
        if len(errs) >= _MIN_LAG_SAMPLES:
            err = median(errs)
            if best_err is None or err < best_err:
                best_err, posting_lag = err, lag

    # Tabela: miesiąc eksportu → wartość z falownika vs z faktur (bez kalibracji)
    recon_rows: list[dict] = []
    recon_model_sum = recon_tauron_sum = 0.0
    for m in months_out:
        inv_mk = _ym_shift(m['ym'], posting_lag)
        tauron = implied.get(inv_mk)
        if tauron is not None:
            status = 'ok'
        elif inv_mk in implied_status:
            status = implied_status[inv_mk]
        elif invoice_latest_month is not None and inv_mk <= invoice_latest_month:
            status = 'gap'        # miesiąc w zasięgu fakturowania, ale brak faktury
        else:
            status = 'unposted'   # naprawdę jeszcze nie zaksięgowane
        row = {'ym': m['ym'], 'model_accrued': m['accrued'],
               'tauron_implied': tauron, 'status': status, 'diff': None, 'diff_pct': None}
        if tauron is not None:
            row['diff'] = round(m['accrued'] - tauron, 2)
            if tauron > 0:
                row['diff_pct'] = round((m['accrued'] - tauron) / tauron * 100, 1)
            recon_model_sum += m['accrued']
            recon_tauron_sum += tauron
        recon_rows.append(row)
    reconciliation = {
        'rows': recon_rows,
        'totals': {
            'model': round(recon_model_sum, 2),
            'tauron': round(recon_tauron_sum, 2),
            'diff': round(recon_model_sum - recon_tauron_sum, 2),
            'diff_pct': (round((recon_model_sum - recon_tauron_sum) / recon_tauron_sum * 100, 1)
                         if recon_tauron_sum > 0 else None),
        },
    }

    # ── Kotwica fakturowa: saldo PO ostatniej fakturze + niezaksięgowane ──────
    # Gdy najnowsza faktura jest capped, jej "previous"/"used" nie opisują
    # prawdziwego salda (patrz komentarz przy implied wyżej) — kotwica z takiej
    # faktury byłaby fałszywa (zawsze ~0), więc spadamy do czystego modelu FIFO.
    invoice_latest_balance: Optional[float] = None
    anchor_balance: Optional[float] = None
    anchor_source = 'model'
    balance_estimate: Optional[float] = None
    unposted_accrual = 0.0
    if inv_months:
        latest_inv = invoice_data[invoice_latest_month]
        invoice_latest_balance = latest_inv.get('deposit_previous_pln')
        if not bool(latest_inv.get('deposit_capped')):
            anchor_balance = round(max(0.0, (latest_inv.get('deposit_previous_pln') or 0.0)
                                       - (latest_inv.get('deposit_used_pln') or 0.0)), 2)
            anchor_source = 'faktura'
        cutoff = _ym_shift(invoice_latest_month, -posting_lag)
        unposted_accrual = sum(m['accrued'] for m in months_out if m['ym'] > cutoff)
        # bieżący (częściowy) miesiąc
        curr = next((r for r in records if (r.year, r.month) == today_ym), None)
        if curr:
            unposted_accrual += curr.feedin_revenue_pln or 0.0
        unposted_accrual = round(unposted_accrual, 2)
        if anchor_balance is not None:
            balance_estimate = round(anchor_balance + unposted_accrual, 2)

    # Skalowanie struktury wiekowej do najlepszego szacunku salda
    scale = 1.0
    if balance_estimate is not None and balance_model > 0:
        scale = balance_estimate / balance_model
    scaled_lots = [_Lot(ym=lot.ym, original=lot.original, remaining=lot.remaining * scale)
                   for lot in lots]

    lots_out = [{
        'ym': lot.ym,
        'expires': _ym_str(date(int(lot.ym[:4]), int(lot.ym[5:7]), 1)
                           + relativedelta(months=EXPIRY_MONTHS)),
        'remaining': round(lot.remaining, 2),
        'original': round(lot.original, 2),
    } for lot in scaled_lots]

    # ── Prognoza 12 mies. (sezonowe średnie zasileń i konsumpcji) ────────────
    sf_acc = _seasonal_factors([(int(m['ym'][5:7]), m['accrued']) for m in months_out])
    sf_con = _seasonal_factors([(int(m['ym'][5:7]), m['consumed']) for m in months_out])
    win = months_out[-12:]
    avg_acc = mean([m['accrued'] for m in win]) if win else 0.0
    avg_con = mean([m['consumed'] for m in win]) if win else 0.0

    fc_lots = [_Lot(ym=lot.ym, original=lot.original, remaining=lot.remaining)
               for lot in scaled_lots]
    forecast: list[dict] = []
    proj_refund_12m = proj_forfeit_12m = 0.0
    cursor = date(today.year, today.month, 1) + relativedelta(months=1)
    for _ in range(forecast_months):
        mk = _ym_str(cursor)
        ref, forf = _expire(fc_lots, mk, refund_cap)
        proj_refund_12m += ref
        proj_forfeit_12m += forf
        acc = round(avg_acc * sf_acc.get(cursor.month, 1.0), 2)
        if acc > 0:
            fc_lots.append(_Lot(ym=mk, original=acc, remaining=acc))
        con = _consume(fc_lots, round(avg_con * sf_con.get(cursor.month, 1.0), 2))
        forecast.append({
            'ym': mk,
            'accrued': acc,
            'consumed': round(con, 2),
            'expired_refund': round(ref, 2),
            'expired_forfeit': round(forf, 2),
            'balance': round(sum(lot.remaining for lot in fc_lots), 2),
        })
        cursor += relativedelta(months=1)

    expiring_1m = round(forecast[0]['expired_refund'] + forecast[0]['expired_forfeit'], 2) if forecast else 0.0
    expiring_3m = round(sum(f['expired_refund'] + f['expired_forfeit'] for f in forecast[:3]), 2)

    # ── Symulacja Taurona: cień księgi, następna faktura, sezon, linia dzienna ─
    # błąd symulacji nie może zabrać ze sobą ledgera, salda i sensorów
    shadow, next_invoice, season, daily = [], None, None, None
    try:
        issue_dates = issue_dates or {}
        settlements = _settlement_list(invoice_data)
        shadow = _shadow_ledger(settlements, accrued_by_ym, posting_lag)
        curr_accrual = current_accrual_est
        if curr_accrual is None:
            curr_accrual = next((r.feedin_revenue_pln for r in records
                                 if (r.year, r.month) == today_ym), None)
        next_invoice = _next_invoice(shadow, settlements, records, accrued_by_ym, posting_lag,
                                     today, curr_accrual, issue_dates,
                                     kwh_projection, price_override)
        missing = {_ym_str(date(r.year, r.month, 1)) for r in records
                   if r.feedin_revenue_pln is None and (r.year, r.month) < today_ym}
        if curr_accrual is None:
            missing.add(_ym_str(today))
        season = _season(shadow, settlements, accrued_by_ym, posting_lag, today, curr_accrual, missing)
        if daily_export:
            daily = _daily(shadow, settlements, posting_lag, today,
                           issue_dates, daily_export, price_by_month or {})
    except Exception:
        logger.exception('Depozyt: symulacja Taurona nie powiodła się')
        shadow, next_invoice, season, daily = [], None, None, None

    return DepositResult(
        balance_model=balance_model,
        invoice_latest_balance=invoice_latest_balance,
        invoice_latest_month=invoice_latest_month,
        balance_estimate=balance_estimate,
        expired_refund_total=round(expired_refund_total, 2),
        expired_forfeit_total=round(expired_forfeit_total, 2),
        expiring_1m=expiring_1m,
        expiring_3m=expiring_3m,
        projected_refund_12m=round(proj_refund_12m, 2),
        projected_forfeit_12m=round(proj_forfeit_12m, 2),
        refund_cap_pct=round(refund_cap * 100, 0),
        lots=lots_out,
        forecast=forecast,
        months=months_out,
        posting_lag_months=posting_lag,
        anchor_balance=anchor_balance,
        anchor_source=anchor_source,
        unposted_accrual=unposted_accrual,
        reconciliation=reconciliation,
        verified_months=verified_months,
        total_months=total_months,
        shadow=shadow,
        next_invoice=next_invoice,
        season=season,
        daily=daily,
    )
