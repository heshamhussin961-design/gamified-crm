"""Exercise the refresh timer and DARI receipts without contacting production or providers."""
from datetime import datetime, timezone
import json
from types import SimpleNamespace

import pytest

from tools.server_sources import run


def test_failed_source_is_reported_after_other_sources_finish(monkeypatch, tmp_path):
    monkeypatch.setattr(run, 'ROOT', tmp_path)
    monkeypatch.setattr(run, 'STATE', tmp_path)
    monkeypatch.setattr(run, 'now', lambda: datetime(2026, 12, 23, 5, tzinfo=timezone.utc))
    monkeypatch.setattr(run.shutil, 'disk_usage', lambda _: SimpleNamespace(free=20 * 1024**3))
    monkeypatch.setattr(run, 'command', lambda *a, **k: None)
    published = []
    monkeypatch.setattr(run, 'publish', lambda state: published.append(run.public_state(state)))
    attempted = []

    def refresh(source, record, logs):
        attempted.append(source)
        if source == 'dari':
            raise RuntimeError('dari_counter_missing')
        record['receipt'] = {'imported': 20}

    monkeypatch.setattr(run, 'refresh', refresh)
    previous = '2026-12-18T05:02:43+00:00'
    path = tmp_path / 'state.json'
    run.save(path, {'dari': {'last_success': previous}, 'dxbinteract': {'enabled': False}})
    assert run.run_cycle() == 1
    assert attempted == ['dari', 'reelly']
    state = json.loads(path.read_text())
    assert state['dari']['last_success'] == previous
    assert state['dari']['status'] == 'needs_attention'
    assert published[-1]['sources']['dari']['reason'] == 'dari_counter_missing'
    assert state['reelly']['status'] == 'completed'
    assert state['reelly']['receipt']['imported'] == 20
    assert 'capture' not in state['reelly']
    assert run.run_cycle() == 0
    assert attempted == ['dari', 'reelly']


def test_force_does_not_reenable_a_disabled_source(monkeypatch, tmp_path):
    monkeypatch.setattr(run, 'STATE', tmp_path)
    monkeypatch.setattr(run, 'publish', lambda _: pytest.fail('Disabled source was started'))
    state = {'dxbinteract': {'enabled': False, 'reason': 'source_access_warning'}}
    path = tmp_path / 'state.json'
    run.save(path, state)
    assert run.run_cycle('dxbinteract', force=True) == 0
    assert json.loads(path.read_text()) == state


def test_browser_deadline_is_not_a_missing_export_or_a_generic_worker_failure():
    assert run.failure_reason('playwright._impl._errors.TimeoutError: Locator.wait_for: Timeout 60000ms exceeded.') == 'step_timeout'
    assert run.failure_reason('common.SourceUnavailable: dari_export_timeout') == 'dari_export_timeout'


@pytest.mark.parametrize('label', [
    '25 out of 130,469', '25  OUT\nOF  130469', '1–25 of 130,469',
    'Showing 1 to 25 of 130\u202f469 entries', '١ إلى ٢٥ من أصل ١٣٠٬٤٦٩',
    '25 out of \u200e130,469\n25 out of 130,469', '1 to 25 of 130 469 entries',
])
def test_sales_counter_uses_total_not_the_page_size(label):
    from tools.server_sources.market import dari_total
    assert dari_total(label) == 130469


@pytest.mark.parametrize('label', [
    'Page 1 of 20', '2026-12-25', 'AED 130,469', '0 out of 0',
    '25 out of 13,04', '25 out of 130.5', '75 out of 25',
    '25 out of 130,469\n25 out of 150,000', '25 out of 130 46',
])
def test_unverified_counts_do_not_authorize_an_export(label):
    from tools.server_sources.market import dari_total
    assert dari_total(label) is None


class SalesPage:
    url = 'https://www.dari.ae/adrec/MarketDetails.html'

    def __init__(self, status, texts):
        self.status = status
        self.texts = iter(texts)
        self.visits = self.closes = self.waits = 0

    def goto(self, url, **kwargs):
        assert url == self.url
        self.visits += 1
        return SimpleNamespace(status=self.status)

    def locator(self, selector):
        assert selector == 'body'
        return self

    def inner_text(self, **kwargs):
        return next(self.texts)

    def wait_for_timeout(self, ms):
        self.waits += 1

    def close(self):
        self.closes += 1


@pytest.mark.parametrize(('status', 'texts', 'reason'), [
    (403, [], 'source_access_warning'),
    (429, [], 'source_access_warning'),
    (200, ['Loading', 'Access denied'], 'source_access_warning'),
    (200, ['Our site is temporarily unavailable. Please check back soon!'], 'dari_source_unavailable'),
    (200, ['Recent sales'] * 61, 'dari_counter_missing'),
])
def test_dari_stops_before_download_and_releases_only_its_tab(tmp_path, status, texts, reason):
    from tools.server_sources import market
    page = SalesPage(status, texts)
    browser = SimpleNamespace(contexts=[SimpleNamespace(new_page=lambda: page)])
    with pytest.raises(market.SourceUnavailable, match=reason):
        market.collect_dari(browser, tmp_path)
    assert page.visits == page.closes == 1
    assert not (tmp_path / 'manifest.json').exists()
    assert run.failure_reason('common.SourceUnavailable: ' + reason) == reason


