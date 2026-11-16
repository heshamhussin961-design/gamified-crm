#!/usr/bin/env python3
"""
فحص الوصلات — «فيه نداء مش بيوصل لحاجة؟»

المشكلة اللي بيحلها
───────────────────
النظام بيفشل **في صمت** في تلات أماكن، وكلها بتدي نفس العرض:
«الزرار مابيعملش حاجة»، ومفيش خطأ في أي لوج.

  ١. معرّف `data-h-*` في القالب ومالوش دالة في الملف المولّد.
     ده اللي وقّف النظام يوم ٨ سبتمبر — ٣١٧ زرار ميت.
     ⚠️ `check_handlers_resolve.js` بيفحص الاتجاه التاني بس (كل
     دالة متنادية موجودة)، فالحالة دي كانت بتعدّي.

  ٢. نداء في الواجهة لمسار **مش موجود** في السيرفر. بيرجع 404،
     والواجهة بتبلع الخطأ في `catch` أو بتعرض توست بيروح.

  ٣. مسار في السيرفر مالوش أي مستهلك — ميزة مبنية ومخفية.
     ده اللي حصل مع مؤقّت المتابعة: كرون بيسحب ليدز من الموظفين
     وواجهة مافيهاش أي طريقة تشوفه.

الأداة دي بتفحص التلاتة بالمقارنة المباشرة بين المصادر.

التشغيل
───────
    python tools/audit_wiring.py            # فحص
    python tools/audit_wiring.py --verbose  # مع تفاصيل كل بند
    python tools/audit_wiring.py --orphans  # يعرض المسارات بلا مستهلك (تنبيه مش فشل)
"""
import json
import os
import re
import sys

with __import__('contextlib').suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERBOSE = '--verbose' in sys.argv
SHOW_ORPHANS = '--orphans' in sys.argv

RED, GREEN, DIM, BOLD, YEL, RESET = (
    '\033[31m', '\033[32m', '\033[2m', '\033[1m', '\033[33m', '\033[0m')

# ── الصفحات اللي معالجاتها متولّدة، والملف بتاع كل واحدة ──
PAGES = {
    'admin':   ('templates/admin.html',   'static/js/handlers-generated.js'),
    'map':     ('templates/map.html',     'static/js/handlers-generated-map.js'),
    'world':   ('templates/world.html',   'static/js/handlers-generated-world.js'),
    'landing': ('templates/landing.html', 'static/js/handlers-generated-landing.js'),
    'offer':   ('templates/offer.html',   'static/js/handlers-generated-offer.js'),
    'skills':  ('templates/skills.html',  'static/js/handlers-generated-skills.js'),
}

# مسارات بتتنده من بره الواجهة (كرون، ويبهوك، تطبيق الموبايل، أدوات)
# — وجودها من غير مستهلك في `static/js` **مش** عطل.
ORPHAN_OK = (
    '/api/webhooks/', '/webhook/', '/api/health', '/api/build', '/api/config',
    '/api/openapi.json', '/api/docs', '/api/csp-report', '/api/_clientlog',
    '/api/keepalive', '/api/backup/', '/api/internal/', '/api/admin/cleanup',
    '/api/billing/webhooks/', '/api/feeds/', '/api/app/version',
    '/api/leads/followup-sweep', '/api/attendance/auto-checkout',
    '/api/activity/sessions/sweep', '/api/chat/purge', '/api/escalations/run',
    '/api/bot/followups/run', '/api/bot/outreach/run',
    '/api/leads/hot-noreply/run', '/api/reports/weekly-performance/notify',
    '/api/auth/', '/api/me/push-token',
)


def read(rel):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return None
    return open(p, encoding='utf-8').read()


