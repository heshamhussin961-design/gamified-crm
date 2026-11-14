"""A failed or incomplete release must leave the currently served UI intact."""
from pathlib import Path
import importlib.util
import pytest
import hashlib
import json
import os
import stat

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


@pytest.mark.skipif(os.name == 'nt', reason='POSIX nginx permission regression')
@pytest.mark.parametrize('fail_verification',[False,True])
def test_private_staging_and_umask_do_not_break_public_assets(tmp_path,monkeypatch,fail_verification):
    source,live=fixture(tmp_path)
    (source/'assets').chmod(0o700)
    (source/'assets/new.js').chmod(0o600)
    def fail(*args,**kwargs):raise TimeoutError('unreachable')
    monkeypatch.setattr(module.urllib.request,'urlopen',fail)
    mask=os.umask(0o077)
    try:
        if fail_verification:
            with pytest.raises(TimeoutError):module.publish(source,live,'a'*40,'https://example.invalid/app/')
            assert (live/'index.html').read_text()=='old index'
        else:
            module.publish(source,live,'a'*40)
    finally:
        os.umask(mask)
    assert stat.S_IMODE((live/'assets').stat().st_mode)==0o755
    assert stat.S_IMODE((live/'assets/new.js').stat().st_mode)==0o644
    assert stat.S_IMODE((live/'index.html').stat().st_mode)==0o644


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


def runtime_fixture(tmp_path):
    source,live=fixture(tmp_path)
    (source/'index.html').write_text('<title>CRM</title><link rel="icon" href="/api/company/brand-logo"><script src="/app/assets/new.js"></script>')
    (source/'assets/new.js').write_text('fetch("/api/config"); branding.company_name; branding.coordinator_name;')
    manifest={'format':'runtime-company-branding-v1','index_sha256':hashlib.sha256((source/'index.html').read_bytes()).hexdigest(),
              'assets':{'assets/new.js':hashlib.sha256((source/'assets/new.js').read_bytes()).hexdigest()}}
    (source/'company-ui.json').write_text(json.dumps(manifest));return source,live


def test_runtime_company_ui_publishes_without_legacy_logo(tmp_path):
    source,live=runtime_fixture(tmp_path);(source/'logo.png').unlink()
    assert module.publish(source,live,'a'*40)['identity_mode']=='runtime-company-branding-v1'


@pytest.mark.parametrize('broken',['manifest','asset','identity'])
def test_runtime_identity_or_asset_failure_preserves_old_ui(tmp_path,monkeypatch,broken):
    import io
    source,live=runtime_fixture(tmp_path)
    if broken=='manifest':(source/'company-ui.json').unlink()
    if broken=='asset':(source/'assets/new.js').write_text('stale or wrong application')
    monkeypatch.setattr(module.urllib.request,'urlopen',lambda *a,**k:io.BytesIO(b'{"branding":{}}'))
    with pytest.raises(ValueError):module.publish(source,live,'a'*40,'https://example.invalid/app/')
    assert (live/'index.html').read_text()=='old index'


def test_runtime_public_verification_matches_backend_identity_and_entry(tmp_path,monkeypatch):
    import io
    source,live=runtime_fixture(tmp_path)
    def response(request,**kwargs):
        url=request if isinstance(request,str) else request.full_url
        if url.endswith('/api/config'):return io.BytesIO(json.dumps({'branding':{'company_name':'A new company','coordinator_name':'Coordinator','logo_url':None}}).encode())
        return io.BytesIO((source/'index.html').read_bytes())
    monkeypatch.setattr(module.urllib.request,'urlopen',response)
    assert module.publish(source,live,'a'*40,'https://example.invalid/app/')['identity_mode']=='runtime-company-branding-v1'
