"""
توثيق الـAPI — OpenAPI / Swagger

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import os
import re

from flask import Blueprint, Response, current_app, jsonify

from core import error_response

bp = Blueprint('api_docs', __name__)

# ⚠️ منقولين مع القسم: ماحدش تاني في `app.py` بيستخدمهم.
_PATH_PARAM_RE = re.compile(r'<(?:[^:<>]+:)?([^:<>]+)>')
CURRENT_API_VERSION = '1'

def _build_openapi_spec():
    """Introspect the running app and emit an OpenAPI 3.0 document."""
    paths = {}
    for rule in current_app.url_map.iter_rules():
        if rule.endpoint == 'static':
            continue
        route = rule.rule
        if not route.startswith('/api/'):
            continue  # document the JSON API surface only

        # /api/leads/<lead_id> → /api/leads/{lead_id}
        oapi_path = _PATH_PARAM_RE.sub(r'{\1}', route)
        params = [
            {
                'name': m,
                'in': 'path',
                'required': True,
                'schema': {'type': 'string'},
            }
            for m in _PATH_PARAM_RE.findall(route)
        ]

        view = current_app.view_functions.get(rule.endpoint)
        doc = (view.__doc__ or '').strip() if view else ''
        summary = doc.splitlines()[0].strip() if doc else rule.endpoint
        # tag = first meaningful path segment after /api/
        segs = [s for s in oapi_path.split('/') if s and not s.startswith('{')]
        tag = segs[1] if len(segs) > 1 else 'api'

        methods = sorted(rule.methods - {'HEAD', 'OPTIONS'})
        entry = paths.setdefault(oapi_path, {})
        for method in methods:
            op = {
                'tags': [tag],
                'summary': summary,
                'operationId': f'{method.lower()}_{rule.endpoint}',
                'responses': {
                    '200': {'description': 'Success'},
                    '400': {'description': 'Bad request'},
                    '401': {'description': 'Unauthorized'},
                },
            }
            if params:
                op['parameters'] = params
            if method in ('POST', 'PUT', 'PATCH'):
                op['requestBody'] = {
                    'required': False,
                    'content': {'application/json': {'schema': {'type': 'object'}}},
                }
            entry[method.lower()] = op

    return {
        'openapi': '3.0.3',
        'info': {
            'title': 'AlSaeb CRM API',
            'description': 'Gamified real-estate sales CRM. '
                           'Auth: send `Authorization: Bearer <supabase-jwt>`. '
                           'Prefer the versioned prefix `/api/v1/`.',
            'version': CURRENT_API_VERSION + '.0',
        },
        'servers': [
            {'url': '/api/v1', 'description': 'Versioned (recommended)'},
            {'url': '/api', 'description': 'Unversioned (deprecated)'},
        ],
        'components': {
            'securitySchemes': {
                'bearerAuth': {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'JWT'},
            },
        },
        'security': [{'bearerAuth': []}],
        'tags': sorted({op['tags'][0]
                        for methods in paths.values()
                        for op in methods.values()}),
        'paths': {
            # strip the /api prefix so it sits under the chosen server base
            p[len('/api'):] or '/': v for p, v in paths.items()
        },
    }


def _api_docs_enabled() -> bool:
    """هل توثيق الـAPI مسموح؟

    الافتراضي **مقفول**. ده كان مكشوف على الإنترنت وبيرجّع 200 من غير
    توكن — يعني أي حد (ومنافس) يقدر يقرا خريطة كل الـendpoints
    والمعاملات بتاعتها. ده مش تسريب بيانات لكنه بيوفّر على المهاجم
    مرحلة الاستطلاع بالكامل.

    للتشغيل محلياً: API_DOCS_ENABLED=1 في .env
    """
    return os.getenv('API_DOCS_ENABLED', '0').lower() in ('1', 'true', 'yes')


@bp.route('/api/openapi.json')
def openapi_spec():
    """OpenAPI 3.0 spec describing every JSON endpoint (auto-generated).

    ⚠️ **مافيش `@check_role` هنا عن قصد**: الديكوريتر ده معرّف **بعد**
    الراوت ده في الملف، فاستخدامه هنا بيرمي NameError وقت الاستيراد
    ويمنع التطبيق من الإقلاع أصلاً. الحارس هو فحص وقت التشغيل تحت.
    """
    if not _api_docs_enabled():
        return error_response('غير موجود', 404)
    return jsonify(_build_openapi_spec())


@bp.route('/api/docs')
def api_docs():
    """Interactive Swagger UI for the API (served from CDN).

    بنرجّع 404 مش 403 لما يكون مقفول — 403 بتأكّد للمهاجم إن الصفحة
    موجودة وتستاهل محاولة.
    """
    if not _api_docs_enabled():
        return error_response('غير موجود', 404)
    return Response('''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>AlSaeb CRM API — Docs</title>
<link rel="icon" type="image/png" href="/static/logo.png"/>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui.min.css"/>
<style>body{margin:0;background:#0a0a0a}.topbar{display:none}</style>
</head>
<body>
<div id="swagger-ui"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui-bundle.min.js"></script>
<script>
window.onload = function () {
  window.ui = SwaggerUIBundle({
    url: '/api/openapi.json',
    dom_id: '#swagger-ui',
    deepLinking: true,
    presets: [SwaggerUIBundle.presets.apis],
  });
};
</script>
</body>
</html>''', mimetype='text/html')