# ══════════════════════════════════════════════════════════════════
#  ١. المعالجات — الاتجاهين
# ══════════════════════════════════════════════════════════════════
def audit_handlers():
    problems = []
    for page, (tpl_rel, gen_rel) in PAGES.items():
        tpl, gen = read(tpl_rel), read(gen_rel)
        if tpl is None or gen is None:
            continue
        ids = set(re.findall(r'data-h-[a-z]+="([^"]+)"', tpl))
        fns = set(re.findall(r'^\s*([\w$]+)\s*:\s*function', gen, re.M))

        dead = sorted(ids - fns)      # معرّف في القالب ومالوش دالة = زرار ميت
        stale = sorted(fns - ids)     # دالة مالهاش معرّف = كود ميت (تنبيه)

        if dead:
            problems.append((page, 'زرار ميت', len(dead), dead[:8]))
        if VERBOSE:
            print(DIM + '  [%s] %d معرّف · %d دالة · %d ميت · %d زايد'
                  % (page, len(ids), len(fns), len(dead), len(stale)) + RESET)
    return problems


# ══════════════════════════════════════════════════════════════════
#  ٢. نداءات الواجهة مقابل مسارات السيرفر
# ══════════════════════════════════════════════════════════════════
CALL_RE = re.compile(
    r"""(?:api|fetch|useApi|useRead)(?:<[^>\n]+>)?\s*\(\s*(['"`])(/api/[^'"`]+)\1""")

# ⚠️ أي نص فيه `/api/...` مهما كان مكانه — للاتجاه التاني.
#
# السبب: المسار مش لازم يبقى مكتوب جوّه `api(...)` مباشرة. مثال
# حقيقي من قفل الحسابات:
#
#     const path = `/api/admin/employees/${id}/${willLock ? 'lock' : 'unlock'}`;
#     await api(path, { method: 'POST', body: {} });
#
# الشكل ده خلّى مسار القفل يبان «بلا مستهلك» وهو شغّال تمامًا.
# فحص «مين بينده المسار ده» لازم يبص على كل النصوص، مش على شكل
# النداء بس.
ANY_PATH_RE = re.compile(r"""['"`](/api/[^'"`\s]+)['"`]""")

# كل الواجهات اللي بتنده السيرفر — مش `static/js` بس.
# لعبة الـ3D وتطبيق الموبايل بينادوا مسارات مالهاش أي ذِكر في
# لوحة الأدمن، وإغفالهم بيخلّي ٥٠+ مسار يبانوا مهجورين وهما شغّالين.
SCAN_ROOTS = ['static/js', 'static/game', 'templates', 'apps/mobile', 'crm-ui/src']


def frontend_calls(pattern=CALL_RE, roots=None):
    """كل نداء `/api/...` في الواجهة → (المسار الخام، الملف)."""
    out = []
    for r in (roots or SCAN_ROOTS):
        base = os.path.join(ROOT, r)
        if not os.path.isdir(base):
            continue
        for d, _dirs, files in os.walk(base):
            if 'node_modules' in d or 'vendor' in d:
                continue
            for f in files:
                if not f.endswith(('.js', '.html', '.ts', '.tsx')):
                    continue
                if f in ('xlsx.min.js',):
                    continue
                p = os.path.join(d, f)
                try:
                    src = open(p, encoding='utf-8').read()
                except (OSError, UnicodeDecodeError) as e:
                    # ⚠️ ملف مش مقروء = **جزء من الواجهة اتفحصش**، يعني
                    # نتيجة الأداة ناقصة. الكتم في صمت هنا بيخلي الأداة
                    # تقول «كله سليم» وهي شايفة نص المشروع بس.
                    print(YEL + '⚠ اتخطّينا %s: %s' % (p, e) + RESET)
                    continue
                rel = os.path.relpath(p, ROOT).replace(os.sep, '/')
                for m in pattern.finditer(src):
                    out.append((m.group(m.lastindex), rel))
    return out


