#!/usr/bin/env python3
"""
مقارنة الـCSP بالمصادر الخارجية اللي الواجهات بتحمّلها فعلاً.

الدرس اللي بنى الأداة دي: CSP اتكتب بالتخمين فقفل خط الأيقونات.
الـCSS بتاع Tabler كان مسموح في style-src، لكن ملف الـ.woff2 اللي
الـCSS نفسه بيجيبه اتقفل لأن نفس المصدر مكانش في font-src.

الفخ: مصدر بيقدّم CSS بتاع خطوط لازم يبقى في style-src **و** font-src.
الأول باين في الـHTML، والتاني لأ.

التشغيل:  python3 tools/check_csp.py
"""
import os
import re
import sys
from collections import defaultdict

# ⚠️ كونسول ويندوز الافتراضي cp1252 — الرسايل العربية بترمي
# UnicodeEncodeError وتوقّع الحارس نفسه بدل ما يفحص. يعني أداة
# الفحص كانت بتفشل لسبب مالوش علاقة باللي بتفحصه.
with __import__('contextlib').suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# مصادر بتقدّم خطوط أيقونات — لازم تبقى في font-src كمان
WEBFONT_HINTS = ('icons-webfont', 'font-awesome', 'fontawesome',
                 'material-icons', 'bootstrap-icons', 'remixicon', 'fonts.googleapis')


# ─────────────────────────────────────────────────────────────
#  ملفات الطرف التالت مابتتفحصش
# ─────────────────────────────────────────────────────────────
#  ⚠️ الفاحص كان بيطلّع مخالفة وهمية توقّف الـCI:
#
#      script-src ← https://github.com
#
#  ومصدرها **تعليق** جوه مكتبة مصغّرة:
#      static/vendor/jspdf.umd.min.js:84
#      * https://github.com/foliojs/pdfkit/blob/master/lib/security.js
#
#  الرابط منتهي بـ`.js` فاتحسب مصدر سكربت — وهو سطر توثيق مش تحميل.
#
#  السؤال اللي الأداة بتجاوب عليه هو «صفحاتنا بتحمّل منين» —
#  والتعليقات جوه مكتبة منسوخة مش جزء من الإجابة. المكتبات دي
#  متقدَّمة من `/static/vendor/` بتاعنا أصلاً، يعني `'self'`.
#
#  الفحص مابيضعفش: أي `<script src="https://…">` في قوالبنا أو أي
#  مصدر خارجي في كودنا لسه بيتمسك.
_SKIP_DIRS = ('vendor',)
_SKIP_SUFFIX = ('.min.js', '.min.css', '.umd.js')


def _is_third_party(path):
    parts = os.path.normpath(path).split(os.sep)
    if any(d in parts for d in _SKIP_DIRS):
        return True
    return path.endswith(_SKIP_SUFFIX)


def scan_sources():
    """يجمع المصادر الخارجية من القوالب والسكربتات، مصنّفة حسب النوع."""
    found = defaultdict(set)
    roots = [os.path.join(ROOT, 'templates'), os.path.join(ROOT, 'static')]
    for base in roots:
        for dirpath, _, files in os.walk(base):
            for fn in files:
                if not fn.endswith(('.html', '.js', '.css')):
                    continue
                path = os.path.join(dirpath, fn)
                if _is_third_party(path):
                    continue
                txt = open(path, encoding='utf-8', errors='replace').read()
                for url in re.findall(r'https://[a-zA-Z0-9./_@:-]+', txt):
                    origin = '/'.join(url.split('/')[:3])
                    low = url.lower()
                    if low.endswith('.js'):
                        found['script-src'].add(origin)
                    elif low.endswith('.css'):
                        found['style-src'].add(origin)
                        # ← الفخ: CSS بتاع خطوط بيجيب .woff2 من نفس المصدر
                        if any(h in low for h in WEBFONT_HINTS):
                            found['font-src'].add(origin)
                    elif low.endswith(('.woff', '.woff2', '.ttf', '.otf')):
                        found['font-src'].add(origin)
                    elif low.endswith(('.png', '.jpg', '.jpeg', '.svg', '.webp', '.gif')):
                        found['img-src'].add(origin)
    return found


def parse_csp():
    """يقرا الـCSP من app.py ويرجّعه كقاموس directive → مصادر."""
    src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8', errors='replace').read()
    m = re.search(r"Content-Security-Policy'\]\s*=\s*'; '\.join\(\[(.*?)\]\)", src, re.S)
    if not m:
        return None
    # ⚠️ لازم نشيل تعليقات بايثون الأول.
    #
    # العطل اللي كان موجود: findall كان بياخد **أي** نص بين علامتي
    # تنصيص جوّه البلوك — بما فيه اللي جوّه التعليقات العربية اللي
    # بتشرح كل directive. فالفاحص كان بيشوف حاجات زي 'الأيقونات'
    # و'tools/check_csp.py' كأنها مصادر CSP، ويطلّع ٣ مخالفات وهمية
    # **ويفشّل الـCI** بنتيجة مالهاش أي معنى.
    #
    # فحص أحمر بنتيجة غلط أسوأ من مفيش فحص: بيتجاهل، وبيغطّي على
    # المخالفة الحقيقية لو حصلت.
    _lines = m.group(1).split(chr(10))
    block = chr(10).join(ln for ln in _lines if not ln.lstrip().startswith('#'))
    # ⚠️ [^"]* مش [^"]+ — الفرق بينهم هو الفرق بين فحص شغّال وفحص
    # بيقرا كود. في app.py فيه سطر:
    #     + ("" if _csp_strict(request.path) else "'unsafe-inline' ")
    # الـ"" الفاضية دي مع [^"]+ بتخلّي التزويج يزحلق: الأداة بتاخد
    # " if _csp_strict(request.path) else " على إنه نص، فتحط
    # 'else' و'if' و')' كأنهم مصادر CSP.
    parts = [p for p in re.findall(r'"([^"]*)"', block) if p.strip()]
    joined = ' '.join(parts)
    out = {}
    for chunk in re.split(r'(?=\b[a-z-]+-src\b|\bframe-ancestors\b|\bbase-uri\b|\bform-action\b)', joined):
        chunk = chunk.strip()
        if not chunk:
            continue
        bits = chunk.split()
        out[bits[0]] = set(bits[1:])
    return out


def main():
    csp = parse_csp()
    if csp is None:
        print('❌ مالقيتش CSP في app.py')
        return 1

    used = scan_sources()
    gaps = []

    print('=' * 60)
    print('  فحص CSP مقابل المصادر المستخدمة فعلاً')
    print('=' * 60)

    for directive in ('script-src', 'style-src', 'font-src', 'img-src'):
        allowed = csp.get(directive, set())
        wildcard = 'https:' in allowed or '*' in allowed
        needed = sorted(used.get(directive, set()))
        print(f'\n{directive}')
        if not needed:
            print('   (مفيش مصادر خارجية)')
            continue
        for origin in needed:
            ok = wildcard or origin in allowed
            print(f'   {"✅" if ok else "❌"} {origin}')
            if not ok:
                gaps.append((directive, origin))

    print('\n' + '=' * 60)
    if gaps:
        print(f'  ❌ {len(gaps)} مصدر هيتقفل:')
        for d, o in gaps:
            print(f'     {d}  ←  {o}')
        print('=' * 60)
        return 1
    print('  ✅ كل المصادر المستخدمة مسموح بيها')
    print('=' * 60)
    return 0


if __name__ == '__main__':
    sys.exit(main())
