"""Tests for deposit.py — FIFO ledger, 12-month expiry, refund cap."""
import calendar
import json
import logging
from dataclasses import asdict, fields
from datetime import date

import pytest

from pv_roi_tracker import invoice_store
from pv_roi_tracker.invoice_parser import InvoiceData
from pv_roi_tracker.deposit import calculate, REFUND_CAP_DEFAULT
from pv_roi_tracker.models import MonthlyRecord


def _rec(y, m, feedin=0.0, purchased=0.0, buy_price=0.0):
    return MonthlyRecord(year=y, month=m, feedin_revenue_pln=feedin,
                         purchased_kwh=purchased, buy_price_pln_kwh=buy_price)


def test_fifo_consumption_drains_oldest_first():
    records = [
        _rec(2025, 1, feedin=100.0),
        _rec(2025, 2, feedin=100.0),
        _rec(2025, 3, purchased=100.0, buy_price=1.5),  # konsumpcja 150
    ]
    out = calculate(records, {}, today=date(2025, 4, 1))
    assert out.balance_model == pytest.approx(50.0)
    # partia ze stycznia w całości zjedzona, z lutego zostaje 50
    assert len(out.lots) == 1
    assert out.lots[0]['ym'] == '2025-02'
    assert out.lots[0]['remaining'] == pytest.approx(50.0)


