"""Tests for the auto-generated OpenAPI spec + Swagger UI docs."""


def test_openapi_spec_is_valid_shape(client):
    res = client.get('/api/openapi.json')
    assert res.status_code == 200
    spec = res.get_json()
    assert spec['openapi'].startswith('3.')
    assert spec['info']['title'] == 'AlSaeb CRM API'
    assert isinstance(spec['paths'], dict)
    assert spec['paths'], 'spec should document at least one path'


def test_openapi_documents_known_endpoint(client):
    spec = client.get('/api/openapi.json').get_json()
    # /api/leads is stripped to /leads under the server base
    assert '/leads' in spec['paths']
    assert 'get' in spec['paths']['/leads']


def test_openapi_has_bearer_security(client):
    spec = client.get('/api/openapi.json').get_json()
    assert 'bearerAuth' in spec['components']['securitySchemes']


def test_swagger_ui_page_renders(client):
    res = client.get('/api/docs')
    assert res.status_code == 200
    assert b'swagger-ui' in res.data
