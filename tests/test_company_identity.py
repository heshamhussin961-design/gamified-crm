import json
from types import SimpleNamespace
import pytest
import company_identity as identity


@pytest.fixture
def independent(monkeypatch):
    monkeypatch.setenv('COMPANY_NAME', 'Independent Test Properties')
    monkeypatch.setenv('PUBLIC_URL', 'https://independent.example.test')
    monkeypatch.delenv('COMPANY_LEGACY_SAEB', raising=False)
    monkeypatch.delenv('COMPANY_LOGO_PATH', raising=False)


def test_new_company_has_no_legacy_brand_fallback(independent):
    assert identity.public_identity()['company_name'] == 'Independent Test Properties'
    assert identity.public_identity()['logo_url'] is None
    assert identity.brand_file() is None
    assert identity.public_origin() == 'https://independent.example.test'


def test_independent_company_english_identity_is_its_own(independent, monkeypatch):
    assert identity.public_identity()['company_name_en'] == 'Independent Test Properties'
    assert identity.public_identity()['coordinator_name_en'] == 'Team coordinator'
    monkeypatch.setenv('COMPANY_NAME_EN', 'Own English Brand')
    monkeypatch.setenv('COMPANY_COORDINATOR_NAME_EN', 'Own Coordinator')
    assert identity.public_identity()['company_name_en'] == 'Own English Brand'
    assert identity.public_identity()['coordinator_name_en'] == 'Own Coordinator'


def test_new_company_missing_origin_fails_instead_of_linking_saeb(independent, monkeypatch):
    monkeypatch.delenv('PUBLIC_URL')
    with pytest.raises(ValueError):
        identity.public_origin()


@pytest.mark.parametrize('url', ['https://user:pass@example.test', 'https://example.test/other', 'http://example.test', 'javascript:alert(1)'])
def test_invalid_company_origin_is_rejected(independent, monkeypatch, url):
    monkeypatch.setenv('PUBLIC_URL', url)
    with pytest.raises(ValueError):
        identity.public_origin()


def test_logo_cannot_escape_company_uploads(independent, monkeypatch, tmp_path):
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path / 'own'))
    monkeypatch.setenv('COMPANY_LOGO_PATH', str(tmp_path / 'other/logo.png'))
    with pytest.raises(ValueError):
        identity.brand_file()


def test_all_eleven_agent_profiles_use_configured_company(independent):
    from company_agent_profiles import profile, ROLES
    for name in ROLES:
        text = profile(name)['system']
        assert 'Independent Test Properties' in text
        assert 'Saeb' not in text and 'الصائب' not in text


def test_designer_does_not_attach_other_company_logo(independent):
    from openai_company_agents import _brand_file
    api = SimpleNamespace(files=SimpleNamespace(create=lambda **kw:pytest.fail('Borrowed legacy logo')))
    assert _brand_file(api, 'Dareen') is None


def test_public_config_does_not_expose_credentials(client, independent):
    response = client.get('/api/config')
    assert response.status_code == 200
    assert response.json['branding']['company_name'] == 'Independent Test Properties'
    assert client.get('/api/company/brand-logo').status_code == 404
    assert 'service_key' not in json.dumps(response.json).lower()


def test_original_jpeg_logo_is_served_without_reencoding(client,monkeypatch,tmp_path):
    path=tmp_path/'logo.png';original=b'\xff\xd8\xff'+b'original logo bytes';path.write_bytes(original)
    monkeypatch.setattr(identity,'brand_file',lambda:path)
    response=client.get('/api/company/brand-logo')
    assert response.status_code==200 and response.mimetype=='image/jpeg' and response.data==original


def test_workflow_planner_and_handoff_use_new_coordinator(independent, monkeypatch):
    from company_workflows import planner_prompt, AGENTS
    from company_chat_handoff import explicit_targets
    monkeypatch.setenv('COMPANY_COORDINATOR_NAME', 'مدير الفريق الجديد')
    prompt = planner_prompt('Prepare a report', AGENTS)
    assert 'مدير الفريق الجديد' in prompt
    assert 'الصائب' not in prompt
    assert explicit_targets('خلي مدير الفريق الجديد يراجع التقرير') == ['barq']
    assert explicit_targets('خلي الصائب يراجع التقرير') == []