def test_expiry_after_12_months_with_refund_cap():
    # zasilenie 100 w 2025-01, zero konsumpcji → przedawnia się na początku 2026-01
    records = [_rec(2025, 1, feedin=100.0)] + [
        _rec(2025 + (m - 1) // 12, (m - 1) % 12 + 1) for m in range(2, 14)
    ]
    out = calculate(records, {}, today=date(2026, 2, 1))
    # zwrot = 20% × 100, umorzenie = 80
    assert out.expired_refund_total == pytest.approx(20.0)
    assert out.expired_forfeit_total == pytest.approx(80.0)
    assert out.balance_model == 0.0


def test_refund_cap_30pct_for_hourly_rce():
    records = [_rec(2025, 1, feedin=100.0)] + [
        _rec(2025 + (m - 1) // 12, (m - 1) % 12 + 1) for m in range(2, 14)
    ]
    out = calculate(records, {}, today=date(2026, 2, 1), refund_cap=0.30)
    assert out.expired_refund_total == pytest.approx(30.0)
    assert out.expired_forfeit_total == pytest.approx(70.0)
    assert out.refund_cap_pct == 30


def test_partial_consumption_limits_refund_base_to_original():
    # 100 zasilenia, 85 skonsumowane → zostaje 15; cap 20% × 100 = 20 > 15 → cały zwrot, zero umorzenia
    records = [_rec(2025, 1, feedin=100.0),
               _rec(2025, 2, purchased=85.0, buy_price=1.0)] + [
        _rec(2025 + (m - 1) // 12, (m - 1) % 12 + 1) for m in range(3, 14)
    ]
    out = calculate(records, {}, today=date(2026, 2, 1))
    assert out.expired_refund_total == pytest.approx(15.0)
    assert out.expired_forfeit_total == pytest.approx(0.0)


def test_invoice_consumption_overrides_inverter_estimate():
    records = [_rec(2025, 1, feedin=100.0),
               _rec(2025, 2, purchased=100.0, buy_price=1.0)]  # szacunek: 100
    invoices = {'2025-02': {'deposit_used_pln': 40.0, 'deposit_previous_pln': 60.0}}
    out = calculate(records, invoices, today=date(2025, 3, 1))
    assert out.balance_model == pytest.approx(60.0)
    assert out.months[-1]['consumed'] == pytest.approx(40.0)
    assert out.months[-1]['consumed_source'] == 'faktura'
    assert out.invoice_latest_balance == pytest.approx(60.0)
    assert out.invoice_latest_month == '2025-02'


def test_quality_counts_only_capped_false_as_verified():
    """verified_months counts only months where deposit_capped is explicitly
    False (balance fully drained below the energy-cost cap — a reliable
    balance reading). Months with no invoice, or deposit_capped True/None,
    don't count. See docs/ROADMAP_DEPOSIT.md, Wynik Etapu 1."""
    records = [_rec(2025, 1, feedin=100.0),
               _rec(2025, 2, feedin=50.0),
               _rec(2025, 3, feedin=50.0)]
    invoices = {
        '2025-01': {'deposit_used_pln': 30.0, 'deposit_capped': False},   # verified
        '2025-02': {'deposit_used_pln': 20.0, 'deposit_capped': True},    # cap-bound
        # 2025-03: no invoice at all → deposit_capped unknown
    }
    out = calculate(records, invoices, today=date(2025, 4, 1))
    assert out.total_months == 3
    assert out.verified_months == 1


def test_balance_estimate_anchored_to_latest_invoice():
    records = [
        _rec(2025, 1, feedin=100.0),
        _rec(2025, 2, feedin=50.0),
        _rec(2025, 3, purchased=10.0, buy_price=1.0),
    ]
    invoices = {'2025-01': {'deposit_used_pln': 0.0, 'deposit_previous_pln': 200.0}}
    out = calculate(records, invoices, today=date(2025, 4, 1))
    # kotwica = previous − used = 200; tylko jedna faktura → fallback lag=1 →
    # niezaksięgowane od 2024-12, czyli wszystkie zasilenia modelu (100+50+0)=150
    # (cutoff w obu wypadkach — lag 1 lub 2 — wypada przed 2025-01, więc wynik
    # nie zależy tu od dokładnej wartości lagu)
    assert out.anchor_balance == pytest.approx(200.0)
    assert out.unposted_accrual == pytest.approx(150.0)
    assert out.balance_estimate == pytest.approx(350.0)
    assert out.balance_model == pytest.approx(140.0)
    # struktura wiekowa przeskalowana do szacunku
    assert sum(l['remaining'] for l in out.lots) == pytest.approx(350.0, abs=0.1)


def test_anchor_is_balance_after_invoice_when_fully_consumed():
    # Tauron konsumuje cały depozyt co miesiąc: previous == used → saldo po fakturze 0;
    # estymat = wyłącznie niezaksięgowane zasilenia z falownika (bez skalowania)
    records = [_rec(2025, m, feedin=100.0) for m in range(1, 5)]
    invoices = {'2025-03': {'deposit_previous_pln': 95.0, 'deposit_used_pln': 95.0}}
    out = calculate(records, invoices, today=date(2025, 5, 1))
    assert out.anchor_balance == pytest.approx(0.0)
    # tylko jedna faktura → za mało par do detekcji, fallback = DEFAULT_POSTING_LAG (1)
    # → niezaksięgowane: 2025-03, 04
    assert out.unposted_accrual == pytest.approx(200.0)
    assert out.balance_estimate == pytest.approx(200.0)


def test_posting_lag_detection_from_invoice_chain():
    # accrued(M) rosnące o 10; faktury: previous(M) = accrued(M−2), w całości konsumowane
    feedins = {m: 90.0 + 10 * m for m in range(1, 13)}     # 100..210
    records = [_rec(2024, m, feedin=feedins[m]) for m in range(1, 13)]
    invoices = {
        f'2024-{m:02d}': {'deposit_previous_pln': feedins[m - 2],
                          'deposit_used_pln': feedins[m - 2]}
        for m in range(3, 13)
    }
    out = calculate(records, invoices, today=date(2025, 1, 15))
    assert out.posting_lag_months == 2
    # saldo po fakturze 2024-12 = 0; niezaksięgowane: eksport 2024-11 (200) + 2024-12 (210)
    assert out.anchor_balance == pytest.approx(0.0)
    assert out.balance_estimate == pytest.approx(410.0)
    # rekonsyliacja 1:1 (bez kalibracji): eksport 2024-01..10 dopasowany idealnie
    tot = out.reconciliation['totals']
    assert tot['model'] == pytest.approx(sum(feedins[m] for m in range(1, 11)))
    assert tot['tauron'] == pytest.approx(tot['model'])
    assert tot['diff_pct'] == pytest.approx(0.0)
    row = next(r for r in out.reconciliation['rows'] if r['ym'] == '2024-05')
    assert row['tauron_implied'] == pytest.approx(feedins[5])
    assert row['diff'] == pytest.approx(0.0)


def test_lag_detection_resists_trend_bias_from_absolute_error():
    """Regresja na realny błąd z 2026-09: gdy implied(M) rośnie wykładniczo,
    porównanie |diff| bezwzględnego (MAE) może wybrać zły (za duży) lag, bo
    zestawienie z DUŻO starszą, mniejszą wartością accrued daje mniejszy błąd
    bezwzględny mimo gorszego dopasowania proporcjonalnego. Dane niżej to
    dokładnie taki przypadek — zweryfikowane niezależnie: stary algorytm MAE
    na tym oknie wybiera lag=2, poprawny (skonstruowany) lag to 1."""
    accrued = {0: 30.0, 1: 42.0, 2: 58.8, 3: 82.32, 4: 115.25, 5: 161.35,
               6: 225.89, 7: 316.24, 8: 442.74, 9: 619.83}
    implied = {2: 35.7, 3: 49.98, 4: 69.97, 5: 97.96, 6: 137.15, 7: 192.01,
               8: 268.8, 9: 376.33}   # = accrued[k-1] * 0.85, lag realny = 1
    months = ['2025-01', '2025-02', '2025-03', '2025-04', '2025-05', '2025-06',
              '2025-07', '2025-08', '2025-09', '2025-10']
    records = [_rec(2025, i + 1, feedin=accrued[i]) for i in range(10)]
    invoices = {
        months[k]: {'deposit_previous_pln': v, 'deposit_used_pln': v, 'deposit_capped': False}
        for k, v in implied.items()
    }
    out = calculate(records, invoices, today=date(2025, 11, 1))
    assert out.posting_lag_months == 1


def test_capped_invoices_excluded_from_reconciliation_and_anchor():
    """Regresja na zgłoszony błąd: od ok. 2026-05 Tauron czasem drukuje w polu
    "Depozyt z okresów poprzednich" samą kwotę zaczepioną na rachunku za
    energię (deposit_capped=True), nie prawdziwe saldo. Takie miesiące nie
    mogą trafiać do rekonsyliacji jako 'ok' ani zasilać kotwicy salda."""
    records = [_rec(2026, m, feedin=v) for m, v in
               ((1, 50.0), (2, 60.0), (3, 70.0), (4, 80.0))]
    invoices = {
        '2026-01': {'deposit_previous_pln': 40.0, 'deposit_used_pln': 40.0,
                    'deposit_capped': False},
        '2026-02': {'deposit_previous_pln': 50.0, 'deposit_used_pln': 50.0,
                    'deposit_capped': True},   # faktura sama capped
        '2026-03': {'deposit_previous_pln': 55.0, 'deposit_used_pln': 55.0,
                    'deposit_capped': False},  # niecapped, ale M-1 (luty) capped
        '2026-04': {'deposit_previous_pln': 70.0, 'deposit_used_pln': 70.0,
                    'deposit_capped': True},   # najnowsza faktura też capped
    }
    out = calculate(records, invoices, today=date(2026, 5, 1))

    rows = {r['ym']: r for r in out.reconciliation['rows']}
    assert rows['2026-01']['status'] == 'capped'   # → faktura 2026-02, sama capped
    assert rows['2026-02']['status'] == 'capped'   # → faktura 2026-03, zepsuta przez luty
    assert rows['2026-03']['status'] == 'capped'   # → faktura 2026-04, sama capped
    assert rows['2026-04']['status'] == 'unposted'  # brak faktury za maj jeszcze
    assert all(r['tauron_implied'] is None for r in rows.values())

    # żadna capped wartość nie wchodzi do sum — Σ tauron = 0, nie fałszywa liczba
    assert out.reconciliation['totals']['tauron'] == pytest.approx(0.0)
    assert out.reconciliation['totals']['model'] == pytest.approx(0.0)

    # najnowsza faktura (2026-04) jest capped → kotwica nieznana, nie 0 zł
    assert out.anchor_balance is None
    assert out.anchor_source == 'model'
    assert out.balance_estimate is None

    # bez balance_estimate skalowanie partii = 1.0 (czysty model FIFO)
    assert sum(l['remaining'] for l in out.lots) == pytest.approx(out.balance_model, abs=0.01)


def test_no_invoices_keeps_model_only():
    records = [_rec(2025, 1, feedin=100.0), _rec(2025, 2, feedin=50.0)]
    out = calculate(records, {}, today=date(2025, 3, 1))
    assert out.balance_estimate is None
    assert out.anchor_balance is None
    assert out.anchor_source == 'model'
    assert out.posting_lag_months == 1   # brak faktur → fallback = DEFAULT_POSTING_LAG
    assert out.reconciliation['totals']['tauron'] == pytest.approx(0.0)
    assert all(r['tauron_implied'] is None for r in out.reconciliation['rows'])
    assert all(r['status'] == 'unposted' for r in out.reconciliation['rows'])


def test_forecast_reports_upcoming_expiry():
    # zasilenie w 2025-06 → przedawni się 2026-06; today 2026-05 → expiring_1m
    records = [_rec(2025, 6, feedin=120.0)] + [
        _rec(2025 + (m - 1) // 12, (m - 1) % 12 + 1) for m in range(7, 17)
    ]
    out = calculate(records, {}, today=date(2026, 5, 15))
    assert out.expiring_1m == pytest.approx(120.0)
    assert out.expiring_3m == pytest.approx(120.0)
    # 20% zwrotu, 80% umorzenia w prognozie 12m
    assert out.projected_refund_12m == pytest.approx(24.0)
    assert out.projected_forfeit_12m == pytest.approx(96.0)


def test_empty_records():
    out = calculate([], {}, today=date(2026, 1, 1))
    assert out.balance_model == 0.0
    assert out.balance_estimate is None
    assert out.expiring_1m == 0.0


def test_consumption_is_sum_of_all_settlements_in_month(tmp_path):
    """Listopad z 3 fakturami (2 części + główna): księga zdejmuje sumę, nie tylko główną."""
    path = tmp_path / 'invoices.json'
    base = {f.name: None for f in fields(InvoiceData)}
    base.update(year=2026, month=11, imported_kwh=0.0, exported_kwh=0.0,
                doc_type='rozliczeniowa', warnings=[])
    for number, period, used in (('F/0001/26', '01.11.2026 - 02.11.2026', 12.34),
                                 ('F/0002/26', '03.11.2026 - 18.11.2026', 101.11),
                                 ('F/0003/26', '19.11.2026 - 30.11.2026', 150.00)):
        invoice_store.upsert(InvoiceData(**{**base, 'invoice_number': number,
                                            'billing_period_raw': period,
                                            'deposit_used_pln': used,
                                            'deposit_previous_pln': 500.0}), path=path)
    records = [_rec(2026, 10, feedin=1000.0), _rec(2026, 11)]
    effective = invoice_store.effective_by_month(invoice_store.load(path))
    out = calculate(records, effective, today=date(2026, 12, 1))

    assert out.months[-1]['consumed'] == pytest.approx(263.45)
    assert out.months[-1]['consumed_source'] == 'faktura'
    assert out.balance_model == pytest.approx(736.55)
    # kotwica i rekonsyliacja liczone jak dotąd, z faktury głównej
    main_only = {'2026-11': {k: v for k, v in effective['2026-11'].items()
                             if k not in ('settlements', 'deposit_used_total_pln')}}
    before = calculate(records, main_only, today=date(2026, 12, 1))
    assert out.anchor_balance == before.anchor_balance == pytest.approx(350.0)
    assert out.reconciliation == before.reconciliation


# ── Symulacja depozytu w Tauronie (cień, następna faktura, sezon, linia dzienna) ──
# Wszystkie kwoty i numery faktur są zmyślone.

def _inv(number, ym, prev=None, used=None, capped=None, sale=500.0, fee=5.0,
         imported=100.0, days=(1, None)):
    y, m = int(ym[:4]), int(ym[5:7])
    end = days[1] or calendar.monthrange(y, m)[1]
    return {'key': f'{ym}~{number}', 'invoice_number': number,
            'billing_period_raw': f'{days[0]:02d}.{m:02d}.{y} - {end:02d}.{m:02d}.{y}',
            'deposit_previous_pln': prev, 'deposit_used_pln': used,
            'energy_sale_gross_pln': sale, 'trade_fee_gross_pln': fee,
            'deposit_capped': capped, 'imported_kwh': imported}


def _month(*invoices):
    used = [i['deposit_used_pln'] for i in invoices if i['deposit_used_pln'] is not None]
    return {**invoices[-1], 'settlements': list(invoices),
            'deposit_used_total_pln': round(sum(used), 2) if used else None}


def test_shadow_balance_bound_snap_and_drift():
    records = [_rec(2025, 1, feedin=100.0), _rec(2025, 2, feedin=80.0)]
    invoices = {
        '2025-02': _month(_inv('T/1', '2025-02', prev=90.0, used=90.0, capped=False)),
        '2025-03': _month(_inv('T/2', '2025-03', prev=30.0, used=30.0, capped=True,
                               sale=35.0, fee=5.0)),
    }
    out = calculate(records, invoices, today=date(2025, 4, 10))

    first, second = out.shadow
    # balance-bound: limit 495 > dostępne 100
    assert first['invoice_number'] == 'T/1'
    assert first['ym'] == '2025-02'
    assert first['accrued'] == pytest.approx(100.0)
    assert first['available'] == pytest.approx(100.0)
    assert first['cap'] == pytest.approx(495.0)
    assert first['used_shadow'] == pytest.approx(100.0)
    assert first['used_invoice'] == pytest.approx(90.0)
    assert first['diff'] == pytest.approx(10.0)
    assert first['snapped'] is True
    assert first['drift'] == pytest.approx(10.0)
    assert first['after'] == pytest.approx(0.0)
    assert first['skipped'] is None
    # cap-bound: limit 30 < dostępne 80; faktura capped → bez zerowania
    assert second['available'] == pytest.approx(80.0)
    assert second['cap'] == pytest.approx(30.0)
    assert second['used_shadow'] == pytest.approx(30.0)
    assert second['diff'] == pytest.approx(0.0)
    assert second['snapped'] is False
    assert second['drift'] is None
    assert second['after'] == pytest.approx(50.0)


def test_shadow_three_parts_post_accrual_once():
    records = [_rec(2025, 10, feedin=200.0)]
    invoices = {'2025-11': _month(
        _inv('P/1', '2025-11', prev=10.0, used=10.0, capped=True, days=(1, 2)),
        _inv('P/2', '2025-11', prev=60.0, used=60.0, capped=True, days=(3, 18)),
        _inv('P/3', '2025-11', prev=70.0, used=70.0, capped=True, days=(19, 30)),
    )}
    out = calculate(records, invoices, today=date(2025, 12, 5))

    assert [r['invoice_number'] for r in out.shadow] == ['P/1', 'P/2', 'P/3']
    assert [r['accrued'] for r in out.shadow] == pytest.approx([200.0, 0.0, 0.0])
    assert [r['available'] for r in out.shadow] == pytest.approx([200.0, 190.0, 130.0])
    assert [r['after'] for r in out.shadow] == pytest.approx([190.0, 130.0, 60.0])


def test_shadow_posts_all_missing_months_after_invoice_gap():
    records = [_rec(2025, m, feedin=10.0 * m) for m in range(1, 6)]
    invoices = {
        '2025-02': _month(_inv('G/1', '2025-02', prev=1.0, used=1.0, capped=True)),
        '2025-05': _month(_inv('G/2', '2025-05', prev=1.0, used=1.0, capped=True)),
    }
    out = calculate(records, invoices, today=date(2025, 6, 2))
    # G/1: eksport 01 (10); G/2: eksport 02+03+04 (90)
    assert [r['accrued'] for r in out.shadow] == pytest.approx([10.0, 90.0])
    assert out.shadow[-1]['after'] == pytest.approx(98.0)


def test_shadow_skips_invoice_without_deposit_fields_but_still_posts():
    records = [_rec(2025, 1, feedin=100.0)]
    invoices = {'2025-02': _month(_inv('S/1', '2025-02', sale=None, fee=None))}
    out = calculate(records, invoices, today=date(2025, 3, 5))
    row = out.shadow[0]
    assert row['skipped'] == 'brak_pol_depozytu'
    assert row['accrued'] == pytest.approx(100.0)
    assert row['cap'] is None and row['used_shadow'] is None and row['diff'] is None
    assert row['after'] == pytest.approx(100.0)


def test_shadow_without_sale_or_fee_has_no_cap():
    records = [_rec(2025, 1, feedin=100.0)]
    invoices = {'2025-02': _month(_inv('S/2', '2025-02', prev=40.0, used=40.0,
                                       capped=True, fee=None))}
    row = calculate(records, invoices, today=date(2025, 3, 5)).shadow[0]
    assert row['cap'] is None and row['used_shadow'] is None and row['diff'] is None
    assert row['after'] == pytest.approx(60.0)


def test_shadow_record_without_settlements_is_one_invoice():
    records = [_rec(2025, 1, feedin=100.0)]
    invoices = {'2025-02': {'invoice_number': 'S/3', 'deposit_previous_pln': 100.0,
                            'deposit_used_pln': 100.0, 'deposit_capped': False}}
    out = calculate(records, invoices, today=date(2025, 3, 5))
    assert len(out.shadow) == 1
    assert out.shadow[0]['key'] == '2025-02'
    assert out.shadow[0]['invoice_number'] == 'S/3'


def _season_fixture():
    """2026-03..11: depozyt wyzerowany zimą/w kwietniu, lag 1, w listopadzie 3 faktury."""
    feedins = {3: 60.0, 4: 90.0, 5: 120.0, 6: 130.0, 7: 125.0, 8: 100.0,
               9: 80.0, 10: 40.0, 11: 6.0}
    records = [_rec(2026, m, feedin=v) for m, v in feedins.items()]
    records.append(_rec(2026, 12, purchased=240.0))

    def _drained(number, ym, amount):
        return _month(_inv(number, ym, prev=amount, used=amount, capped=False))

    def _capped(number, ym, amount):
        return _month(_inv(number, ym, prev=amount, used=amount, capped=True,
                           sale=amount + 5.0))

    invoices = {
        '2026-03': _drained('F/03', '2026-03', 30.0),
        '2026-04': _drained('F/04', '2026-04', 60.0),
        '2026-05': _drained('F/05', '2026-05', 90.0),
        '2026-06': _capped('F/06', '2026-06', 50.0),
        '2026-07': _capped('F/07', '2026-07', 40.0),
        '2026-08': _capped('F/08', '2026-08', 45.0),
        '2026-09': _capped('F/09', '2026-09', 150.0),
        '2026-10': _capped('F/10', '2026-10', 170.0),
        '2026-11': _month(
            _inv('F/11a', '2026-11', prev=16.0, used=16.0, capped=True,
                 sale=21.0, days=(1, 2)),
            _inv('F/11b', '2026-11', prev=40.0, used=40.0, capped=True,
                 sale=45.0, days=(3, 18)),
            _inv('F/11c', '2026-11', prev=50.0, used=50.0, capped=True,
                 sale=55.0, imported=50.0, days=(19, 30)),
        ),
    }
    return records, invoices


def test_next_invoice_takes_whole_remaining_balance():
    records, invoices = _season_fixture()
    issue = {f'F/{m:02d}': date(2026, m + 1, 10) for m in range(3, 11)}
    issue['F/11c'] = date(2026, 12, 10)
    out = calculate(records, invoices, today=date(2026, 12, 12),
                    current_accrual_est=1.5, issue_dates=issue)

    assert out.posting_lag_months == 1
    assert out.shadow[-1]['after'] == pytest.approx(34.0)
    nxt = out.next_invoice
    assert nxt['billing_ym'] == '2026-12'
    assert nxt['accrual_ym'] == '2026-11'
    assert nxt['accrued'] == pytest.approx(6.0)
    assert nxt['estimated'] is False
    assert nxt['available'] == pytest.approx(40.0)
    # 240 kWh / 12 dni × 31 dni × (55 zł / 50 kWh)
    assert nxt['energy_cost_proj'] == pytest.approx(682.0)
    assert (nxt['kwh'], nxt['basis_ym']) == (pytest.approx(620.0), '2026-12')
    assert (nxt['kwh_to_date'], nxt['days'], nxt['days_in_month']) == (pytest.approx(240.0), 12, 31)
    assert nxt['price_per_kwh'] == pytest.approx(1.1)
    assert nxt['price_invoice'] == out.shadow[-1]['invoice_number']
    assert nxt['used'] == pytest.approx(40.0)
    assert nxt['after'] == pytest.approx(0.0)
    assert nxt['pending_after'] == pytest.approx(1.5)
    assert nxt['expected_issue'] == '2027-01-10'
    json.dumps(asdict(out))


def test_next_invoice_current_month_accrual_is_estimated():
    records = [_rec(2026, 4, feedin=100.0), _rec(2026, 5, purchased=100.0)]
    invoices = {'2026-05': _month(_inv('N/1', '2026-05', prev=20.0, used=20.0,
                                       capped=True, sale=50.0, imported=100.0,
                                       days=(1, 8)))}
    out = calculate(records, invoices, today=date(2026, 5, 20), current_accrual_est=55.0)
    nxt = out.next_invoice
    assert nxt['billing_ym'] == '2026-06'
    assert nxt['accrual_ym'] == '2026-05'
    assert nxt['estimated'] is True
    assert nxt['accrued'] == pytest.approx(55.0)
    assert nxt['available'] == pytest.approx(135.0)
    # 100 kWh / 20 dni × 30 dni × 0,5
    assert nxt['energy_cost_proj'] == pytest.approx(75.0)
    assert nxt['used'] == pytest.approx(75.0)
    assert nxt['after'] == pytest.approx(60.0)
    assert nxt['pending_after'] == pytest.approx(60.0)
    assert nxt['expected_issue'] is None


def test_next_invoice_unknown_cost_and_unknown_accrual_give_none():
    records = [_rec(2026, 1, feedin=100.0)]
    invoices = {'2026-02': _month(_inv('N/2', '2026-02', prev=10.0, used=10.0,
                                       capped=True))}
    nxt = calculate(records, invoices, today=date(2026, 3, 5)).next_invoice
    # brak rekordu bieżącego → kosztu nie da się policzyć;
    # brak rekordu za luty → zasilenie nieznane
    assert nxt['accrued'] is None and nxt['available'] is None
    assert nxt['energy_cost_proj'] is None
    assert nxt['used'] is None and nxt['after'] is None and nxt['pending_after'] is None

    records += [MonthlyRecord(year=2026, month=2, feedin_revenue_pln=20.0)]
    nxt = calculate(records, invoices, today=date(2026, 3, 5)).next_invoice
    assert nxt['available'] == pytest.approx(110.0)
    assert nxt['used'] is None


def test_next_invoice_unknown_balance_when_last_invoice_has_no_deposit_fields():
    records = [_rec(2026, 1, feedin=100.0), _rec(2026, 2, feedin=20.0)]
    invoices = {
        '2026-02': _month(_inv('N/4', '2026-02', prev=80.0, used=10.0, capped=True)),
        '2026-03': _month(_inv('N/5', '2026-03')),
    }
    nxt = calculate(records, invoices, today=date(2026, 3, 20), current_accrual_est=5.0).next_invoice
    assert nxt['billing_ym'] == '2026-04'
    assert nxt['available'] is None
    assert nxt['used'] is None and nxt['after'] is None


def test_next_invoice_expected_issue_median_of_last_six_clamped():
    records = [_rec(2025, 12, feedin=10.0)]
    invoices = {'2026-01': _month(_inv('N/3', '2026-01', prev=1.0, used=1.0, capped=True))}
    issue = {'old': date(2024, 1, 1), 'a': date(2025, 8, 30), 'b': date(2025, 9, 30),
             'c': date(2025, 10, 31), 'd': date(2025, 11, 29), 'e': date(2025, 12, 31),
             'f': date(2026, 1, 30)}
    nxt = calculate(records, invoices, today=date(2026, 2, 3), issue_dates=issue).next_invoice
    assert nxt['billing_ym'] == '2026-02'
    assert nxt['expected_issue'] == '2026-03-30'
    nxt = calculate(records, {'2025-12': invoices['2026-01']}, today=date(2026, 2, 3),
                    issue_dates=issue).next_invoice
    assert nxt['expected_issue'] == '2026-02-28'


def test_season_starts_at_april_trough():
    records, invoices = _season_fixture()
    out = calculate(records, invoices, today=date(2026, 12, 12), current_accrual_est=1.5)
    s = out.season
    assert s['start'] == '2026-04'
    assert s['start_source'] == 'faktura'
    assert s['trough_ym'] == '2026-04'
    assert s['trough_invoice_number'] == 'F/04'
    assert s['accrued'] == pytest.approx(692.5)
    assert s['consumed'] == pytest.approx(651.0)
    assert s['now'] == pytest.approx(41.5)


def test_season_fallback_to_march_without_trough():
    records = [_rec(2025, 2, feedin=10.0), _rec(2025, 3, feedin=20.0),
               _rec(2025, 4, feedin=30.0)]
    invoices = {'2025-04': _month(_inv('Z/1', '2025-04', prev=5.0, used=5.0, capped=True))}
    s = calculate(records, invoices, today=date(2025, 5, 10), current_accrual_est=4.0).season
    assert s['start'] == '2025-03'
    assert s['start_source'] == 'fallback'
    assert s['trough_ym'] is None and s['trough_invoice_number'] is None
    assert s['accrued'] == pytest.approx(54.0)
    assert s['consumed'] == pytest.approx(5.0)
    # po fakturze: 20 (eksport 03) − 5 = 15; niezaksięgowane: 04 (30) + bieżący (4)
    assert s['now'] == pytest.approx(49.0)

    s = calculate(records, {}, today=date(2026, 2, 10)).season
    assert s['start'] == '2025-03'
    assert s['consumed'] == pytest.approx(0.0)
    assert s['now'] is None


def _daily_case(**kwargs):
    records = [_rec(2026, 1, feedin=100.0), _rec(2026, 2, feedin=8.0)]
    invoices = {
        '2026-01': _month(_inv('D/1', '2026-01', prev=0.0, used=0.0, capped=False)),
        '2026-02': _month(_inv('D/2', '2026-02', prev=100.0, used=60.0, capped=False)),
    }
    args = {
        'daily_export': {date(2025, 1, 1): 0.0, date(2026, 1, 5): 10.0,
                         date(2026, 2, 3): 20.0, date(2026, 3, 2): 5.0},
        'price_by_month': {'2026-01': 0.5, '2026-02': 0.4, '2026-03': 0.3},
    }
    args.update(kwargs)
    out = calculate(records, invoices, today=date(2026, 3, 15), **args)
    return out, {r['date']: r for r in out.daily or []}


def test_daily_steps_on_issue_date():
    out, days = _daily_case(issue_dates={'D/1': date(2026, 2, 10), 'D/2': date(2026, 3, 12)})
    assert out.daily[0]['date'] == '2025-03-16'
    assert out.daily[-1]['date'] == '2026-03-15'
    assert len(out.daily) == 365
    assert days['2026-02-09'] == {'date': '2026-02-09', 'tauron': None, 'earned': None}
    assert days['2026-02-10']['tauron'] == pytest.approx(0.0)
    assert days['2026-02-10']['earned'] == pytest.approx(13.0)
    assert days['2026-03-11']['tauron'] == pytest.approx(0.0)
    assert days['2026-03-11']['earned'] == pytest.approx(14.5)
    assert days['2026-03-12']['tauron'] == pytest.approx(40.0)
    assert days['2026-03-12']['earned'] == pytest.approx(49.5)
    json.dumps(asdict(out))


def test_daily_without_issue_dates_uses_period_end_plus_10_days():
    _, days = _daily_case()
    assert days['2026-02-09']['tauron'] is None
    assert days['2026-02-10']['tauron'] == pytest.approx(0.0)
    assert days['2026-03-09']['tauron'] == pytest.approx(0.0)
    assert days['2026-03-10']['tauron'] == pytest.approx(40.0)


def test_daily_missing_price_or_export_history_gives_no_earned():
    _, days = _daily_case(price_by_month={'2026-01': 0.5, '2026-03': 0.3})
    assert days['2026-02-10']['tauron'] == pytest.approx(0.0)
    assert days['2026-02-10']['earned'] is None

    # eksport zaczyna się po początku niezaksięgowanego okresu
    _, days = _daily_case(daily_export={date(2026, 2, 1): 0.0, date(2026, 2, 3): 20.0,
                                        date(2026, 3, 2): 5.0})
    assert days['2026-02-10']['earned'] is None
    assert days['2026-03-10']['earned'] == pytest.approx(49.5)


@pytest.mark.parametrize('export', [None, {}])
def test_daily_is_none_without_export(export):
    out, _ = _daily_case(daily_export=export)
    assert out.daily is None


def test_no_invoices_has_empty_simulation():
    out = calculate([_rec(2025, 1, feedin=10.0)], {}, today=date(2025, 3, 1),
                    daily_export={date(2025, 1, 1): 1.0}, price_by_month={'2025-01': 1.0})
    assert out.shadow == []
    assert out.next_invoice is None
    assert all(r['tauron'] is None and r['earned'] is None for r in out.daily)


def test_unassigned_correction_in_month_with_parts_is_logged(tmp_path, caplog):
    path = tmp_path / 'invoices.json'
    base = {f.name: None for f in fields(InvoiceData)}
    base.update(year=2026, month=11, imported_kwh=7.0, exported_kwh=0.0,
                doc_type='rozliczeniowa', warnings=[])
    for number, period in (('F/0101/26', '01.11.2026 - 02.11.2026'),
                           ('F/0102/26', '03.11.2026 - 30.11.2026')):
        invoice_store.upsert(InvoiceData(**{**base, 'invoice_number': number,
                                            'billing_period_raw': period,
                                            'deposit_used_pln': 5.0}), path=path)
    invoice_store.upsert(InvoiceData(**{**base, 'invoice_number': 'K/0009/26',
                                        'doc_type': 'korekta',
                                        'deposit_used_pln': 4.0}), path=path)
    stored = invoice_store.load(path)
    kor_key = next(k for k in stored if '~kor~' in k)

    with caplog.at_level(logging.WARNING, logger='pv_roi_tracker.invoice_store'):
        effective = invoice_store.effective_by_month(stored)

    assert [s['imported_kwh'] for s in effective['2026-11']['settlements']] == [7.0, 7.0]
    assert any(r.levelno == logging.WARNING and kor_key in r.getMessage()
               for r in caplog.records)


def test_next_invoice_closed_month_uses_its_own_consumption():
    records, invoices = _season_fixture()
    records[-1] = _rec(2026, 12, purchased=310.0)
    records.append(_rec(2027, 1, purchased=10.0))
    invoices['2026-12'] = _month(_inv('F/12', '2026-12', prev=40.0, used=40.0, capped=False))
    nxt = calculate(records, invoices, today=date(2027, 2, 5)).next_invoice
    assert nxt['billing_ym'] == '2027-01'
    # zużycie stycznia (10 kWh), nie dzienne tempo lutego; cena 500 zł / 100 kWh
    assert nxt['energy_cost_proj'] == pytest.approx(50.0)


def test_next_invoice_expected_issue_ignores_non_billing_documents():
    records, invoices = _season_fixture()
    issue = {f'F/{m:02d}': date(2026, m + 1, 10) for m in range(3, 11)}
    issue.update({f'KOR/{i}': date(2026, 12, 28) for i in range(6)})
    nxt = calculate(records, invoices, today=date(2026, 12, 12), issue_dates=issue).next_invoice
    assert nxt['expected_issue'] == '2027-01-10'


@pytest.mark.parametrize('capped,prev,used', [(True, 60.0, 60.0), (False, 90.0, 60.0)])
def test_season_trough_needs_confirmed_zero(capped, prev, used):
    records, invoices = _season_fixture()
    invoices['2026-04'] = _month(_inv('F/04', '2026-04', prev=prev, used=used, capped=capped,
                                      sale=used + 5.0))
    season = calculate(records, invoices, today=date(2026, 12, 12)).season
    assert season['trough_ym'] != '2026-04'


def test_season_lists_months_without_accrual():
    records, invoices = _season_fixture()
    records[-2] = _rec(2026, 11, feedin=None)
    season = calculate(records, invoices, today=date(2026, 12, 12),
                       current_accrual_est=1.5).season
    assert season['missing_months'] == ['2026-11']


def test_last_invoice_without_deposit_fields_gives_no_balance():
    records, invoices = _season_fixture()
    invoices['2026-12'] = _month(_inv('F/12', '2026-12'))
    out = calculate(records, invoices, today=date(2027, 1, 12),
                    daily_export={date(2025, 1, 1): 1.0}, price_by_month={})
    assert out.season['now'] is None
    assert out.daily[-1]['tauron'] is None and out.daily[-1]['earned'] is None


def test_simulation_error_keeps_ledger(monkeypatch, caplog):
    from pv_roi_tracker import deposit

    def boom(*a, **k):
        raise ValueError('x')

    monkeypatch.setattr(deposit, '_season', boom)
    records, invoices = _season_fixture()
    out = deposit.calculate(records, invoices, today=date(2026, 12, 12))
    assert out.balance_model is not None and out.months
    assert out.shadow == [] and out.season is None and out.next_invoice is None
    assert 'symulacja Taurona' in caplog.text


def test_issue_date_impossible_period_falls_back_to_month_end():
    from pv_roi_tracker.deposit import _issue_date
    inv = {'billing_period_raw': '01.11.2026 - 31.11.2026'}
    assert _issue_date('2026-11', inv, {}) == date(2026, 12, 10)


def test_shadow_with_two_month_lag_posts_earlier_accrual():
    from pv_roi_tracker.deposit import _shadow_ledger
    rows = _shadow_ledger([('2026-05', _inv('L/1', '2026-05', prev=0.0, used=0.0, capped=True))],
                          {'2026-03': 7.0, '2026-04': 9.0}, 2)
    assert rows[0]['accrued'] == pytest.approx(7.0)


def test_next_invoice_basis_is_closed_month_or_none():
    records, invoices = _season_fixture()
    for r in records:
        r.purchased_kwh = None
    nxt = calculate(records, invoices, today=date(2026, 12, 12)).next_invoice
    assert (nxt['kwh'], nxt['basis_ym']) == (None, None)
    records.append(_rec(2027, 1))
    records[-2].purchased_kwh = 123.456
    closed_ym = f'{records[-2].year}-{records[-2].month:02d}'
    nxt = calculate(records, invoices, today=date(2027, 1, 5)).next_invoice
    assert nxt['billing_ym'] == closed_ym
    assert (nxt['kwh'], nxt['basis_ym']) == (123.46, closed_ym)
    assert (nxt['kwh_to_date'], nxt['days']) == (123.46, None)


def test_next_invoice_days_in_month_dotyczy_miesiaca_bazowego():
    records, invoices = _season_fixture()
    records.append(_rec(2027, 2))
    closed = records[-2]
    closed.purchased_kwh = None
    records[-1].purchased_kwh = 280.0
    nxt = calculate(records, invoices, today=date(2027, 2, 28)).next_invoice
    assert nxt['billing_ym'] == f'{closed.year}-{closed.month:02d}'
    assert nxt['basis_ym'] == '2027-02'
    assert (nxt['days'], nxt['days_in_month']) == (28, 28)
    assert nxt['kwh'] == pytest.approx(10.0 * calendar.monthrange(closed.year, closed.month)[1])
