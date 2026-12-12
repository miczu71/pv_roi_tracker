"""Tests for invoice_store.py — PDF persistence is the focus here (the rest
of the store's behaviour is exercised indirectly via test_invoice_parser.py
fixtures and main.py's reconcile flow)."""
import pytest
from pathlib import Path

from pv_roi_tracker import invoice_store
from pv_roi_tracker.invoice_parser import InvoiceData


def _data(year=2025, month=10, imported=300.0, exported=101.0, warnings=None) -> InvoiceData:
    return InvoiceData(
        year=year, month=month,
        imported_kwh=imported, exported_kwh=exported,
        imported_kwh_peak=None, imported_kwh_offpeak=None,
        exported_kwh_peak=None, exported_kwh_offpeak=None,
        energy_peak_net=None, energy_offpeak_net=None,
        dist_var_peak_net=None, dist_var_offpeak_net=None,
        dist_jakosciowa_net=None, dist_oze_net=None, dist_kogeneracja_net=None,
        fixed_mocowa_net=None, fixed_abonament_net=None, fixed_stalysieciowy_net=None,
        warnings=warnings or [],
    )


@pytest.fixture
def store_path(tmp_path) -> Path:
    return tmp_path / 'invoices.json'


# ── PDF persistence on upsert ───────────────────────────────────────────────

def test_upsert_with_pdf_bytes_saves_file(store_path):
    key = invoice_store.upsert(_data(), filename='fv.pdf', pdf_bytes=b'%PDF-fake-bytes',
                               path=store_path)
    assert key == '2025-10'
    rec = invoice_store.get(key, store_path)
    assert rec['pdf_path']
    assert Path(rec['pdf_path']).exists()
    assert Path(rec['pdf_path']).read_bytes() == b'%PDF-fake-bytes'


def test_upsert_without_pdf_bytes_no_pdf_path(store_path):
    key = invoice_store.upsert(_data(), filename='fv.pdf', path=store_path)
    rec = invoice_store.get(key, store_path)
    assert 'pdf_path' not in rec


def test_load_pdf_round_trip(store_path):
    key = invoice_store.upsert(_data(), pdf_bytes=b'hello-pdf', path=store_path)
    assert invoice_store.load_pdf(key, store_path) == b'hello-pdf'


def test_load_pdf_missing_returns_none(store_path):
    assert invoice_store.load_pdf('2099-01', store_path) is None


def test_pdf_dir_is_sibling_of_json(store_path):
    invoice_store.upsert(_data(), pdf_bytes=b'x', path=store_path)
    assert invoice_store.pdf_dir(store_path) == store_path.parent / 'pdfs'


# ── PDF persistence on stub (failed parse) ──────────────────────────────────

def test_upsert_stub_with_pdf_bytes(store_path):
    key = invoice_store.upsert_stub('bad.pdf', 'raw text', 'boom', path=store_path,
                                    pdf_bytes=b'%PDF-stub')
    rec = invoice_store.get(key, store_path)
    assert rec['pdf_path']
    assert invoice_store.load_pdf(key, store_path) == b'%PDF-stub'


# ── Remove deletes the PDF too ──────────────────────────────────────────────

def test_remove_deletes_stored_pdf(store_path):
    key = invoice_store.upsert(_data(), pdf_bytes=b'to-be-deleted', path=store_path)
    pdf_file = invoice_store.pdf_path_for(key, store_path)
    assert pdf_file.exists()
    invoice_store.remove(key, store_path)
    assert not pdf_file.exists()
    assert invoice_store.get(key, store_path) is None


def test_remove_without_pdf_does_not_raise(store_path):
    key = invoice_store.upsert(_data(), path=store_path)  # no pdf_bytes
    invoice_store.remove(key, store_path)  # must not raise even though no PDF exists
    assert invoice_store.get(key, store_path) is None


# ── Correction keying ────────────────────────────────────────────────────────

def _korekta(year=2025, month=11, inv_num='T/K1/BN567872/0009/26') -> InvoiceData:
    base = _data(year, month)
    # Create a copy with doc_type=korekta
    from dataclasses import replace
    return replace(base, doc_type='korekta', invoice_number=inv_num,
                   corrects_number='T/K1/BN567872/0005/26',
                   correction_delta_pln=1.89,
                   deposit_previous_pln=228.90,
                   deposit_used_pln=228.90,
                   amount_due_pln=232.52,
                   prev_deposit_previous_pln=230.79)


def _nota(year=2026, month=3, inv_num='K1NBN567872/025') -> InvoiceData:
    base = _data(year, month, imported=0.0, exported=0.0)
    from dataclasses import replace
    return replace(base, doc_type='nota', invoice_number=inv_num,
                   corrects_number='K1N0474969',
                   correction_delta_pln=125.34,
                   amount_due_pln=125.34,
                   requires_payment=False)


def test_upsert_korekta_gets_kor_key(store_path):
    """Korekty must be stored under a ~kor~ key, not overwriting the billing record."""
    billing_key = invoice_store.upsert(_data(2025, 11), path=store_path)
    kor = _korekta()
    kor_key = invoice_store.upsert(kor, path=store_path)
    assert billing_key == '2025-11'
    assert '~kor~' in kor_key
    assert kor_key.startswith('2025-11~kor~')
    # Both records must coexist
    all_inv = invoice_store.load(store_path)
    assert '2025-11' in all_inv
    assert kor_key in all_inv


def test_upsert_nota_gets_nota_key(store_path):
    nota = _nota()
    nota_key = invoice_store.upsert(nota, path=store_path)
    assert '~nota~' in nota_key
    assert nota_key.startswith('2026-03~nota~')


def test_upsert_korekta_idempotent(store_path):
    """Re-uploading the same korekta PDF must overwrite the same key (dedup)."""
    kor = _korekta()
    key1 = invoice_store.upsert(kor, path=store_path)
    key2 = invoice_store.upsert(kor, path=store_path)
    assert key1 == key2
    assert len([k for k in invoice_store.load(store_path) if '~kor~' in k]) == 1


# ── filter_billing ───────────────────────────────────────────────────────────