def normalize(path):
    """يشيل الـquery ويحوّل الأجزاء المتغيّرة لعلامة.

    بيرجّع (المسار، هل هو بادئة).

    ⚠️ **البادئة دي مش تفصيلة.** النداء المكتوب كده:

        api('/api/notes/' + noteId, {method:'DELETE'})

    الـregex بيلقط النص اللي جوّه القوسين بس — يعني `/api/notes/`
    من غير الجزء المتغيّر. لو قارنّاه كمسار كامل، الأداة بتقول
    «`/api/notes` مالوش مسار» وهو موجود اسمه `/api/notes/<note_id>`.

    أول تشغيل للأداة طلّع ٦ «أعطال» كلهم من النوع ده — كلهم كانوا
    سليمين. أداة بتصرخ من غير سبب أوحش من مفيش أداة، لأن اللي
    بيقراها بيبطّل يصدّقها.

    فلو النص خلص بـ`/`، ده نداء متجمّع والباقي متغيّر: بنقارنه
    كبادئة.
    """
    raw = path.split('?')[0].split('#')[0]
    is_prefix = raw.endswith('/')
    p = re.sub(r'\$\{[^}]*\}', '{V}', raw)
    p = re.sub(r"'\s*\+[^+]+\+\s*'", '{V}', p)
    p = re.sub(r'/+$', '', p) or '/'
    return p, is_prefix


def flask_routes():
    """المسارات الحقيقية من `app.url_map` — مصدر واحد للحقيقة."""
    import base64
    import json as _json

    def jwt(role):
        def seg(d):
            return base64.urlsafe_b64encode(
                _json.dumps(d).encode()).rstrip(b'=').decode()
        return '%s.%s.sig' % (seg({'alg': 'HS256', 'typ': 'JWT'}),
                              seg({'role': role, 'iss': 'supabase',
                                   'exp': 9999999999}))
    # ⚠️ **بنفرض القيم فرضًا، مش `setdefault`.**
    #
    # الأداة دي مابتلمسش الشبكة — بتستورد `app.py` عشان تقرا
    # `url_map` وبس. لكن مُنشئ عميل Supabase بيتحقق إن المفتاح شكله
    # JWT، فأي قيمة حشو من البيئة (زي `fake` في CI) بتوقّع الاستيراد
    # قبل ما الأداة تشتغل أصلاً.
    #
    # `setdefault` كانت بتخلّي الأداة تفشل حسب بيئة اللي بيشغّلها —
    # تنجح على جهاز وتقع في CI. أداة فحص لازم تدي نفس النتيجة في أي
    # مكان.
    os.environ['SUPABASE_URL'] = 'https://audit.supabase.co'
    os.environ['SUPABASE_SERVICE_KEY'] = jwt('service_role')
    os.environ['SUPABASE_ANON_KEY'] = jwt('anon')

    sys.path.insert(0, ROOT)
    import app as app_mod
    rules = []
    for r in app_mod.app.url_map.iter_rules():
        rules.append((str(r.rule), set(r.methods or [])))
    return rules


def rule_to_regex(rule):
    """`/api/leads/<lead_id>/notes` → regex بيقبل أي قيمة مكان المتغيّر."""
    pat = re.sub(r'<[^>]+>', '{V}', rule)
    pat = re.escape(pat).replace(r'\{V\}', r'[^/]+')
    return re.compile('^' + pat + '/?$')


