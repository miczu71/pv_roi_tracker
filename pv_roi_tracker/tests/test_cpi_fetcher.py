"""Testy cpi_fetcher.py — sieć zamockowana, stan modułu izolowany przez monkeypatch."""
import json
from datetime import datetime, timezone
from urllib.error import URLError

import pytest

from pv_roi_tracker import cpi_fetcher as cpi

_NAME = 'miesieczne_wskazniki_cen_towarow_i_uslug_konsumpcyjnych_od_1982_roku'
_DIR = '/download/gfx/portalinformacyjny/pl/defaultstronaopisowa/4741/1/1/'
_LINK = f'{_DIR}{_NAME}__3.csv'
_FOUND = f'https://stat.gov.pl{_LINK}'
_NEW_LINK = f'{_DIR}{_NAME}__7.csv'
_PAGE = f'<a href="{_DIR}{_NAME}__3.xlsx">XLSX</a> <a href="{_LINK}">CSV</a>'


def _csv(*months):
    return ''.join(f'x;y;Poprzedni miesiąc = 100;{y};{m};100,5\n' for y, m in months).encode('cp1250')


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(cpi, '_index', {})
    monkeypatch.setattr(cpi, '_CACHE_PATH', tmp_path / 'cpi_history.json')


def _net(monkeypatch, responses):
    """responses: {url: bytes | Exception}; zwraca listę odwiedzonych adresów."""
    seen = []

    class _Resp:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return self.body

    def _urlopen(req, timeout=None):
        seen.append(req.full_url)
        body = responses.get(req.full_url, URLError('404'))
        if isinstance(body, Exception):
            raise body
        return _Resp(body)

    monkeypatch.setattr('urllib.request.urlopen', _urlopen)
    return seen


# ── link do CSV ──────────────────────────────────────────────────────────────

def test_find_csv_url_picks_csv_not_xlsx():
    assert cpi._find_csv_url(_PAGE) == _FOUND
    assert cpi._find_csv_url(f'<a href="{_FOUND}">CSV</a>') == _FOUND


@pytest.mark.parametrize('href', [
    f'https://example.com{_LINK}',
    f'//example.com{_LINK}',
    f'https://stat.gov.pl@example.com{_LINK}',
])
def test_find_csv_url_rejects_foreign_host(href):
    assert cpi._find_csv_url(f'<a href="{href}">CSV</a>') is None


def test_fetch_uses_link_from_page(monkeypatch):
    url = f'https://stat.gov.pl{_NEW_LINK}'
    seen = _net(monkeypatch, {cpi._CPI_PAGE_URL: f'<a href="{_NEW_LINK}">CSV</a>'.encode(),
                              url: _csv((2026, 1))})
    assert cpi._fetch_mom() == {'2026-01': 100.5}
    assert seen == [cpi._CPI_PAGE_URL, url]


@pytest.mark.parametrize('page', [b'<html>nic</html>', URLError('500')])
def test_fetch_falls_back_without_link_or_page(monkeypatch, page):
    _net(monkeypatch, {cpi._CPI_PAGE_URL: page, cpi._CPI_CSV_URL: _csv((2026, 2))})
    assert cpi._fetch_mom() == {'2026-02': 100.5}


@pytest.mark.parametrize('broken', [b'', b'<html>blad</html>', URLError('404')])
def test_fetch_falls_back_when_found_file_is_bad(monkeypatch, broken):
    url = f'https://stat.gov.pl{_NEW_LINK}'
    _net(monkeypatch, {cpi._CPI_PAGE_URL: f'<a href="{_NEW_LINK}">CSV</a>'.encode(),
                       url: broken, cpi._CPI_CSV_URL: _csv((2026, 3))})
    assert cpi._fetch_mom() == {'2026-03': 100.5}


# ── cache i podmiana indeksu ─────────────────────────────────────────────────

def _bootstrap_started(monkeypatch, **extra):
    cpi._CACHE_PATH.write_text(json.dumps({
        'fetched_at': datetime.now(timezone.utc).isoformat(),
        'index': {'2025-12': 100.0, '2026-01': 100.5},
        **extra,
    }), encoding='utf-8')
    started = []

    class _Thread:
        def __init__(self, target=None, **kw):
            self.target = target

        def start(self):
            started.append(self.target)

    monkeypatch.setattr(cpi.threading, 'Thread', _Thread)
    cpi.bootstrap()
    return started


def test_bootstrap_old_schema_cache_loads_and_refetches(monkeypatch):
    assert len(_bootstrap_started(monkeypatch)) == 1
    assert '2026-01' in cpi._index


def test_bootstrap_fresh_schema2_cache_skips_refetch(monkeypatch):
    assert _bootstrap_started(monkeypatch, schema=2) == []


def test_refresh_saves_schema2(monkeypatch):
    monkeypatch.setattr(cpi, '_fetch_mom', lambda: {'2026-01': 100.5})
    cpi._do_refresh()
    assert json.loads(cpi._CACHE_PATH.read_text(encoding='utf-8'))['schema'] == 2


def test_refresh_keeps_longer_index(monkeypatch):
    old = {'2025-12': 100.0, '2026-01': 100.5, '2026-02': 101.0}
    monkeypatch.setattr(cpi, '_index', old)
    monkeypatch.setattr(cpi, '_fetch_mom', lambda: {'2026-01': 100.5})
    cpi._do_refresh()
    assert cpi._index == old
    assert not cpi._CACHE_PATH.exists()


def test_refresh_keeps_index_when_file_starts_later(monkeypatch):
    old = {'2022-08': 100.0, '2026-10': 120.0}
    monkeypatch.setattr(cpi, '_index', old)
    monkeypatch.setattr(cpi, '_fetch_mom', lambda: {'2026-11': 100.5})
    cpi._do_refresh()
    assert cpi._index == old
    assert not cpi._CACHE_PATH.exists()


# ── łańcuch i deflator ───────────────────────────────────────────────────────

def test_chain_index_compounds_monthly_changes():
    index = cpi._build_chain_index({'2026-01': 101.0, '2026-02': 102.0})
    assert index == pytest.approx({'2025-12': 100.0, '2026-01': 101.0, '2026-02': 103.02})


def test_deflator_extends_past_index_end_with_flat_rate(monkeypatch):
    monkeypatch.setattr(cpi, '_index', {'2026-01': 100.0, '2026-02': 102.0})
    assert cpi.get_deflator((2026, 1), (2027, 2), 0.05) == pytest.approx(1.02 * 1.05)


# ── szacunek za końcem danych ────────────────────────────────────────────────

def test_estimated_from(monkeypatch):
    assert cpi.estimated_from((2026, 12)) is None   # pusty indeks
    monkeypatch.setattr(cpi, '_index', {'2025-11': 100.0, '2025-12': 100.5})
    assert cpi.estimated_from((2026, 3)) is None    # luka 3 miesiące
    assert cpi.estimated_from((2026, 4)) == '2026-01'


def test_coverage_desc_marks_estimate(monkeypatch):
    assert cpi.coverage_desc((2026, 4)) == 'flat fallback'
    monkeypatch.setattr(cpi, '_index', {'2025-11': 100.0, '2025-12': 100.5})
    assert cpi.coverage_desc((2026, 3)) == 'GUS (2025-11..2025-12)'
    assert cpi.coverage_desc((2026, 4)) == 'GUS (2025-11..2025-12, szacunek od 2026-01)'
    assert cpi.coverage_desc() == 'GUS (2025-11..2025-12)'