def test_filter_billing_excludes_corrections(store_path):
    invoice_store.upsert(_data(2025, 11), path=store_path)
    invoice_store.upsert(_korekta(2025, 11), path=store_path)
    invoice_store.upsert(_nota(2026, 3), path=store_path)
    all_inv = invoice_store.load(store_path)
    billing = invoice_store.filter_billing(all_inv)
    assert '2025-11' in billing
    assert all('~kor~' not in k and '~nota~' not in k for k in billing)
    assert len(billing) == 1


def test_filter_billing_excludes_stubs(store_path):
    invoice_store.upsert_stub('bad.pdf', 'raw', 'error', path=store_path)
    invoice_store.upsert(_data(), path=store_path)
    all_inv = invoice_store.load(store_path)
    billing = invoice_store.filter_billing(all_inv)
    assert all(not k.startswith('unparsed-') for k in billing)


# ── corrections_for ──────────────────────────────────────────────────────────

def test_corrections_for_returns_nested_corrections(store_path):
    invoice_store.upsert(_data(2025, 11), path=store_path)
    invoice_store.upsert(_korekta(2025, 11, 'T/K1/BN567872/0009/26'), path=store_path)
    invoice_store.upsert(_nota(2026, 3), path=store_path)  # different month
    all_inv = invoice_store.load(store_path)
    cors = invoice_store.corrections_for(all_inv, '2025-11')
    assert len(cors) == 1
    assert cors[0]['doc_type'] == 'korekta'
    assert '~kor~' in cors[0]['key']


def test_corrections_for_empty_when_none(store_path):
    invoice_store.upsert(_data(), path=store_path)
    all_inv = invoice_store.load(store_path)
    cors = invoice_store.corrections_for(all_inv, '2025-10')
    assert cors == []


# ── effective_by_month ────────────────────────────────────────────────────────

def test_effective_by_month_overlays_deposit(store_path):
    """effective_by_month must overlay deposit from the korekta onto billing record."""
    base = _data(2025, 11)
    from dataclasses import replace
    base_with_deposit = replace(base, deposit_previous_pln=230.79, deposit_used_pln=230.79,
                                 amount_due_pln=230.63)
    invoice_store.upsert(base_with_deposit, path=store_path)
    invoice_store.upsert(_korekta(2025, 11), path=store_path)
    all_inv = invoice_store.load(store_path)
    eff = invoice_store.effective_by_month(all_inv)
    assert '2025-11' in eff
    assert eff['2025-11']['deposit_previous_pln'] == pytest.approx(228.90, abs=0.01)
    assert eff['2025-11']['deposit_used_pln'] == pytest.approx(228.90, abs=0.01)
    assert eff['2025-11']['amount_due_pln'] == pytest.approx(232.52, abs=0.01)


def test_effective_by_month_no_correction_unchanged(store_path):
    """When no korekta exists, the billing record is returned as-is."""
    invoice_store.upsert(_data(), path=store_path)
    all_inv = invoice_store.load(store_path)
    eff = invoice_store.effective_by_month(all_inv)
    assert '2025-10' in eff
    # Without a korekta, deposit fields stay at their parsed values (None in _data())
    assert eff['2025-10'].get('deposit_previous_pln') is None


def test_effective_by_month_excludes_nota_keys(store_path):
    """Nota records must never appear as top-level keys in effective_by_month output."""
    invoice_store.upsert(_data(2026, 3), path=store_path)
    invoice_store.upsert(_nota(2026, 3), path=store_path)
    all_inv = invoice_store.load(store_path)
    eff = invoice_store.effective_by_month(all_inv)
    assert all('~nota~' not in k for k in eff)


# ── Safe-write regression (same fix as historic_store — see its test file) ──

def test_load_missing_with_bak_present_recovers_from_bak(store_path):
    invoice_store.upsert(_data(), path=store_path)
    bak = store_path.with_suffix('.json.bak')
    bak.write_text(store_path.read_text())
    store_path.unlink()   # simulate a crash that left only the .bak behind

    loaded = invoice_store.load(store_path)
    assert '2025-10' in loaded


def test_save_does_not_delete_target_before_atomic_replace(store_path, monkeypatch):
    """A crash mid-save must never leave invoices.json missing (see
    historic_store's identical test for the full incident writeup)."""
    invoice_store.upsert(_data(), path=store_path)

    original_rename = Path.rename
    seen_missing = []

    def _spy_rename(self, target):
        seen_missing.append(store_path.exists())
        return original_rename(self, target)

    monkeypatch.setattr(Path, 'rename', _spy_rename)
    invoice_store.upsert(_data(year=2025, month=11), path=store_path)

    assert seen_missing == [True]
    assert store_path.with_suffix('.json.bak').exists()


# ── needs_training derivation from parser warnings (docs/AUDIT_2026_08_10.md) ─

def test_upsert_flags_needs_training_on_missing_field_warning(store_path):
    """A warning reporting a field the parser genuinely could not find
    ('… nie znaleziony', no fallback) must flip needs_training on — this is
    the exact 2024-01 case: 5 such warnings (missing mocowa/abonament/stały
    sieciowy/jakościowa/fixed_total_net) left the invoice silently excluded
    from layout training and understated cost_breakdown for that month."""
    data = _data(warnings=[
        'stawka jakościowa nie znaleziona (użyto 0)',
        'opłata mocowa nie znaleziona',
        'abonament nie znaleziony',
        'składnik stały sieciowy nie znaleziony',
        'fixed_total_net nieobliczony — brakuje co najmniej jednej opłaty stałej',
    ])
    key = invoice_store.upsert(data, path=store_path)
    rec = invoice_store.get(key, store_path)
    assert rec['needs_training'] is True


def test_upsert_does_not_flag_training_for_plausibility_or_fallback_warnings(store_path):
    """A '(użyto 0)' fallback warning alone, or a 'walidacja:' plausibility
    check on a value the parser DID find (e.g. avg_price looking high in a
    low-import month), must not trigger needs_training — these aren't parse
    failures and flagging them would just be noise in the training queue."""
    data = _data(warnings=[
        'stawka jakościowa nie znaleziona (użyto 0)',
        'walidacja: średnia cena 3.5000 zł/kWh poza rozsądnym zakresem [0.10, 3.00]',
    ])
    key = invoice_store.upsert(data, path=store_path)
    rec = invoice_store.get(key, store_path)
    assert rec['needs_training'] is False


