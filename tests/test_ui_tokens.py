"""
توكنات الواجهة — مصدر واحد للحقيقة.

**المشكلة اللي بيحلها:**
كان فيه **نظامين ألوان** شغالين مع بعض في نفس الملف: `--primary`
و`--color-primary`. تغيير لون الهوية كان محتاج تعديل في المكانين،
ونسيان واحد فيهم بيسيب نص الصفحات بلون قديم — وده سبب مباشر لاختلاف
شكل الصفحات عن بعضها.

الحل مش مسح القديم (مستعمَل في مئات الأماكن)، الحل إنه **يشتق** من
الجديد بقيمة احتياطية = القيمة الحالية بالظبط. مصدر واحد من غير أي
تغيير في الشكل.
"""

import os
import re

HTML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    'templates', 'admin.html')


def _src():
    return open(HTML, encoding='utf-8').read()


def _root_block(src):
    """كتلة :root الأساسية (اللي فيها التوكنات القديمة)."""
    i = src.index('--primary:')
    return src[src.rindex(':root', 0, i):src.index('}', i)]


def test_legacy_tokens_derive_from_color_tokens():
    """
    ⚠️ لو رجع حد وحطّ قيمة ثابتة هنا، يرجع نظامين ألوان تاني
    والصفحات تفترق في الشكل من غير ما حد يفهم ليه.
    """
    block = _root_block(_src())
    for token in ('--primary', '--secondary', '--accent', '--success',
                  '--danger', '--warning', '--bg-deep', '--bg-card',
                  '--bg-surface', '--border', '--text', '--text-muted'):
        m = re.search(re.escape(token) + r':\s*([^;]+);', block)
        assert m, f'{token} مش موجود'
        assert m.group(1).strip().startswith('var(--color-'), (
            f'{token} لازم يشتق من --color-* مش قيمة ثابتة: {m.group(1)}')


def test_every_legacy_token_has_a_fallback():
    """
    القيمة الاحتياطية هي ضمانة إن الشكل مايتغيّرش لو `--color-*`
    مش متعرّف. من غيرها التغيير ده كان هيبقى مقامرة.
    """
    block = _root_block(_src())
    for m in re.finditer(r'--[\w-]+:\s*var\(--color-[\w-]+([^)]*)\)', block):
        assert m.group(1).strip().startswith(','), (
            f'مفيش قيمة احتياطية: {m.group(0)}')


def test_body_font_uses_the_token():
    """الخط كان مكتوب بالاسم في 5 أماكن بترتيب مختلف كل مرة."""
    src = _src()
    assert '--font-body:' in src
    assert 'font-family: var(--font-body' in src
