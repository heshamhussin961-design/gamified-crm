"""A failed or incomplete release must leave the currently served UI intact."""
from pathlib import Path
import importlib.util
import pytest

spec = importlib.util.spec_from_file_location('publish_ui', Path(__file__).parents[1] / 'deploy/server/publish_ui.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def fixture(tmp_path):
    source, live = tmp_path / 'new', tmp_path / 'live'
    (source / 'assets').mkdir(parents=True)
    live.mkdir()
    (live / 'index.html').write_text('old index')
    (live / 'old-hash.js').write_text('old open-tab asset')
    (source / 'index.html').write_text('<title>الصائب CRM</title><script src="/app/assets/new.js"></script>', encoding='utf-8')
    (source / 'assets/new.js').write_text('new code')
    (source / 'logo.png').write_bytes(b'company logo')
    return source, live


def test_complete_release_preserves_open_tabs_and_records_revision(tmp_path):
    source, live = fixture(tmp_path)
    receipt = module.publish(source, live, 'a' * 40)
    assert (live / 'index.html').read_bytes() == (source / 'index.html').read_bytes()
    assert (live / 'assets/new.js').read_text() == 'new code'
    assert (live / 'old-hash.js').exists()
    assert receipt['commit'] == 'a' * 40
    assert len(list((live / '.release-backups').glob('*.html'))) == 1


def test_missing_entry_file_does_not_publish(tmp_path):
    source, live = fixture(tmp_path)
    (source / 'assets/new.js').unlink()
    with pytest.raises(ValueError, match='missing asset'):
        module.publish(source, live, 'a' * 40)
    assert (live / 'index.html').read_text() == 'old index'


def test_public_verification_failure_restores_old_index(tmp_path, monkeypatch):
    source, live = fixture(tmp_path)
    def fail(*args, **kwargs):
        raise TimeoutError('Public edge did not respond')
    monkeypatch.setattr(module.urllib.request, 'urlopen', fail)
    with pytest.raises(TimeoutError):
        module.publish(source, live, 'a' * 40, 'https://example.invalid/app/')
    assert (live / 'index.html').read_text() == 'old index'
    assert not (live / 'release.json').exists()
