#!/usr/bin/env python3
"""
فحص أمني ثابت لـAlSaeb CRM — على إطار OWASP API Security Top 10 (2023).

مهم: الفحص ده بيحسب الديكوريتورات غير المباشرة صح.
`require_permission` بيلفّ `require_auth` جوّاه، والويبهوكس بتتحقق
بالتوقيع أو بسر مشترك جوه الدالة نفسها مش بديكوريتور. أي فحص
بيدوّر على `@require_auth` بس هيطلع إنذارات كاذبة كتير.

التشغيل:  python3 tools/audit_security.py
"""
import os
import re
import sys

# كونسول ويندوز بيقع على العربي من غير ده.
with_reconfig = getattr(sys.stdout, 'reconfigure', None)
if with_reconfig:
    with_reconfig(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = ['app.py'] + [f'modules/{f}' for f in sorted(os.listdir(os.path.join(ROOT, 'modules')))
                    if f.endswith('.py') and f != '__init__.py']

# ديكوريتورات بتفرض توثيق (مباشر أو عن طريق لفّ require_auth)
#
# ⚠️ **القايمة دي لازم تفضل كاملة، وإلا الأداة بتكدب.**
#
# في ١٠ سبتمبر طلّعت «٢٩ مسار من غير حماية» وفيهم مسح الموظفين
# وقفل الحسابات. الحقيقة إن كلهم متحميين — بس بـ`require_accounts_owner`
# و`require_marketing`، ودول مكانوش في القايمة.
#
# ولما الأداة بتقول إن `/api/admin/employees/<id>` DELETE مفتوح
# للعالم وهو مش مفتوح، الواحد بيبطّل يصدّقها — وساعتها المسار
# المفتوح **الحقيقي** بيعدّي من غير ما حد يبص.
#
# أي ديكوريتور جديد بيفرض توثيق لازم يتضاف هنا في نفس اللحظة.
AUTH_DECOS = (
    'require_auth', 'check_role', 'require_permission', 'rate_limit',
    'require_accounts_owner',   # core.py:1171 — الأونر بس
    'require_data_owner',       # core.py:1110
    'require_marketing',        # core.py:813
    # ٢٣ سبتمبر ٢٠٢٦: الأداة طلّعت ٦ مسارات «من غير حماية» كلهم
    # `/api/private-teams*` — وكلهم متحميين، وبأقوى من العادي:
    # الديكوريتور ده بيلفّ `require_auth` وبعدها بيتأكد إن اللي
    # بينده هو **المالك** نفسه. نفس القصة المكتوبة فوق بالحرف،
    # وتاني مرة تحصل — القايمة دي لازم تتحدّث مع كل ديكوريتور جديد.
    '_private_teams_owner',     # app.py:3524 — المالك بس
)

# دوال تحقق بديلة بتتنادى جوه الهاندلر (ويبهوكس، كرون، بوابات)
INLINE_GUARDS = (
    'verify_whatsapp_signature', '_verify_gateway_secret', 'CRON_SECRET',
    'X-Internal-Token', 'INTERNAL_TOKEN', 'hmac.compare_digest',
    'WEBHOOK_SECRET', 'verify_signature', 'FB_VERIFY_TOKEN',
    '_verify_stripe_signature', 'webhook_key', '_ip_rate_ok',
    '_render_listings_feed',   # بيتحقق من التوكن جوّه _feed_denied
)

# مسارات عامة بشكل مقصود
PUBLIC_OK = re.compile(
    r'^/($|healthz|health|api/config|login|admin|agent|world|game|game3d|map|'
    r'static|favicon|manifest|sw\.js|offline|api/docs|api/openapi|apple-touch|'
    r'privacy|skills|api/app/version|offer/|api/health|api/public/|'
    # ⚠️ التلاتة دول عامّين **بقصد**، ومكتوب السبب في `app.py` جنب كل
    # واحد. من غيرهم هنا الأداة بتفضل تصرخ عليهم كل تشغيلة.
    r'api/company/brand-logo$|'  # Public login/header PNG, restricted to this company's configured branding directory.
    r'api/build|'        # رقم النسخة بس — مش بيانات (app.py:607)
    r'landing|pricing|'  # صفحات تسويقية، مطفية أصلاً (app.py:815)
    r'api/csp-report'    # المتصفح بيبعت من غير هيدرز مننا (app.py:933)
    r')'
)


def routes():
    """يرجّع (ملف, سطر, مسار, ميثودز, ديكوريتورات, جسم الدالة)."""
    out = []
    for rel in SRC:
        path = os.path.join(ROOT, rel)
        try:
            lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
        except FileNotFoundError:
            continue
        for i, ln in enumerate(lines):
            m = re.match(r"\s*@(?:app|bp)\.route\(\s*'([^']+)'(.*)", ln)
            if not m:
                continue
            url, rest = m.group(1), m.group(2)
            methods = re.findall(r"'(GET|POST|PUT|PATCH|DELETE)'", rest + ''.join(lines[i:i+2]))
            # ⚠️ **التعليق مايصحّش يوقّف الفحص.**
            #
            # الشرط كان `startswith('@') or not strip()` — يعني أول
            # سطر `#` بين `@app.route` والديكوريتور بيقطع اللفّة.
            #
            # `/api/leads` POST عليه `@check_role` بعد تعليق من ٤
            # سطور، فالأداة قالت إنه مفتوح للعالم. أخطر شكل للإنذار
            # الكاذب: بيتولد من **كود متعلّق عليه كويس**.
            decos, j = [], i + 1
            while j < len(lines):
                t = lines[j].strip()
                if not (t.startswith('@') or t.startswith('#') or not t):
                    break
                d = re.match(r'\s*@(\w+)', lines[j])
                if d:
                    decos.append(d.group(1))
                j += 1
            body = '\n'.join(lines[j:j + 45])
            out.append((rel, i + 1, url, methods or ['GET'], decos, body))
    return out


def main():
    R = routes()
    # ── API5: Broken Function Level Authorization ──
    unprotected = []
    for rel, ln, url, methods, decos, body in R:
        if any(d in AUTH_DECOS for d in decos):
            continue
        if any(g in body for g in INLINE_GUARDS):
            continue
        if PUBLIC_OK.match(url):
            continue
        unprotected.append((rel, ln, url, methods))

    # ── API4: Unrestricted Resource Consumption ──
    rated = sum(1 for *_, decos, _ in R if 'rate_limit' in decos)

    # ── API3: Mass assignment — request.json بيروح للإدراج/التحديث مباشرة ──
    mass = []
    for rel, ln, url, methods, _decos, body in R:
        if not any(m in methods for m in ('POST', 'PUT', 'PATCH')):
            continue
        if re.search(r'\.(insert|update)\(\s*(request\.(json|get_json\(\))|data|payload)\s*\)', body):
            mass.append((rel, ln, url))

    # ── API8: Security Misconfiguration ──
    misconfig = []
    app_src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8', errors='replace').read()
    if re.search(r'debug\s*=\s*True', app_src):
        misconfig.append('debug=True موجود في app.py')
    if not re.search(r'Strict-Transport-Security', app_src):
        misconfig.append('مفيش HSTS')
    if not re.search(r'Content-Security-Policy', app_src):
        misconfig.append('مفيش Content-Security-Policy')
    if not re.search(r'X-Frame-Options|frame-ancestors', app_src):
        misconfig.append('مفيش حماية من الـclickjacking')
    if re.search(r'CORS\(app[^)]*origins\s*=\s*[\'"]\*', app_src) or "'*'" in \
            (re.search(r'CORS\(app.*?\)', app_src, re.S).group(0) if re.search(r'CORS\(app.*?\)', app_src, re.S) else ''):
        misconfig.append('CORS مفتوح للكل (*)')

    # ── أسرار مكتوبة في الكود ──
    secrets = []
    pat = re.compile(r'(SECRET|TOKEN|PASSWORD|API_KEY|SERVICE_KEY)\s*=\s*[\'"]([^\'"]{12,})[\'"]')
    for rel in SRC + ['db_client.py', 'ai_client.py', 'whatsapp_client.py']:
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            continue
        for i, ln in enumerate(open(p, encoding='utf-8', errors='replace')):
            m = pat.search(ln)
            if m and 'os.getenv' not in ln and 'environ' not in ln:
                secrets.append(f'{rel}:{i+1}  {m.group(1)}')

    # ── SQL خام باستخدام f-string / تنسيق ──
    sqli = []
    for rel in SRC:
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            continue
        for i, ln in enumerate(open(p, encoding='utf-8', errors='replace')):
            if re.search(r'(execute|cursor\.execute)\s*\(\s*f[\'"]', ln) or \
               re.search(r'(SELECT|INSERT|UPDATE|DELETE)\s.*%\s*\(', ln, re.I):
                sqli.append(f'{rel}:{i+1}')

    # ── XSS: بيانات مستخدمين بتتحقن في innerHTML من غير هروب ──
    RISKY_FIELDS = ('full_name', 'client_name', 'profile_name', 'name', 'notes',
                    'note', 'message', 'text', 'title', 'description', 'email',
                    'phone', 'address', 'company', 'reason', 'comment')
    xss_safe = xss_bad = 0
    # ⚠️ الفحص ده كان بيقرا `templates/` **بس**. منطق الواجهة (٥٢٠ ك،
    # وفيه أغلب الـtemplate literals) اتنقل لـ`static/js/app-admin.js`،
    # فالفاحص فضل بيقول ٦٠٪ وهو شايف ٢٣ تعبير من أصل مئات — أداة أمنية
    # عمياء بترجّع رقم مطمئن أخطر من أداة مش موجودة.
    xss_bad_at = []
    # ⚠️ `os.listdir` **مش** بتنزل جوّه المجلدات. بعد ما
    # `app-admin.js` اتقسم لـ`static/js/app/`، الفاحص فضل بيقرا
    # `static/js` بس — يعني بقى أعمى عن ١٠ آلاف سطر من منطق
    # الواجهة ويرجّع رقم مطمئن. نفس العمى اللي التعليق اللي فوق
    # اتكتب عشانه أصلاً. أي مجلد جديد لازم يتضاف هنا.
    scan_dirs = [
        (os.path.join(ROOT, 'templates'), ('.html',)),
        (os.path.join(ROOT, 'static', 'js'), ('.js',)),
        (os.path.join(ROOT, 'static', 'js', 'app'), ('.js',)),
        (os.path.join(ROOT, 'static', 'js', 'pages'), ('.js',)),
        (os.path.join(ROOT, 'static', 'js', 'inline'), ('.js',)),
    ]
    for base, exts in scan_dirs:
        if not os.path.isdir(base):
            continue
        for fn in sorted(os.listdir(base)):
            if not fn.endswith(exts):
                continue
            # مكتبات موردة — مش كودنا ومش بتعرض بياناتنا
            if fn in ('xlsx.min.js', 'supabase.js', 'i18n-dict.js') or '.min.' in fn:
                continue
            path = os.path.join(base, fn)
            rel_f = os.path.relpath(path, ROOT)
            for i, ln in enumerate(open(path, encoding='utf-8', errors='replace')):
                for expr in re.findall(r'\$\{([^{}]*)\}', ln):
                    if not any(re.search(r'\b' + f + r'\b', expr) for f in RISKY_FIELDS):
                        continue
                    if 'esc(' in expr or 'escapeHtml' in expr or 'textContent' in ln:
                        xss_safe += 1
                    else:
                        xss_bad += 1
                        xss_bad_at.append(f'{rel_f}:{i+1}  ${{{expr.strip()[:60]}}}')
    xss_total = xss_safe + xss_bad
    xss_pct = xss_safe * 100 // max(xss_total, 1)

    # ── تقرير ──
    total = len(R)
    print('=' * 62)
    print('  فحص أمني جزئي — AlSaeb CRM')
    print('  ⚠️  تغطية محدودة: 7 فئات بس. مش بيقيس رفع الملفات،')
    print('     ولا الحاويات، ولا CI، ولا محتوى سجلات التدقيق.')
    print('     الرقم تحت مش "نسبة أمان النظام".')
    print('=' * 62)
    print(f'\nمسارات مفحوصة: {total}\n')

    def sec(code, name, ok, detail):
        mark = '✅' if ok else '⚠️ '
        print(f'{mark} {code}  {name}')
        for d in detail:
            print(f'      {d}')

    sec('API5', 'صلاحيات على مستوى الوظيفة',
        not unprotected,
        [f'{len(unprotected)} مسار من غير حماية:'] +
        [f'{r}:{l}  {u} {m}' for r, l, u, m in unprotected[:12]] if unprotected else [])

    sec('API4', 'تحديد الاستهلاك (rate limiting)',
        rated / total > .25,
        [f'{rated}/{total} مسار عليه rate_limit ({rated*100//total}%)'])

    sec('API3', 'إسناد جماعي (mass assignment)',
        not mass,
        [f'{len(mass)} مسار بيمرّر جسم الطلب مباشرة للقاعدة:'] +
        [f'{r}:{l}  {u}' for r, l, u in mass[:8]] if mass else [])

    sec('API8', 'إعدادات الأمان',
        not misconfig, misconfig)

    sec('API2', 'أسرار مكتوبة في الكود',
        not secrets, secrets[:8])

    sec('—   ', 'هروب XSS (قوالب + static/js)',
        xss_pct >= 90,
        [f'{xss_safe}/{xss_total} تعبير فيه بيانات مستخدم متغلّف بـesc() ({xss_pct}%)']
        + ([f'أول {min(len(xss_bad_at), 15)} موضع من غير هروب:'] + xss_bad_at[:15]
           if xss_bad_at else []))

    sec('—   ', 'حقن SQL',
        not sqli, sqli[:8] if sqli else ['PostgREST بيعمل تحضير للاستعلامات'])

    # ── النتيجة ──
    score = 100
    score -= min(35, len(unprotected) * 4)
    score -= 0 if rated / total > .25 else 10
    score -= min(15, len(mass) * 3)
    score -= len(misconfig) * 5
    score -= min(25, len(secrets) * 12)
    score -= min(20, len(sqli) * 5)
    score -= 0 if xss_pct >= 90 else min(20, (90 - xss_pct) // 4)
    score = max(0, score)

    print('\n' + '=' * 62)
    print(f'  تغطية الفئات المفحوصة: {score}%  (مش نسبة أمان النظام)')
    print('=' * 62)
    return 0 if score >= 65 else 1


if __name__ == '__main__':
    sys.exit(main())
