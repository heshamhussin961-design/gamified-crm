import hashlib
import json
import pytest
import core

URL = '/api/shared-projects'
AUTH = {'Authorization': 'Bearer test-token'}
PROJECT = dict(id='PUB-1', name='Harbour', developer='Synthetic', city='دبي',
               total_units=54, price_from=200, price_to=400, handover_date='2028-03-11')


@pytest.fixture
def publish(monkeypatch, tmp_path):
    monkeypatch.setattr(core, '_org_for_user', lambda uid: 'company-a')
    monkeypatch.setattr(core, 'get_tenant', lambda: None)
    monkeypatch.delenv('BARQ_SHARED_PROJECTS_FILE', raising=False)
    monkeypatch.delenv('BARQ_SHARED_PROJECTS_SHA256', raising=False)

    def install(rows):
        raw = json.dumps({'kind': 'barq-public-projects-v1', 'projects': rows}).encode()
        path = tmp_path / 'synthetic.json'
        path.write_bytes(raw)
        monkeypatch.setenv('BARQ_SHARED_PROJECTS_FILE', str(path))
        monkeypatch.setenv('BARQ_SHARED_PROJECTS_SHA256', hashlib.sha256(raw).hexdigest())
    return install


def test_read_only_and_no_tenant(client, publish, monkeypatch):
    publish([PROJECT])
    assert client.get(URL).status_code == 401
    assert client.post(URL, headers=AUTH).status_code == 405
    monkeypatch.setattr(core, '_org_for_user', lambda uid: None)
    assert client.get(URL, headers=AUTH).status_code == 403


def test_no_snapshot_is_explicit(client, publish):
    assert client.get(URL, headers=AUTH).get_json()['data'] == {
        'total': 0, 'available': False, 'projects': []}


def test_same_inventory_for_both_members_without_private_rows(client, publish, monkeypatch, fake_supabase):
    private = {'name': 'private fictional', 'phone': 'TEST-ONLY'}
    fake_supabase.set_table_default('offplan_projects', [private])
    fake_supabase.set_table_default('leads', [private])
    publish([PROJECT, dict(PROJECT, id='PUB-2', name='Pines', city='Ajman')])
    for tenant in ('company-a', 'company-b'):
        monkeypatch.setattr(core, '_org_for_user', lambda uid, org=tenant: org)
        result = client.get(URL + '?limit=1', headers=AUTH)
        assert result.status_code == 200
        assert result.get_json()['data'] == {'available': True, 'total': 2, 'projects': [PROJECT]}
        page = client.get(URL + '?offset=1', headers=AUTH).get_json()['data']
        assert page['projects'][0]['id'] == 'PUB-2'
        for word in ['دبي', 'HARBOUR']:
            page = client.get(URL, query_string={'q': word}, headers=AUTH).get_json()['data']
            assert page['projects'] == [PROJECT] and page['total'] == 1


@pytest.mark.parametrize('key', ['organization_id', 'phone', 'lead_id', 'agent', 'commission',
                                 'notes', 'attachments', 'owners', 'images', 'units', 'source'])
def test_reject_non_public_fields(client, publish, key):
    publish([dict(PROJECT, **{key: 'private fictional'})])
    result = client.get(URL, headers=AUTH)
    assert result.status_code == 503 and b'fictional' not in result.data


@pytest.mark.parametrize('rows', [[PROJECT, PROJECT], [dict(PROJECT, lat=91)],
                                   [dict(PROJECT, price_from=401)], [dict(PROJECT, total_units=True)],
                                   [dict(PROJECT, name={'phone':'TEST'})],
                                   [dict(PROJECT, handover_date='2028-02-31')]])
def test_invalid_snapshot_refused(client, publish, rows):
    publish(rows)
    assert client.get(URL, headers=AUTH).status_code == 503


def test_digest_required(client, publish, monkeypatch):
    publish([PROJECT])
    monkeypatch.setenv('BARQ_SHARED_PROJECTS_SHA256', '0'*64)
    assert client.get(URL, headers=AUTH).status_code == 503


@pytest.mark.parametrize('query', ['limit=61', 'offset=-1', 'limit=invalid', 'q='+'x'*97])
def test_invalid_paging(client, publish, query):
    publish([PROJECT])
    assert client.get(URL+'?'+query, headers=AUTH).status_code == 400