def test_upsert_no_warnings_needs_training_false(store_path):
    key = invoice_store.upsert(_data(), path=store_path)
    rec = invoice_store.get(key, store_path)
    assert rec['needs_training'] is False


# ── korekty bez numeru: deterministyczny klucz, wybór łańcuchowy, migracja ───

def _kor(month=11, year=2023, *, number=None, prev_dep=None, dep_prev=None, amount=None):
    d = _data(year=year, month=month)
    d.doc_type = 'korekta'
    d.invoice_number = number
    d.prev_deposit_previous_pln = prev_dep
    d.deposit_previous_pln = dep_prev
    d.deposit_used_pln = dep_prev
    d.amount_due_pln = amount
    return d


def test_numberless_korekta_same_document_overwrites_same_key(store_path):
    k1 = invoice_store.upsert(_kor(), filename='T_K1_1000002_24.pdf', path=store_path)
    k2 = invoice_store.upsert(_kor(), filename='ebok_T-K1-1000002-24.pdf', path=store_path)
    assert k1 == k2
    assert len([k for k in invoice_store.load(store_path) if '~kor~' in k]) == 1


def test_numberless_korekty_of_different_documents_get_different_keys(store_path):
    k1 = invoice_store.upsert(_kor(), filename='ebok_T-K1-1000001-24.pdf', path=store_path)
    k2 = invoice_store.upsert(_kor(), filename='ebok_T-K1-1000002-24.pdf', path=store_path)
    assert k1 != k2