@pytest.mark.parametrize(('outcome', 'rows', 'reason'), [
    ('completed', [14, 14, 14], None),
    ('completed', [14, 14], 'dari_export_count_mismatch'),
    ('completed', [14, 14, 13], 'dari_export_count_mismatch'),
    ('canceled', [], 'dari_export_failed'),
    ('inProgress', [], 'dari_export_timeout'),
])
def test_official_download_requires_every_row_and_releases_browser(
    tmp_path, outcome, rows, reason,
):
    from tools.server_sources import market
    events = {}
    behavior = []

    def click():
        guid = '00000000-0000-0000-0000-000000000023'
        if outcome == 'completed':
            (tmp_path / guid).write_text(''.join(','.join(['a'] * n) + '\n' for n in rows))
        events['Browser.downloadWillBegin']({'guid': guid})
        events['Browser.downloadProgress']({'guid': guid, 'state': outcome})

    class ExportPage(SalesPage):
        def locator(self, selector):
            if selector == 'body':
                return self
            if selector == 'select:visible':
                return SimpleNamespace(evaluate_all=lambda _: [])
            if selector in ('#filterFromDate', '#filterToDate'):
                return SimpleNamespace(input_value=lambda: '')
            assert selector == '#exportTableBtn'
            return SimpleNamespace(click=click)

    page = ExportPage(200, ['Loading', '1–2 of 2', '1–2 of 2'])
    cdp = SimpleNamespace(on=events.__setitem__,
                          send=lambda _, params: behavior.append(params['behavior']),
                          detach=lambda: behavior.append('detached'))
    browser = SimpleNamespace(contexts=[SimpleNamespace(new_page=lambda: page)],
                              new_browser_cdp_session=lambda: cdp)
    if reason:
        with pytest.raises(market.SourceUnavailable, match=reason):
            market.collect_dari(browser, tmp_path)
        assert not (tmp_path / 'dari-visible.json').exists()
    else:
        receipt = market.collect_dari(browser, tmp_path)
        assert receipt['source_total'] == 2
        assert receipt['sha256'] == market.digest(tmp_path / 'recent_sales.csv')
        assert receipt['coverage'] == 'full_export'
    assert page.closes == 1
    assert behavior == ['allowAndName', 'default', 'detached']


@pytest.mark.parametrize(('failure', 'expected_apply'), [
    ('partial', False), ('wrong_source', False), ('preview', False),
    ('apply', True), ('missing', True), (None, True),
])
def test_resumed_market_capture_requires_verified_import_before_success(
    tmp_path, monkeypatch, failure, expected_apply,
):
    monkeypatch.setattr(run, 'ROOT', tmp_path)
    folder = tmp_path / 'captures/dari-20261223T050000Z'
    folder.mkdir(parents=True)
    source = {'source': 'dari', 'sha256': 'c' * 64, 'file': 'recent_sales.csv',
              'captured_at': '2026-12-23T05:00:00+00:00', 'coverage': 'full_export', 'source_total': 3}
    if failure == 'partial':
        source['coverage'] = 'visible_sample'
    if failure == 'wrong_source':
        source['source'] = 'dxbinteract'
    (folder / 'manifest.json').write_text(json.dumps({'sources': [source]}))
    record = {'capture': str(folder), 'receipt': {'source_total': 2}}
    steps = []
    monkeypatch.setattr(run, 'copy_into_app', lambda _: '/tmp/test')
    monkeypatch.setattr(run, 'remove_app_copy', lambda _: None)

    def import_command(args, log, timeout):
        assert 'tools/refresh_market_data.py' in args
        apply = '--apply' in args
        steps.append('apply' if apply else 'preview')
        item = dict(source, rows=3)
        if failure == 'preview' and not apply:
            item['rows'] = 1
        if apply:
            item['import'] = {'snapshot_id': 'existing', 'created': False,
                              'rows': 1 if failure == 'apply' else 3}
        result = {'status': 'completed' if apply else 'preview', 'sources': [item]}
        log.write_text('{}' if failure == 'missing' and apply else json.dumps(result))

    monkeypatch.setattr(run, 'command', import_command)
    if failure:
        with pytest.raises(RuntimeError, match='market_import_unverified'):
            run.refresh('dari', record, tmp_path)
        assert record['receipt'] == {'source_total': 2}
    else:
        run.refresh('dari', record, tmp_path)
        assert record['receipt']['rows'] == 3
        assert record['receipt']['created'] is False
        assert record['receipt']['captured_at'] == source['captured_at']
    assert ('apply' in steps) == expected_apply
