"""Eksport faktur Tauron do /share (invoice_feed) — dane neutralne, wyłącznie tmp_path."""
from __future__ import annotations

import json
from datetime import date

import pytest

from pv_roi_tracker import invoice_feed
from pv_roi_tracker.ebok_client import EbokDocument, EbokError, EbokLoginBlocked

SIG = 'T/K1/XX000000/0001/26'
SIG2 = 'T/K1/XX000000/0002/26'
SIG3 = 'T/K1/XX000000/0003/26'
PDF_NAME = 'T_K1_XX000000_0001_26.pdf'


def _doc(sig=SIG, gross=100.0, issued='05.10.2026', due=date(2026, 10, 19),
         paid=False, url='https://example.invalid/pdf'):
    return EbokDocument(signature=sig, doc_name='Faktura', issued_on=issued,
                        amount_gross_pln=gross, due_date=due, paid=paid, pdf_url=url)


def _rec(sig=SIG, due=None, used=None, **extra):
    return {'invoice_number': sig, 'doc_type': 'rozliczeniowa',
            'amount_due_pln': due, 'deposit_used_pln': used, **extra}


def _feed(tmp_path):
    return json.loads((tmp_path / 'feed' / 'faktury.json').read_text(encoding='utf-8'))


def _export(tmp_path, docs, records=(), state=None, **kw):
    return invoice_feed.export(docs, list(records), state or {}, tmp_path / 'feed', **kw)


def _only(tmp_path, docs, records=(), state=None, **kw):
    _export(tmp_path, docs, records, state, **kw)
    [item] = _feed(tmp_path)['faktury']
    return item


# ── snapshot listy dokumentów ──────────────────────────────────────────────

def test_documents_snapshot_roundtrip(tmp_path):
    path = tmp_path / 'docs.json'
    docs = [_doc(), _doc(SIG2, due=None, gross=None, paid=True)]
    invoice_feed.save_documents(docs, path)
    assert invoice_feed.load_documents(path) == docs


def test_load_documents_missing_or_broken_file_is_empty(tmp_path):
    path = tmp_path / 'docs.json'
    assert invoice_feed.load_documents(path) == []
    for broken in ('{nie json', '{"a": 1}', '[{"nieznane": 1}]'):
        path.write_text(broken)
        assert invoice_feed.load_documents(path) == []


def test_save_documents_empty_list_does_not_overwrite(tmp_path):
    path = tmp_path / 'docs.json'
    invoice_feed.save_documents([_doc()], path)
    invoice_feed.save_documents([], path)
    assert invoice_feed.load_documents(path) == [_doc()]


# ── pozycje feedu ──────────────────────────────────────────────────────────

def test_item_fields_and_file_header(tmp_path):
    item = _only(tmp_path, [_doc()], [_rec(billing_period_raw='01.09.2026 - 30.09.2026')])
    assert item == {'numer': SIG, 'data_wystawienia': '2026-10-05', 'termin_platnosci': '2026-10-19',
                    'kwota': 100.0, 'do_zaplaty': 100.0, 'status': 'nieoplacona',
                    'okres_od': '2026-09-01', 'okres_do': '2026-09-30'}
    feed = _feed(tmp_path)
    assert feed['zrodlo'] == 'tauron' and feed['wygenerowano']
    assert [p.name for p in (tmp_path / 'feed').iterdir()] == ['faktury.json']


def test_period_slash_format_and_bad_dates(tmp_path):
    item = _only(tmp_path, [_doc(issued='zła data', due=None)],
                 [_rec(billing_period_raw='01/09/2026 do 30/09/2026')])
    assert (item['okres_od'], item['okres_do']) == ('2026-09-01', '2026-09-30')
    assert item['data_wystawienia'] is None and item['termin_platnosci'] is None
    item = _only(tmp_path, [_doc()], [_rec(billing_period_raw='99.99.2026 - 30.09.2026')])
    assert 'okres_od' not in item and 'okres_do' not in item


def test_amount_after_deposit_single_record(tmp_path):
    item = _only(tmp_path, [_doc(gross=100.0)], [_rec(due=60.0, used=40.0)])
    assert (item['kwota'], item['brutto'], item['do_zaplaty']) == (60.0, 100.0, 60.0)


def test_amount_after_deposit_sum_of_records(tmp_path):
    item = _only(tmp_path, [_doc(gross=100.0)],
                 [_rec(due=20.1, used=29.9), _rec(due=30.2, used=19.8)])
    assert (item['kwota'], item['brutto']) == (50.3, 100.0)


def test_amount_mismatch_falls_back_to_gross(tmp_path):
    item = _only(tmp_path, [_doc(gross=100.0)], [_rec(due=60.0, used=10.0)])
    assert item['kwota'] == 100.0 and 'brutto' not in item


def test_record_matched_by_filename_signature(tmp_path):
    rec = _rec(sig=None, due=60.0, used=40.0, filename='ebok_T-K1-XX000000-0001-26.pdf')
    assert _only(tmp_path, [_doc()], [rec])['kwota'] == 60.0


@pytest.mark.parametrize('gross', [-25.5, 0.0])
def test_negative_and_zero_have_nothing_to_pay(tmp_path, gross):
    item = _only(tmp_path, [_doc(gross=gross)], [_rec(due=gross, used=0.0)])
    assert (item['kwota'], item['do_zaplaty'], item['status']) == (gross, 0, 'oplacona')


@pytest.mark.parametrize('paid, state', [(True, {}), (False, {SIG: {'paid': True}})])
def test_paid_from_document_or_payment_state(tmp_path, paid, state):
    item = _only(tmp_path, [_doc(paid=paid)], state=state)
    assert (item['do_zaplaty'], item['status']) == (0, 'oplacona')