def _store_chain(store_path):
    """2023-11: faktura + starsza korekta (50 → 48) i późniejsza (48 → 52).
    Klucze timestampowe, starsza sortuje się NA KOŃCU (jak po imporcie 19.10.2026)."""
    base = _data(year=2023, month=11)
    base.deposit_previous_pln = 50.00
    base.deposit_used_pln = 50.00
    base.amount_due_pln = 1000.00
    invoice_store.upsert(base, filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    older = invoice_store._to_record(_kor(prev_dep=50.00, dep_prev=48.00, amount=1010.00), 'ebok_T-K1-1000001-24.pdf', False)
    later = invoice_store._to_record(_kor(prev_dep=48.00, dep_prev=52.00, amount=1005.00), 'T_K1_1000002_24.pdf', False)
    doc['invoices']['2023-11~kor~1790601115'] = later
    doc['invoices']['2023-11~kor~1792388893'] = older
    invoice_store._save_document(doc, store_path)


def test_effective_by_month_picks_latest_correction_in_chain_not_last_key(store_path):
    _store_chain(store_path)
    eff = invoice_store.effective_by_month(invoice_store.load(store_path))
    assert eff['2023-11']['deposit_previous_pln'] == pytest.approx(52.00)
    assert eff['2023-11']['amount_due_pln'] == pytest.approx(1005.00)


def test_effective_by_month_falls_back_to_last_key_without_chain(store_path):
    base = _data(year=2024, month=3)
    invoice_store.upsert(base, filename='fv.pdf', path=store_path)
    invoice_store.upsert(_kor(3, 2024, number='T/K1/A/1/24', dep_prev=1.0, amount=10.0), path=store_path)
    invoice_store.upsert(_kor(3, 2024, number='T/K1/B/2/24', dep_prev=2.0, amount=20.0), path=store_path)
    eff = invoice_store.effective_by_month(invoice_store.load(store_path))
    assert eff['2024-03']['amount_due_pln'] == pytest.approx(20.0)


def test_dedupe_corrections_merges_copies_keeps_one_and_is_idempotent(store_path):
    invoice_store.upsert(_data(year=2024, month=12), filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    for i, name in enumerate(['T_K1_1000003_25.pdf', 'T_K1_1000003_25.pdf', 'ebok_T-K1-1000003-25.pdf']):
        rec = invoice_store._to_record(_kor(12, 2024, prev_dep=1.0, dep_prev=2.0, amount=3.0), name, False,
                                       pdf_path=None)
        rec['parsed_at'] = f'2026-10-19T07:0{i}:00+00:00'
        doc['invoices'][f'2024-12~kor~17900000{i}'] = rec
    invoice_store._save_document(doc, store_path)

    result = invoice_store.dedupe_corrections(store_path)
    kors = [k for k in invoice_store.load(store_path) if '~kor~' in k]
    assert kors == ['2024-12~kor~T_K1_1000003_25']   # najnowszy parsed_at, klucz kanoniczny
    assert len(result['removed']) == 2
    assert store_path.with_suffix('.json.pre-dedupe-v2').exists()
    assert '2024-12' in invoice_store.load(store_path)             # faktura nietknięta

    again = invoice_store.dedupe_corrections(store_path)
    assert again['removed'] == [] and again['skipped'] is True


def test_dedupe_corrections_keeps_numbered_record_over_numberless_copy(store_path):
    invoice_store.upsert(_data(year=2024, month=12), filename='fv.pdf', path=store_path)
    invoice_store.upsert(_kor(12, 2024, number='T/K1/1000004/25', dep_prev=2.0), filename='T_K1_1000004_25.pdf',
                         path=store_path)
    doc = invoice_store._load_document(store_path)
    doc['invoices']['2024-12~kor~179000009'] = invoice_store._to_record(
        _kor(12, 2024, dep_prev=2.0), 'ebok_T-K1-1000004-25.pdf', False)
    invoice_store._save_document(doc, store_path)
    invoice_store.dedupe_corrections(store_path)
    assert [k for k in invoice_store.load(store_path) if '~kor~' in k] == ['2024-12~kor~T/K1/1000004/25']


def test_dedupe_corrections_does_not_merge_generic_filenames(store_path):
    invoice_store.upsert(_data(year=2024, month=5), filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    doc['invoices']['2024-05~kor~1790000001'] = invoice_store._to_record(
        _kor(5, 2024, prev_dep=1.0, dep_prev=2.0, amount=3.0), 'scan.pdf', False)
    doc['invoices']['2024-05~kor~1790000002'] = invoice_store._to_record(
        _kor(5, 2024, prev_dep=5.0, dep_prev=6.0, amount=7.0), 'scan.pdf', False)
    invoice_store._save_document(doc, store_path)
    assert invoice_store.dedupe_corrections(store_path)['removed'] == []
    assert len([k for k in invoice_store.load(store_path) if '~kor~' in k]) == 2


def test_dedupe_corrections_does_not_merge_when_values_differ(store_path):
    invoice_store.upsert(_data(year=2024, month=5), filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    doc['invoices']['2024-05~kor~1790000001'] = invoice_store._to_record(
        _kor(5, 2024, prev_dep=1.0, dep_prev=2.0, amount=3.0), 'T_K1_1000009_24.pdf', False)
    doc['invoices']['2024-05~kor~1790000002'] = invoice_store._to_record(
        _kor(5, 2024, prev_dep=1.0, dep_prev=2.5, amount=3.5), 'ebok_T-K1-1000009-24.pdf', False)
    invoice_store._save_document(doc, store_path)
    assert invoice_store.dedupe_corrections(store_path)['removed'] == []


def test_dedupe_corrections_moves_pdf_with_rekeyed_record_and_removes_dupe_pdf(store_path):
    invoice_store.upsert(_data(year=2024, month=5), filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    for key, name, parsed in (('2024-05~kor~1790000001', 'T_K1_1000009_24.pdf', '2026-06-01T00:00:00+00:00'),
                              ('2024-05~kor~1790000002', 'ebok_T-K1-1000009-24.pdf', '2026-10-19T07:00:00+00:00')):
        pdf = invoice_store.save_pdf(key, f'pdf-{key}'.encode(), store_path)
        rec = invoice_store._to_record(_kor(5, 2024, prev_dep=1.0, dep_prev=2.0, amount=3.0), name, False,
                                       pdf_path=pdf)
        rec['parsed_at'] = parsed
        doc['invoices'][key] = rec
    invoice_store._save_document(doc, store_path)

    invoice_store.dedupe_corrections(store_path)
    kors = {k: v for k, v in invoice_store.load(store_path).items() if '~kor~' in k}
    assert list(kors) == ['2024-05~kor~T_K1_1000009_24']
    new_pdf = Path(kors['2024-05~kor~T_K1_1000009_24']['pdf_path'])
    assert new_pdf.read_bytes() == b'pdf-2024-05~kor~1790000002'
    assert not invoice_store.pdf_path_for('2024-05~kor~1790000001', store_path).exists()
    # ponowny import tego samego dokumentu nadpisuje kanoniczny klucz zamiast dokładać kopię
    invoice_store.upsert(_kor(5, 2024, prev_dep=1.0, dep_prev=2.0, amount=3.0),
                         filename='ebok_T-K1-1000009-24.pdf', path=store_path)
    assert len([k for k in invoice_store.load(store_path) if '~kor~' in k]) == 1


def test_numberless_korekta_with_generic_filename_keeps_timestamp_key(store_path):
    k = invoice_store.upsert(_kor(), filename='scan.pdf', path=store_path)
    assert k.split('~kor~')[1].isdigit()


def test_effective_by_month_ignores_chain_when_deposit_missing(store_path):
    base = _data(year=2024, month=7)
    invoice_store.upsert(base, filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    a = invoice_store._to_record(_kor(7, 2024, prev_dep=1.0, dep_prev=2.0, amount=10.0), 'T_K1_1000011_24.pdf', False)
    b = invoice_store._to_record(_kor(7, 2024, prev_dep=2.0, dep_prev=None, amount=20.0), 'T_K1_1000012_24.pdf', False)
    doc['invoices']['2024-07~kor~1790000001'] = a
    doc['invoices']['2024-07~kor~1790000002'] = b
    invoice_store._save_document(doc, store_path)
    eff = invoice_store.effective_by_month(invoice_store.load(store_path))
    assert eff['2024-07']['amount_due_pln'] == pytest.approx(20.0)   # dawna reguła: ostatni klucz


# ── migracja v2: None w jednej kopii nie blokuje scalenia ───────────────────

def _put_copies(store_path, *records):
    invoice_store.upsert(_data(year=2023, month=11), filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    for key, name, parsed, extra in records:
        d = _kor(11, 2023, prev_dep=48.0, dep_prev=52.0, amount=1005.0)
        rec = invoice_store._to_record(d, name, False)
        rec['parsed_at'] = parsed
        rec.update(extra)
        doc['invoices'][key] = rec
    doc['migrations'] = ['dedupe_corrections_v1']
    invoice_store._save_document(doc, store_path)


def test_dedupe_v2_merges_copy_with_missing_fields_and_fills_gaps(store_path):
    _put_copies(store_path,
                ('2023-11~kor~1781680428', 'T_K1_1000002_24.pdf', '2026-06-01T00:00:00+00:00',
                 {'energy_sale_gross_pln': 7.0, 'correction_delta_pln': None}),
                ('2023-11~kor~T_K1_1000002_24', 'ebok_T-K1-1000002-24.pdf', '2026-10-19T07:00:00+00:00',
                 {'energy_sale_gross_pln': None, 'correction_delta_pln': -1.95}))

    result = invoice_store.dedupe_corrections(store_path)

    kors = {k: v for k, v in invoice_store.load(store_path).items() if '~kor~' in k}
    assert result['removed'] == ['2023-11~kor~1781680428']
    assert list(kors) == ['2023-11~kor~T_K1_1000002_24']
    rec = kors['2023-11~kor~T_K1_1000002_24']
    assert rec['energy_sale_gross_pln'] == pytest.approx(7.0)      # luka uzupełniona z usuwanej kopii
    assert rec['correction_delta_pln'] == pytest.approx(-1.95)     # wartość docelowa nie nadpisana


def test_dedupe_v2_does_not_merge_when_both_values_present_and_different(store_path):
    _put_copies(store_path,
                ('2023-11~kor~1781680428', 'T_K1_1000002_24.pdf', '2026-06-01T00:00:00+00:00',
                 {'energy_sale_gross_pln': 7.0}),
                ('2023-11~kor~T_K1_1000002_24', 'ebok_T-K1-1000002-24.pdf', '2026-10-19T07:00:00+00:00',
                 {'energy_sale_gross_pln': 8.0}))
    assert invoice_store.dedupe_corrections(store_path)['removed'] == []


def test_dedupe_runs_again_after_v1_marker_only_and_sets_v2(store_path):
    _put_copies(store_path)
    assert invoice_store.dedupe_corrections(store_path)['skipped'] is False
    assert 'dedupe_corrections_v2' in invoice_store._load_document(store_path)['migrations']
    assert invoice_store.dedupe_corrections(store_path)['skipped'] is True


# ── migracja v2: scenariusze z code-review (utrata danych) ──────────────────

def _rec(name, parsed, *, number=None, pdf=None, store_path=None, key=None, **vals):
    d = _kor(11, 2023, number=number, prev_dep=vals.get('prev', 48.0), dep_prev=vals.get('dep', 52.0),
             amount=vals.get('amount', 1005.0))
    pdf_path = invoice_store.save_pdf(key, pdf, store_path) if pdf else None
    r = invoice_store._to_record(d, name, False, pdf_path=pdf_path)
    r['parsed_at'] = parsed
    return r


def _put(store_path, items):
    invoice_store.upsert(_data(year=2023, month=11), filename='fv.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    for key, rec in items:
        doc['invoices'][key] = rec
    invoice_store._save_document(doc, store_path)


def test_dedupe_v2_does_not_overwrite_v1_backup(store_path):
    store_path.with_suffix('.json.pre-dedupe').write_text('BACKUP-V1')
    _put(store_path, [
        ('2023-11~kor~1790000001', _rec('T_K1_1000002_24.pdf', '2026-06-01T00:00:00+00:00')),
        ('2023-11~kor~1790000002', _rec('ebok_T-K1-1000002-24.pdf', '2026-10-19T00:00:00+00:00'))])
    invoice_store.dedupe_corrections(store_path)
    assert store_path.with_suffix('.json.pre-dedupe').read_text() == 'BACKUP-V1'
    assert store_path.with_suffix('.json.pre-dedupe-v2').exists()


def test_dedupe_v2_keeps_pdf_of_removed_copy_when_kept_record_has_none(store_path):
    k_num, k_old = '2023-11~kor~T/K1/1000002/24', '2023-11~kor~1790000001'
    kept = _rec('ebok_T-K1-1000002-24.pdf', '2026-10-19T00:00:00+00:00', number='T/K1/1000002/24')
    old = _rec('T_K1_1000002_24.pdf', '2026-06-01T00:00:00+00:00', pdf=b'ORIGINAL', store_path=store_path, key=k_old)
    _put(store_path, [(k_num, kept), (k_old, old)])

    invoice_store.dedupe_corrections(store_path)

    rec = invoice_store.load(store_path)[k_num]
    assert Path(rec['pdf_path']).read_bytes() == b'ORIGINAL'
    assert k_old not in invoice_store.load(store_path)


def test_dedupe_v2_pdf_survives_when_canonical_key_is_one_of_the_copies(store_path):
    canonical = '2023-11~kor~T_K1_1000002_24'
    # zachowywany (nowszy, z PDF) ma klucz timestampowy; kopia o kluczu kanonicznym jest usuwana
    kept = _rec('ebok_T-K1-1000002-24.pdf', '2026-10-19T00:00:00+00:00', pdf=b'NEW', store_path=store_path,
                key='2023-11~kor~1790000009')
    dupe = _rec('T_K1_1000002_24.pdf', '2026-06-01T00:00:00+00:00', pdf=b'OLD', store_path=store_path, key=canonical)
    _put(store_path, [('2023-11~kor~1790000009', kept), (canonical, dupe)])

    invoice_store.dedupe_corrections(store_path)

    kors = {k: v for k, v in invoice_store.load(store_path).items() if '~kor~' in k}
    assert list(kors) == [canonical]
    assert Path(kors[canonical]['pdf_path']).read_bytes() == b'NEW'


def test_dedupe_v2_requires_mutual_consistency_and_enough_compared_fields(store_path):
    # „keep” ma tylko doc_type (za mało pól do porównania) → nie scala się z niczym
    sparse = invoice_store._to_record(_kor(11, 2023), 'ebok_T-K1-1000002-24.pdf', False)
    for f in ('amount_due_pln', 'deposit_previous_pln', 'deposit_used_pln', 'prev_deposit_previous_pln'):
        sparse[f] = None
    sparse['parsed_at'] = '2026-10-19T00:00:00+00:00'
    a = _rec('T_K1_1000002_24.pdf', '2026-06-01T00:00:00+00:00', amount=5.0)
    b = _rec('T_K1_1000002_24.pdf', '2026-06-02T00:00:00+00:00', amount=7.0)
    _put(store_path, [('2023-11~kor~1790000001', sparse), ('2023-11~kor~1790000002', a),
                      ('2023-11~kor~1790000003', b)])

    assert invoice_store.dedupe_corrections(store_path)['removed'] == []
    assert len([k for k in invoice_store.load(store_path) if '~kor~' in k]) == 3


def test_dedupe_v2_aborts_when_too_many_removals(store_path):
    items = []
    for i in range(25):                      # 25 grup po 2 kopie = 25 usunięć > limit
        for j in (1, 2):
            rec = _rec(f'T_K1_20000{i:02d}_24.pdf', f'2026-06-0{j}T00:00:00+00:00')
            items.append((f'2023-11~kor~17{i:02d}00000{j}', rec))
    _put(store_path, items)
    before = len(invoice_store.load(store_path))

    result = invoice_store.dedupe_corrections(store_path)

    assert result.get('aborted') is True and result['removed'] == []
    assert len(invoice_store.load(store_path)) == before
    assert 'dedupe_corrections_v2' not in invoice_store._load_document(store_path).get('migrations', [])


# ── promote_stub: rekord pod tym samym kluczem nie może zniknąć (bug restartu 2026-11-05) ──

def test_promote_stub_real_record_same_key_is_not_removed(store_path):
    """Rekord z needs_training pod prawdziwym kluczem 'YYYY-MM' jest re-parsowany w miejscu;
    po promocji nadal istnieje (wcześniej remove(stub_key) kasował świeży zapis)."""
    key = invoice_store.upsert(_data(year=2024, month=1), filename='ebok_T-K1-1-24.pdf', path=store_path)
    new_key = invoice_store.promote_stub(key, _data(year=2024, month=1), filename='ebok_T-K1-1-24.pdf',
                                         reconciled=True, path=store_path)
    assert new_key == key
    assert key in invoice_store.load(store_path)


def test_promote_stub_removes_stub_under_different_key(store_path):
    stub_key = invoice_store.upsert_stub('scan.pdf', 'raw', 'err', store_path)
    new_key = invoice_store.promote_stub(stub_key, _data(year=2025, month=3), filename='scan.pdf',
                                         reconciled=False, path=store_path)
    stored = invoice_store.load(store_path)
    assert new_key == '2025-03'
    assert new_key in stored
    assert stub_key not in stored


def test_promote_stub_same_key_keeps_raw_text_pdf_and_pre_reconcile(store_path):
    """Re-parse w miejscu nie gubi raw_text, PDF ani pierwszego snapshotu pre_reconcile."""
    data = _data(year=2024, month=1, warnings=['brak stawki'])
    key = invoice_store.upsert(data, filename='ebok_T-K1-1-24.pdf', raw_text='tekst źródłowy',
                               pre_reconcile={'orig': 1}, pdf_bytes=b'%PDF-orig', path=store_path)
    invoice_store.promote_stub(key, data, filename='ebok_T-K1-1-24.pdf', reconciled=True,
                               pre_reconcile={'orig': 2}, raw_text='tekst źródłowy', path=store_path)
    rec = invoice_store.load(store_path)[key]
    assert rec['raw_text'] == 'tekst źródłowy'
    assert rec['pre_reconcile'] == {'orig': 1}
    assert invoice_store.load_pdf(key, store_path) == b'%PDF-orig'
    assert rec['pdf_path']


# ── Dwie faktury rozliczeniowe w jednym miesiącu (zmiana taryfy) ────────────

def _part(num, period, imported, exported=0.0):
    d = _data(year=2026, month=11, imported=imported, exported=exported)
    d.invoice_number = num
    d.billing_period_raw = period
    return d


def test_second_billing_invoice_same_month_keeps_first(store_path):
    first = _part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0)
    second = _part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0, 40.0)
    invoice_store.upsert(first, 'ebok_T-K1-X-0021-26.pdf', pdf_bytes=b'%PDF-1', path=store_path)
    invoice_store.upsert(second, 'ebok_T-K1-X-0022-26.pdf', pdf_bytes=b'%PDF-2', path=store_path)
    stored = invoice_store.load(store_path)
    assert stored['2026-11']['invoice_number'] == 'T/K1/X/0022/26'
    parts = [k for k in stored if '~cz~' in k]
    assert len(parts) == 1 and parts[0].startswith('2026-11~cz~')
    assert stored[parts[0]]['invoice_number'] == 'T/K1/X/0021/26'
    assert invoice_store.load_pdf(parts[0], store_path) == b'%PDF-1'
    assert invoice_store.load_pdf('2026-11', store_path) == b'%PDF-2'
    from pv_roi_tracker.ebok_client import known_signatures
    ks = known_signatures(stored.values())
    assert any(s.endswith('0021_26') for s in ks)


def test_part_arriving_after_final_goes_to_cz_and_final_stays(store_path):
    first = _part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0)
    second = _part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0)
    invoice_store.upsert(second, 'ebok_T-K1-X-0022-26.pdf', path=store_path)
    invoice_store.upsert(first, 'ebok_T-K1-X-0021-26.pdf', path=store_path)
    stored = invoice_store.load(store_path)
    assert stored['2026-11']['invoice_number'] == 'T/K1/X/0022/26'
    cz = [v for k, v in stored.items() if '~cz~' in k]
    assert [v['invoice_number'] for v in cz] == ['T/K1/X/0021/26']


def test_same_number_reupload_is_idempotent(store_path):
    a = _part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0)
    b = _part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0)
    for d, f in ((a, 'ebok_T-K1-X-0021-26.pdf'), (b, 'ebok_T-K1-X-0022-26.pdf'),
                 (a, 'ebok_T-K1-X-0021-26.pdf'), (b, 'ebok_T-K1-X-0022-26.pdf')):
        invoice_store.upsert(d, f, path=store_path)
    stored = invoice_store.load(store_path)
    assert sorted(stored) == sorted(['2026-11'] + [k for k in stored if '~cz~' in k])
    assert len(stored) == 2


def test_filter_billing_excludes_parts_and_combined_kwh_sums(store_path):
    invoice_store.upsert(_part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0, 1.5), 'a.pdf', path=store_path)
    invoice_store.upsert(_part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0, 40.0), 'b.pdf', path=store_path)
    stored = invoice_store.load(store_path)
    assert list(invoice_store.filter_billing(stored)) == ['2026-11']
    tot = invoice_store.combined_kwh(stored, '2026-11')
    assert tot['imported_kwh'] == pytest.approx(328.0)
    assert tot['exported_kwh'] == pytest.approx(41.5)