def audit_calls():
    rules = flask_routes()
    compiled = [(rule, rule_to_regex(rule)) for rule, _m in rules]

    calls = frontend_calls()
    unmatched = {}
    matched_rules = set()
    for raw, where in calls:
        norm, is_prefix = normalize(raw)
        probe = norm.replace('{V}', 'x')
        hits = []
        for rule, rx in compiled:
            if rx.match(norm) or rx.match(probe):
                hits.append(rule)
        if not hits:
            # ⚠️ الحالة العكسية: **النداء** فيه متغيّر و**المسار** فيه
            # قيمة ثابتة. مثال حقيقي:
            #
            #     api(`/api/partnerships/${id}/${action}`)
            #     المسارات: .../<pid>/accept · /reject · /end
            #
            # المطابقة في اتجاه واحد بتفشل هنا، والنداء سليم تمامًا —
            # `action` بتاخد تلات قيم وكلها ليها مسار. فبنطابق
            # النداء كنمط على المسارات كمان.
            call_rx = re.compile(
                '^' + re.escape(norm).replace(r'\{V\}', r'[^/]+') + '/?$')
            hits = [rule for rule, _rx in compiled
                    if call_rx.match(re.sub(r'<[^>]+>', 'x', rule))]
        if not hits and is_prefix:
            # نداء متجمّع: `api('/api/notes/' + id)` — الباقي متغيّر،
            # فبنقبل أي مسار بيبدأ بالبادئة دي.
            pref = norm + '/'
            hits = [rule for rule, _rx in compiled if rule.startswith(pref)]
        if hits:
            matched_rules.update(hits)
        else:
            unmatched.setdefault(norm, set()).add(where)

    # ⚠️ اتجاه «مين بينده المسار ده» بيستخدم ماسح **أوسع**:
    # كل نص فيه `/api/...` في كل الواجهات (لوحة الأدمن، لعبة الـ3D،
    # تطبيق الموبايل). الاتجاه التاني (نداء بيروح 404) بيفضل على
    # الشكل الضيق `api(...)` — وده الفرق الصح: كل اتجاه بيستخدم
    # الدليل المناسب ليه.
    wide = frontend_calls(ANY_PATH_RE, SCAN_ROOTS)
    for raw, _where in wide:
        norm, is_prefix = normalize(raw)
        probe = norm.replace('{V}', 'x')
        for rule, rx in compiled:
            if rx.match(norm) or rx.match(probe):
                matched_rules.add(rule)
        call_rx = re.compile(
            '^' + re.escape(norm).replace(r'\{V\}', r'[^/]+') + '/?$')
        for rule, _rx in compiled:
            if call_rx.match(re.sub(r'<[^>]+>', 'x', rule)):
                matched_rules.add(rule)
        if is_prefix:
            pref = norm + '/'
            for rule, _rx in compiled:
                if rule.startswith(pref):
                    matched_rules.add(rule)

    # مسارات بلا مستهلك
    orphans = []
    for rule, _m in rules:
        if not rule.startswith('/api/'):
            continue
        if rule in matched_rules:
            continue
        if any(rule.startswith(p) for p in ORPHAN_OK):
            continue
        orphans.append(rule)

    return unmatched, sorted(set(orphans)), len(calls), len(rules)


# ══════════════════════════════════════════════════════════════════
#  ٣. مسارات مكرّرة — واحد بيحجب التاني
# ══════════════════════════════════════════════════════════════════
def audit_duplicates():
    src = read('app.py') or ''
    seen = {}
    dupes = []
    for m in re.finditer(r"@app\.route\(\s*['\"]([^'\"]+)['\"](.*?)\)", src):
        rule = m.group(1)
        methods = re.findall(r"'(GET|POST|PUT|PATCH|DELETE)'", m.group(2)) or ['GET']
        for meth in methods:
            key = (rule, meth)
            if key in seen:
                dupes.append(key)
            seen[key] = True
    return dupes


