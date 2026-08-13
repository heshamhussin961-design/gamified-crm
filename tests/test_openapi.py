"""
توثيق الـAPI: الـspec المولّد تلقائيًا + صفحة Swagger.

⚠️ **الافتراضي مقفول.** المسارين دول كانوا مكشوفين على الإنترنت
وبيرجّعوا 200 من غير توكن — يعني أي حد يقرا خريطة كل الـendpoints
والمعاملات بتاعتها. مش تسريب بيانات، لكنه بيوفّر على المهاجم مرحلة
الاستطلاع بالكامل. اتقفلوا وراء `API_DOCS_ENABLED`.

الاختبارات دي كانت بتفترض إنهم مفتوحين فوقعت كلها بعد القفل. دلوقتي
بتغطّي الاتنين: إن القفل شغّال، وإن المحتوى صحيح لما يتفتح.
"""

import pytest


@pytest.fixture
def docs_on(monkeypatch):
    """يفتح التوثيق للاختبار ده بس — `_api_docs_enabled` بتقرا البيئة
    في كل نداء، فالتغيير بيسري فورًا وبيترجع بعد الاختبار."""
    monkeypatch.setenv('API_DOCS_ENABLED', '1')


# ─── القفل نفسه ──────────────────────────────────────────────────

def test_docs_are_closed_by_default(client, monkeypatch):
    """
    ⚠️ أهم اختبار في الملف. لو وقع، خريطة الـAPI بقت مكشوفة للعالم.

    و**404 مش 403**: الـ403 بتأكّد للمهاجم إن الصفحة موجودة وتستاهل
    محاولة، والـ404 بتقول مفيش حاجة هنا أصلاً.
    """
    monkeypatch.delenv('API_DOCS_ENABLED', raising=False)
    assert client.get('/api/openapi.json').status_code == 404
    assert client.get('/api/docs').status_code == 404


def test_docs_stay_closed_for_junk_flag_values(client, monkeypatch):
    """`API_DOCS_ENABLED=maybe` لازم تفضل مقفولة — أي قيمة مش صريحة."""
    for junk in ('', '0', 'no', 'maybe', 'false'):
        monkeypatch.setenv('API_DOCS_ENABLED', junk)
        assert client.get('/api/openapi.json').status_code == 404, junk


# ─── المحتوى لما يتفتح ───────────────────────────────────────────

def test_openapi_spec_is_valid_shape(client, docs_on):
    res = client.get('/api/openapi.json')
    assert res.status_code == 200
    spec = res.get_json()
    assert spec['openapi'].startswith('3.')
    assert spec['info']['title'] == 'AlSaeb CRM API'
    assert isinstance(spec['paths'], dict)
    assert spec['paths'], 'spec should document at least one path'


def test_openapi_documents_known_endpoint(client, docs_on):
    spec = client.get('/api/openapi.json').get_json()
    # /api/leads is stripped to /leads under the server base
    assert '/leads' in spec['paths']
    assert 'get' in spec['paths']['/leads']


def test_openapi_has_bearer_security(client, docs_on):
    spec = client.get('/api/openapi.json').get_json()
    assert 'bearerAuth' in spec['components']['securitySchemes']


def test_swagger_ui_page_renders(client, docs_on):
    res = client.get('/api/docs')
    assert res.status_code == 200
    assert b'swagger-ui' in res.data