def test_combined_kwh_single_invoice_unchanged(store_path):
    invoice_store.upsert(_data(year=2026, month=10, imported=338.0, exported=10.0), 'a.pdf', path=store_path)
    tot = invoice_store.combined_kwh(invoice_store.load(store_path), '2026-10')
    assert tot['imported_kwh'] == 338.0 and tot['exported_kwh'] == 10.0


def test_build_invoices_data_nests_part_and_diffs_against_sum(store_path):
    from types import SimpleNamespace
    from pv_roi_tracker import web
    invoice_store.upsert(_part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0, 1.5), 'a.pdf',
                         pdf_bytes=b'%PDF-1', path=store_path)
    invoice_store.upsert(_part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0, 40.0), 'b.pdf', path=store_path)
    rec = SimpleNamespace(year=2026, month=11, purchased_kwh=328.0, exported_kwh=41.5)
    rows = web._build_invoices_data([rec], invoice_store.load(store_path))
    assert [r['key'] for r in rows] == ['2026-11']          # część nie jest osobnym wierszem
    row = rows[0]
    assert row['invoice_number'] == 'T/K1/X/0022/26'
    assert [p['invoice_number'] for p in row['parts']] == ['T/K1/X/0021/26']
    assert row['parts'][0]['key'].startswith('2026-11~cz~') and row['parts'][0]['has_pdf']
    assert row['diff_imported_kwh'] == 0 and row['diff_exported_kwh'] == 0   # suma części, nie sama druga faktura