def main():
    print(BOLD + 'فحص الوصلات — نداءات، معالجات، مسارات' + RESET)
    print(DIM + '─' * 74 + RESET)
    failed = False

    # ١
    hp = audit_handlers()
    if hp:
        failed = True
        print(RED + '✗ معالجات ميتة:' + RESET)
        for page, kind, n, sample in hp:
            print(RED + '   [%s] %d %s' % (page, n, kind) + RESET)
            print(DIM + '      ' + ', '.join(sample) + RESET)
    else:
        print(GREEN + '✓ كل معرّف في كل قالب له دالة' + RESET)

    # ٣
    dupes = audit_duplicates()
    if dupes:
        failed = True
        print(RED + '✗ مسارات مكرّرة (واحد بيحجب التاني):' + RESET)
        for rule, meth in dupes:
            print(RED + '   %s %s' % (meth, rule) + RESET)
    else:
        print(GREEN + '✓ مفيش مسار مكرّر' + RESET)

    # ٢
    unmatched, orphans, n_calls, n_rules = audit_calls()
    if unmatched:
        failed = True
        print(RED + '✗ %d نداء مالوش مسار في السيرفر:' % len(unmatched) + RESET)
        for path in sorted(unmatched)[:20]:
            print(RED + '   %s' % path + RESET)
            print(DIM + '      ' + ', '.join(sorted(unmatched[path])[:3]) + RESET)
    else:
        print(GREEN + '✓ كل نداء (%d) بيوصل لمسار حقيقي' % n_calls + RESET)

    # ── المسارات بلا واجهة: سقّاطة، مش تنبيه دايم ──
    #
    # ⚠️ التنبيه المفتوح كان **إنذار كاذب متكرر**: ٨١ سطر بيطلعوا في
    # كل تشغيلة، كلهم مقصودين (لعبة، بوابة واتساب، كرون، موبايل،
    # فوترة لسه مالهاش شاشة). حاجة بتتكرر كل مرة بيبطّل حد يقراها —
    # وأول مسار مكسور حقيقي بيضيع وسطهم.
    #
    # الحل نفس فكرة `lint_silent_except`: الـ٨١ اتصنّفوا مرة واحدة
    # بسبب مكتوب لكل واحد في `tools/routes_without_ui.json`، والأداة
    # بتفشل على **الجديد** بس. أي مسار جديد بلا واجهة بيوقف الفحص
    # لحد ما حد يقرر: يوصّله، أو يمسحه، أو يضيفه بسبب.
    known = {}
    kp = os.path.join(ROOT, 'tools', 'routes_without_ui.json')
    if os.path.exists(kp):
        try:
            known = json.load(open(kp, encoding='utf-8')).get('routes', {})
        except (OSError, ValueError) as e:
            print(YEL + '⚠ مقدرناش نقرا routes_without_ui.json: %s' % e + RESET)

    new_orphans = [r for r in orphans if r not in known]
    gone = [r for r in known if r not in orphans]

    if new_orphans:
        failed = True
        print(RED + '✗ %d مسار جديد مالوش أي واجهة:' % len(new_orphans) + RESET)
        for r in new_orphans:
            print(RED + '   ' + r + RESET)
        print(DIM + '   وصّله بواجهة، أو امسحه، أو ضيفه في '
                    'tools/routes_without_ui.json بسبب.' + RESET)
    else:
        print(GREEN + '✓ مفيش مسار جديد بلا واجهة %s'
              % (DIM + '(%d مسجّلين بسبب)' % len(known) + RESET) + RESET)

    if gone:
        print(YEL + '⚠ %d مسار في القايمة وبقى ليه واجهة (أو اتمسح) — '
                    'شيله من routes_without_ui.json:' % len(gone) + RESET)
        for r in gone[:10]:
            print(DIM + '   ' + r + RESET)

    if (SHOW_ORPHANS or VERBOSE) and orphans:
        print(DIM + '── كل المسارات بلا واجهة (%d) ──' % len(orphans) + RESET)
        for r in orphans:
            why = known.get(r, 'جديد — محتاج قرار')
            print(DIM + '   %-42s %s' % (r, why[:60]) + RESET)

    print(DIM + '─' * 74 + RESET)
    print('%d نداء · %d مسار' % (n_calls, n_rules))
    if failed:
        print(RED + BOLD + '\n✗ فيه وصلات مكسورة' + RESET)
        return 1
    print(GREEN + BOLD + '\n✓ كل الوصلات سليمة' + RESET)
    return 0


if __name__ == '__main__':
    sys.exit(main())
