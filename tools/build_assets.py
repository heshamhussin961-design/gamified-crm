#!/usr/bin/env python3
"""
دمج ملفات الـJS/CSS الصغيّرة في حزم — خطوة بناء واحدة قبل الدوكر.

المشكلة: `admin.html` كانت بتحمّل ٤٣ ملف وقت فتح الصفحة، ٣٣ منهم أصغر
من ٥ كيلوبايت. الحجم المجموع تافه، بس كل ملف رحلة ذهاب وعودة كاملة —
وده هو التأخير اللي بيتحسّ على موبايل بشبكة ضعيفة، مش الحجم.

القايمة كلها في `static/bundles.json` — القالب بيقرا منها وده بيقرا
منها، فمفيش احتمال إن الاتنين يختلفوا.

الاستخدام:
    python3 tools/build_assets.py            # ابنِ الحزم
    python3 tools/build_assets.py --clean    # امسحها (رجوع لوضع التطوير)

لو الحزم مش موجودة، القالب بيرجع تلقائيًا للملفات المنفصلة — فنسيان
تشغيل السكربت بيبطّأ الصفحة، مابيكسرهاش.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, 'static', 'bundles.json')


def _abs(web_path):
    """/static/js/x.js → المسار الفعلي على القرص."""
    return os.path.join(ROOT, web_path.lstrip('/').replace('/', os.sep))


def load_bundles():
    with open(MANIFEST, encoding='utf-8') as fh:
        data = json.load(fh)
    return {k: v for k, v in data.items() if not k.startswith('_')}


def clean():
    for name, spec in load_bundles().items():
        out = _abs(spec['out'])
        if os.path.exists(out):
            os.remove(out)
            print(f'🗑  {name}: اتمسحت {spec["out"]}')
    print('✅ رجعنا لوضع الملفات المنفصلة')


def build():
    bundles = load_bundles()
    missing = []
    total_before = 0

    for name, spec in bundles.items():
        parts = []
        for web in spec['files']:
            path = _abs(web)
            if not os.path.exists(path):
                missing.append(web)
                continue
            with open(path, encoding='utf-8') as fh:
                src = fh.read()
            total_before += len(src.encode('utf-8'))
            # ⚠️ الفاصلة المنقوطة ضرورية: ملف بينتهي من غير `;` بيلتحم
            # بأول سطر في اللي بعده ويبوّظ الاتنين. في ملفات منفصلة
            # المتصفح بيفصلهم لوحده — في حزمة واحدة إحنا اللي لازم نفصل.
            sep = ';\n' if spec['out'].endswith('.js') else '\n'
            parts.append(f'/* ── {web} ── */\n{src}{sep}')

        if missing:
            print('❌ ملفات مش موجودة — البناء اتوقف:', file=sys.stderr)
            for m in missing:
                print(f'   {m}', file=sys.stderr)
            # الوقوف هنا مقصود. حزمة ناقصة ملف بتشتغل من غير أي خطأ
            # ظاهر، والميزة اللي جوّه الملف الناقص بتختفي في صمت.
            sys.exit(1)

        out = _abs(spec['out'])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        body = ''.join(parts)
        with open(out, 'w', encoding='utf-8') as fh:
            fh.write(body)
        print(f'📦 {name}: {len(spec["files"])} ملف → {spec["out"]} '
              f'({len(body.encode("utf-8")) // 1024} ك)')

    n_files = sum(len(s['files']) for s in bundles.values())
    print(f'✅ {n_files} طلب → {len(bundles)} طلب '
          f'(الحجم زي ما هو: {total_before // 1024} ك)')


if __name__ == '__main__':
    if '--clean' in sys.argv:
        clean()
    else:
        build()