def test_build_invoices_data_single_invoice_has_no_parts(store_path):
    from pv_roi_tracker import web
    invoice_store.upsert(_data(year=2026, month=10), 'a.pdf', path=store_path)
    rows = web._build_invoices_data([], invoice_store.load(store_path))
    assert rows[0]['parts'] == []


def test_promote_part_after_main_removed_moves_part_and_pdf(store_path):
    invoice_store.upsert(_part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0), 'a.pdf',
                         pdf_bytes=b'%PDF-1', path=store_path)
    invoice_store.upsert(_part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0), 'b.pdf',
                         pdf_bytes=b'%PDF-2', path=store_path)
    invoice_store.remove('2026-11', store_path)
    src = invoice_store.promote_part('2026-11', store_path)
    stored = invoice_store.load(store_path)
    assert src and src.startswith('2026-11~cz~')
    assert not [k for k in stored if '~cz~' in k]
    assert stored['2026-11']['invoice_number'] == 'T/K1/X/0021/26'
    assert invoice_store.load_pdf('2026-11', store_path) == b'%PDF-1'
    assert invoice_store.load_pdf(src, store_path) is None


def test_promote_part_noop_when_main_exists_or_no_parts(store_path):
    invoice_store.upsert(_part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0), 'a.pdf', path=store_path)
    assert invoice_store.promote_part('2026-11', store_path) is None
    invoice_store.upsert(_part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0), 'b.pdf', path=store_path)
    assert invoice_store.promote_part('2026-11', store_path) is None