def test_document_without_amount_is_skipped_and_sorted_newest_first(tmp_path):
    counts = _export(tmp_path, [_doc(issued='01.01.2026'), _doc(SIG2, gross=None),
                                _doc(SIG3, issued='01.03.2026')])
    assert counts['invoices'] == 2
    assert [i['numer'] for i in _feed(tmp_path)['faktury']] == [SIG3, SIG]


def test_empty_documents_write_nothing(tmp_path):
    _export(tmp_path, [_doc()])
    before = (tmp_path / 'feed' / 'faktury.json').read_bytes()
    counts = _export(tmp_path, [])
    assert counts['invoices'] == 0
    assert (tmp_path / 'feed' / 'faktury.json').read_bytes() == before


# ── PDF ────────────────────────────────────────────────────────────────────

def test_pdf_copied_from_record(tmp_path):
    src = tmp_path / 'src.pdf'
    src.write_bytes(b'%PDF record')

    def fetch(doc):
        raise AssertionError('nie powinno pobierać')

    counts = _export(tmp_path, [_doc()], [_rec(pdf_path=str(src))], fetch_pdf=fetch)
    assert counts['pdf_copied'] == 1 and counts['pdf_downloaded'] == 0
    assert (tmp_path / 'feed' / PDF_NAME).read_bytes() == b'%PDF record'
    assert _feed(tmp_path)['faktury'][0]['pdf'] == PDF_NAME


def test_pdf_downloaded_once(tmp_path):
    calls = []

    def fetch(doc):
        calls.append(doc.signature)
        return b'%PDF fetched'

    assert _export(tmp_path, [_doc()], fetch_pdf=fetch)['pdf_downloaded'] == 1
    assert _export(tmp_path, [_doc()], fetch_pdf=fetch)['pdf_downloaded'] == 0
    assert calls == [SIG]
    assert (tmp_path / 'feed' / PDF_NAME).read_bytes() == b'%PDF fetched'
    assert _feed(tmp_path)['faktury'][0]['pdf'] == PDF_NAME


def test_empty_pdf_in_feed_is_fetched_again(tmp_path):
    (tmp_path / 'feed').mkdir()
    (tmp_path / 'feed' / PDF_NAME).write_bytes(b'')
    assert _export(tmp_path, [_doc()], fetch_pdf=lambda d: b'%PDF x')['pdf_downloaded'] == 1


def test_no_pdf_source_means_no_pdf_key(tmp_path):
    item = _only(tmp_path, [_doc(url=None)], fetch_pdf=lambda d: b'%PDF x')
    assert 'pdf' not in item


def test_max_downloads_leaves_rest_pending(tmp_path):
    counts = _export(tmp_path, [_doc(), _doc(SIG2), _doc(SIG3)],
                     fetch_pdf=lambda d: b'%PDF x', max_downloads=2)
    assert (counts['pdf_downloaded'], counts['pdf_pending']) == (2, 1)


def test_one_pdf_error_does_not_stop_and_url_is_not_logged(tmp_path, caplog):
    def fetch(doc):
        if doc.signature == SIG:
            raise EbokError(f'błąd {doc.pdf_url}')
        return b'%PDF x'

    counts = _export(tmp_path, [_doc(), _doc(SIG2)], fetch_pdf=fetch)
    assert (counts['pdf_failed'], counts['pdf_downloaded'], counts['invoices']) == (1, 1, 2)
    assert SIG in caplog.text and 'example.invalid' not in caplog.text


def test_login_blocked_propagates(tmp_path):
    def fetch(doc):
        raise EbokLoginBlocked('x')

    with pytest.raises(EbokLoginBlocked):
        _export(tmp_path, [_doc()], fetch_pdf=fetch)


# ── spięcie w main ─────────────────────────────────────────────────────────

def _patch_main(monkeypatch, tmp_path):
    from pv_roi_tracker import main as m
    jobs = []
    monkeypatch.setattr(m, 'EBOK_DOCUMENTS_PATH', tmp_path / 'docs.json')
    monkeypatch.setattr(m, 'INVOICE_FEED_DIR', tmp_path / 'feed')
    monkeypatch.setattr(m, 'INVOICE_PATH', tmp_path / 'invoices.json')
    monkeypatch.setattr(m, 'EBOK_PAYMENT_STATE_PATH', tmp_path / 'state.json')
    monkeypatch.setattr(m, '_record_job', lambda name, ok, detail='': jobs.append((name, ok)))
    return m, jobs


def test_main_export_uses_snapshot_when_called_without_documents(monkeypatch, tmp_path):
    m, jobs = _patch_main(monkeypatch, tmp_path)
    m._export_invoice_feed()
    assert jobs == [] and not (tmp_path / 'feed').exists()

    class Client:
        def download_pdf_any_mode(self, url):
            return b'%PDF x'

    m._export_invoice_feed([_doc()], Client())
    m._export_invoice_feed()
    assert jobs == [('invoice_feed', True), ('invoice_feed', True)]
    assert _feed(tmp_path)['faktury'][0]['pdf'] == PDF_NAME


def test_main_export_records_failure_but_propagates_login_block(monkeypatch, tmp_path):
    m, jobs = _patch_main(monkeypatch, tmp_path)

    class Client:
        def download_pdf_any_mode(self, url):
            raise EbokLoginBlocked('x')

    with pytest.raises(EbokLoginBlocked):
        m._export_invoice_feed([_doc()], Client())
    blocker = tmp_path / 'blocker'
    blocker.write_text('plik zamiast katalogu')
    monkeypatch.setattr(m, 'INVOICE_FEED_DIR', blocker)
    m._export_invoice_feed([_doc()])
    assert jobs == [('invoice_feed', False)]
