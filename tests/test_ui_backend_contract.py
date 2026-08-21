"""
كل زرار في الواجهة لازم يلاقي مسار في الباك إند.

⚠️ العطل اللي الاختبار ده اتكتب بسببه:

`renderListingsTable` فيها زرار 🗑️ بينده:

    api('/api/listings/'+id, { method: 'DELETE' })

والمسار **مكانش موجود خالص** — `/api/listings` كان فيه GET و
POST و PATCH وبس. يعني أي حد داس حذف على عقار كان بياخد
«405 Method Not Allowed» من غير ما يفهم ليه.

النوع ده من الأعطال بيعيش طويل لأنه مابيظهرش في أي اختبار:
الباك إند سليم لوحده، والواجهة سليمة لوحدها، والكسر في **العقد**
بينهم. ومحدش بيلاقيه غير المستخدم وهو بيحاول يعمل حاجة.

الاختبار بيقرا نداءات الواجهة الفعلية ويتأكد إن لكل واحد مسار.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# بداية نداء: api('/api/…  أو  api(`/api/…
#
# ⚠️ **مافيش regex واحد بيقرا النداء كامل.**
#
# أول نسخة كانت regex بـre.S بيمتد من المسار لحد أول
# `method:` — والنقطة بتقطع السطور، فكان بيلقط `method:` من نداء
# **تاني** بعديه. النتيجة: `api('/api/attendance/status')` (نداء
# قراءة عادي بلا خيارات) اتحسب POST لأن فيه POST تحته بسطور.
#
# الحل إننا نقرا وسيط النداء بأقواس متوازنة، وندوّر على
# `method:` **جوّه النداء ده بس**.
_CALL_START = re.compile(r"""\bapi\(\s*[`'"](/api/[^`'"$?]+)""")
_METHOD = re.compile(r"""method\s*:\s*['"](\w+)['"]""")

# مسارات الباك إند
_ROUTE = re.compile(
    r"""@(?:app|bp)\.route\(\s*['"]([^'"]+)['"]\s*(?:,\s*methods\s*=\s*\[([^\]]*)\])?""",
)


def _backend_routes():
    """{(مسار مطبّع, ميثود)} من app.py و modules/."""
    out = set()
    files = [ROOT / 'app.py', *sorted((ROOT / 'modules').glob('*.py'))]
    for f in files:
        for m in _ROUTE.finditer(f.read_text(encoding='utf-8')):
            rule, methods = m.group(1), (m.group(2) or "'GET'")
            # /api/leads/<lead_id> → /api/leads/*
            norm = re.sub(r'<[^>]+>', '*', rule).rstrip('/')
            for meth in re.findall(r"['\"](\w+)['\"]", methods):
                out.add((norm, meth.upper()))
    return out


def _ui_calls():
    """{(مسار مطبّع, ميثود, الملف)} من القوالب وسكربتات الواجهة."""
    out = set()
    # ⚠️ `glob('*.js')` **مش** بتنزل جوّه المجلدات. منطق الـSPA
    # اتقسم من `static/js/app-admin.js` لـ`static/js/app/` (أغسطس
    # ٢٠٢٦)، فالفاحص فضل شايف الملفات الصغيّرة بس ولقط ٢ نداء بدل
    # ١٠٠+ — والاختبار اللي تحت (`test_the_scanner_actually_finds_calls`)
    # هو اللي مسك ده. ده بالظبط سبب وجوده.
    files = [ROOT / 'templates' / 'admin.html',
             *sorted((ROOT / 'static' / 'js').glob('*.js')),
             *sorted((ROOT / 'static' / 'js' / 'app').glob('*.js')),
             *sorted((ROOT / 'static' / 'js' / 'pages').glob('*.js')),
             *sorted((ROOT / 'static' / 'js' / 'inline').glob('*.js'))]
    for f in files:
        if not f.exists():
            continue
        src = f.read_text(encoding='utf-8')
        for m in _CALL_START.finditer(src):
            path = m.group(1)
            # اقرا وسيط النداء بأقواس متوازنة، بحد أقصى ٦٠٠ حرف
            i, depth = m.end(), 1
            end = min(len(src), i + 600)
            while i < end and depth:
                if src[i] == '(':
                    depth += 1
                elif src[i] == ')':
                    depth -= 1
                i += 1
            arg = src[m.end():i]
            mm = _METHOD.search(arg)
            meth = (mm.group(1).upper() if mm else 'GET')
            if meth == 'GET':
                continue        # القراءات كتير ومتغيّرة — التركيز على التغيير
            out.add((path.split('?')[0].rstrip('/'), meth, f.name))
    return out


def _matches(ui_prefix, ui_meth, routes):
    """
    هل فيه مسار في الباك إند بيغطي النداء ده؟

    ⚠️ المطابقة **بالبادئة** عن قصد، مش بالمسار الكامل.

    السبب إن نداء الواجهة بيتقطع عند أول متغيّر: النص
    `api('/api/x/'+id+'/status', …)` اللي بنقدر نقراه منه هو
    `/api/x/` وبس — الجزء اللي بعد المتغيّر ضايع.

    أول نسخة كانت بتطابق المسار الكامل، فطلّعت **٨ مخالفات
    وهمية** (job-applications/status، quests/complete،
    partnerships/accept …) — كلهم موجودين فعلاً بس بمسار فرعي
    بعد المتغيّر.

    المطابقة بالبادئة أقل صرامة، بس لسه بتمسك الحالة اللي
    اتكتب الاختبار عشانها: `/api/listings` مكانش عنده **ولا**
    مسار DELETE من أي نوع.
    """
    for r_path, r_meth in routes:
        if r_meth != ui_meth:
            continue
        base = r_path.replace('/*', '').rstrip('/')
        if base.startswith(ui_prefix) or ui_prefix.startswith(base):
            return True
    return False


def test_every_ui_mutation_has_a_backend_route():
    """
    ⚠️ الانحدار الأساسي.

    زرار بيندَه مسار مش موجود = وعد للمستخدم مش متنفّذ.
    """
    routes = _backend_routes()
    missing = []
    for path, meth, src in sorted(_ui_calls()):
        if not _matches(path, meth, routes):
            missing.append(f'{meth:7} {path:38} ({src})')

    assert not missing, (
        'الواجهة بتنده مسارات مش موجودة في الباك إند — '
        'الزراير دي هتفشل على المستخدم:\n  ' + '\n  '.join(missing)
    )


def test_listings_delete_exists():
    """
    العطل الأصلي، مثبّت صراحةً.

    زرار الحذف كان موجود في `renderListingsTable` من الأول،
    والمسار مكانش موجود.
    """
    routes = _backend_routes()
    assert ('/api/listings/*', 'DELETE') in routes, (
        'مسار حذف العقار اختفى — زرار 🗑️ في جدول العقارات هيفشل تاني.'
    )


def test_prefix_matching_still_catches_a_fully_missing_route():
    """
    ⚠️ المطابقة بالبادئة متساهلة — لازم نثبت إنها لسه بتشوف.

    من غير الاختبار ده، لو حد وسّع المطابقة أكتر شوية الاختبار
    كله بيبقى أخضر دايماً وهو أعمى — وده أسوأ من عدم وجوده.

    بنحاكي الحالة الأصلية: كيان مالوش ولا مسار DELETE.
    """
    routes = {('/api/listings/*', 'PATCH'), ('/api/listings', 'POST'),
              ('/api/listings', 'GET')}
    assert not _matches('/api/listings', 'DELETE', routes), (
        'المطابقة بقت متساهلة لدرجة إنها مابتشوفش مسار ناقص تماماً.'
    )
    routes.add(('/api/listings/*', 'DELETE'))
    assert _matches('/api/listings', 'DELETE', routes)


def test_the_scanner_actually_finds_calls():
    """
    الحارس نفسه لازم يتحرس.

    اختبار بيعدّي على قايمة فاضية مالوش قيمة — لو الـregex بطّل
    يلقط، الاختبار هيفضل أخضر وهو أعمى.
    """
    calls = _ui_calls()
    assert len(calls) >= 10, (
        f'لقط {len(calls)} نداء بس — الـregex غالباً بطّل يشتغل '
        'بعد تغيير في شكل الكود.'
    )
    methods = {m for _, m, _ in calls}
    assert 'DELETE' in methods


@pytest.mark.parametrize('entity', ['leads', 'listings', 'owners',
                                    'transactions', 'projects'])
def test_core_entities_are_deletable(entity):
    """
    الكيانات الأساسية لازم يكون ليها حذف.

    العقارات كانت الوحيدة من غير حذف — والفرق مكانش مقصود،
    كان سهو. الاختبار بيمنع تكراره في كيان تاني.
    """
    routes = _backend_routes()
    ok = any(m == 'DELETE' and p.startswith(f'/api/{entity}')
             for p, m in routes)
    assert ok, f'مفيش مسار حذف لـ{entity} — الواجهة هتعرض زرار بيفشل.'