def test_demote_without_stored_pdf_does_not_share_pdf_with_part(store_path):
    invoice_store.upsert(_part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0), 'a.pdf', path=store_path)
    invoice_store.upsert(_part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0), 'b.pdf',
                         pdf_bytes=b'%PDF-2', path=store_path)
    stored = invoice_store.load(store_path)
    part = next(v for k, v in stored.items() if '~cz~' in k)
    assert not part.get('pdf_path')


def test_remove_part_key_deletes_pdf_and_keeps_main(store_path):
    invoice_store.upsert(_part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0), 'a.pdf',
                         pdf_bytes=b'%PDF-1', path=store_path)
    invoice_store.upsert(_part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0), 'b.pdf',
                         pdf_bytes=b'%PDF-2', path=store_path)
    pk = invoice_store.part_keys(invoice_store.load(store_path), '2026-11')[0]
    assert invoice_store.remove(pk, store_path)
    assert invoice_store.load_pdf(pk, store_path) is None
    assert invoice_store.load_pdf('2026-11', store_path) == b'%PDF-2'
    assert invoice_store.part_keys(invoice_store.load(store_path), '2026-11') == []


def test_mark_reconciled_clear_training_false_keeps_needs_training(store_path):
    invoice_store.upsert(_data(), 'a.pdf', path=store_path)
    doc = invoice_store._load_document(store_path)
    doc['invoices']['2025-10']['needs_training'] = True
    invoice_store._save_document(doc, store_path)
    invoice_store.mark_reconciled('2025-10', store_path, clear_training=False)
    rec = invoice_store.get('2025-10', store_path)
    assert rec['reconciled'] is True and rec['needs_training'] is True


def test_same_period_start_different_number_overwrites_instead_of_part(store_path):
    invoice_store.upsert(_part('T/K1/X/0030/26', '03.11.2026 - 30.11.2026', 300.0), 'a.pdf', path=store_path)
    invoice_store.upsert(_part('T/K1/X/0031/26', '03.11.2026 - 30.11.2026', 310.0), 'b.pdf', path=store_path)
    stored = invoice_store.load(store_path)
    assert not [k for k in stored if '~cz~' in k]
    assert stored['2026-11']['invoice_number'] == 'T/K1/X/0031/26'


def test_demote_removes_stale_base_pdf_when_new_invoice_has_no_pdf(store_path):
    invoice_store.upsert(_part('T/K1/X/0021/26', '01.11.2026 - 02.11.2026', 28.0), 'a.pdf',
                         pdf_bytes=b'%PDF-1', path=store_path)
    invoice_store.upsert(_part('T/K1/X/0022/26', '03.11.2026 - 30.11.2026', 300.0), 'b.pdf', path=store_path)
    assert invoice_store.load_pdf('2026-11', store_path) is None
    pk = invoice_store.part_keys(invoice_store.load(store_path), '2026-11')[0]
    assert invoice_store.load_pdf(pk, store_path) == b'%PDF-1'


# ── period_covers_month / billing_period_raw części (E5a) ─────────────────────

def test_period_covers_month():
    from pv_roi_tracker.invoice_store import period_covers_month as c
    assert c('01.11.2026 - 30.11.2026', 2026, 11) is True
    assert c('01.11.2026 - 02.11.2026', 2026, 11) is False
    assert c('03.11.2026 - 30.11.2026', 2026, 11) is True      # część końcowa; wcześniejsze łączy month_data
    assert c('02/07/2023 do 31/07/2023', 2023, 7) is True      # okres niekalendarzowy z prawdziwych danych
    assert c('27/06/2023 do 01/07/2023', 2023, 6) is True
    assert c(None, 2026, 11) is True
    assert c('brak dat', 2026, 11) is True


def test_period_covers_month_february_and_december():
    from pv_roi_tracker.invoice_store import period_covers_month as c
    assert c('01.02.2027 - 28.02.2027', 2027, 2) is True
    assert c('01.02.2028 - 28.02.2028', 2028, 2) is False     # rok przestępny: luty ma 29 dni
    assert c('01.02.2028 - 29.02.2028', 2028, 2) is True
    assert c('01.12.2026 - 30.12.2026', 2026, 12) is False
    assert c('19.12.2026 - 31.12.2026', 2026, 12) is True


def test_month_data_period_spans_parts(tmp_path):
    from pv_roi_tracker import invoice_store
    from pv_roi_tracker.invoice_store import month_data
    stored = {
        '2026-11': {'year': 2026, 'month': 11, 'invoice_number': 'B', 'imported_kwh': 10.0,
                    'billing_period_raw': '03.11.2026 - 30.11.2026'},
        '2026-11~cz~A': {'year': 2026, 'month': 11, 'invoice_number': 'A', 'imported_kwh': 28.0,
                         'billing_period_raw': '01.11.2026 - 02.11.2026'},
    }
    d = month_data(stored, '2026-11')
    assert d.billing_period_raw == '01.11.2026 - 30.11.2026'
    assert d.imported_kwh == pytest.approx(38.0)
    assert invoice_store.period_covers_month(d.billing_period_raw, 2026, 11)


def test_snapshot_and_merge_fields_include_zones():
    from pv_roi_tracker import historic_store, rebase
    for fields in (invoice_store._SNAPSHOT_FIELDS, historic_store._RECONCILE_FIELDS, rebase._MERGE_FIELDS):
        assert 'purchased_kwh_zones' in fields


# ── effective_by_month: settlements (miesiąc z kilkoma fakturami) ────────────

def _bill(number, period, used, previous=None, **extra) -> InvoiceData:
    from dataclasses import replace
    return replace(_data(2026, 11), invoice_number=number, billing_period_raw=period,
                   deposit_used_pln=used,
                   deposit_previous_pln=used if previous is None else previous, **extra)


def _corr(number, corrects, used) -> InvoiceData:
    from dataclasses import replace
    return replace(_data(2026, 11), doc_type='korekta', invoice_number=number,
                   corrects_number=corrects, deposit_used_pln=used)


def _three_bills(store_path):
    for data in (_bill('F/0001/26', '01.11.2026 - 02.11.2026', 12.34),
                 _bill('F/0002/26', '03.11.2026 - 18.11.2026', 101.11),
                 _bill('F/0003/26', '19.11.2026 - 30.11.2026', 150.00)):
        invoice_store.upsert(data, path=store_path)


def _eff_nov(store_path):
    return invoice_store.effective_by_month(invoice_store.load(store_path))['2026-11']


def test_settlements_list_all_bills_chronologically_with_total(store_path):
    _three_bills(store_path)
    nov = _eff_nov(store_path)
    assert [s['invoice_number'] for s in nov['settlements']] == ['F/0001/26', 'F/0002/26', 'F/0003/26']
    assert nov['settlements'][-1]['key'] == '2026-11'
    assert set(nov['settlements'][0]) == {
        'key', 'invoice_number', 'billing_period_raw', 'deposit_previous_pln', 'deposit_used_pln',
        'energy_sale_gross_pln', 'trade_fee_gross_pln', 'deposit_capped', 'imported_kwh'}
    assert nov['deposit_used_total_pln'] == pytest.approx(263.45)
    assert nov['deposit_used_pln'] == pytest.approx(150.00)     # pole główne bez zmian


def test_settlements_bill_without_date_goes_last(store_path):
    invoice_store.upsert(_bill('F/0001/26', None, 10.0), path=store_path)
    invoice_store.upsert(_bill('F/0002/26', '19.11.2026 - 30.11.2026', 20.0), path=store_path)
    assert [s['invoice_number'] for s in _eff_nov(store_path)['settlements']] == [
        'F/0002/26', 'F/0001/26']


def test_settlements_correction_applies_only_to_corrected_part(store_path):
    _three_bills(store_path)
    invoice_store.upsert(_corr('K/0001/26', 'F/0002/26', 100.0), path=store_path)
    nov = _eff_nov(store_path)
    assert [s['deposit_used_pln'] for s in nov['settlements']] == [12.34, 100.0, 150.00]
    assert nov['deposit_used_total_pln'] == pytest.approx(262.34)


def test_settlements_correction_chain_resolves_to_part(store_path):
    _three_bills(store_path)
    invoice_store.upsert(_corr('K/0001/26', 'F/0001/26', 12.0), path=store_path)
    invoice_store.upsert(_corr('K/0002/26', 'K/0001/26', 11.0), path=store_path)
    nov = _eff_nov(store_path)
    assert [s['deposit_used_pln'] for s in nov['settlements']] == [11.0, 101.11, 150.00]


def test_settlements_unmatched_correction_not_applied_in_multi_bill_month(store_path):
    _three_bills(store_path)
    invoice_store.upsert(_corr('K/0001/26', 'F/9999/26', 1.0), path=store_path)
    assert _eff_nov(store_path)['deposit_used_total_pln'] == pytest.approx(263.45)


def test_settlements_single_bill_month_keeps_current_correction_overlay(store_path):
    invoice_store.upsert(_bill('F/0003/26', '01.11.2026 - 30.11.2026', 150.00), path=store_path)
    invoice_store.upsert(_corr('K/0001/26', None, 150.0), path=store_path)
    nov = _eff_nov(store_path)
    assert nov['deposit_used_pln'] == pytest.approx(150.0)
    assert [s['deposit_used_pln'] for s in nov['settlements']] == [150.0]
    assert nov['deposit_used_total_pln'] == pytest.approx(150.0)


def test_settlements_total_none_when_no_bill_has_value(store_path):
    invoice_store.upsert(_data(), path=store_path)
    eff = invoice_store.effective_by_month(invoice_store.load(store_path))
    assert eff['2025-10']['deposit_used_total_pln'] is None
    assert len(eff['2025-10']['settlements']) == 1
