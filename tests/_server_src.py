"""
مصدر السيرفر كله كنص واحد — للاختبارات اللي بتفتّش في الكود نفسه.

⚠️ **ليه الملف ده موجود**
────────────────────────
١٣ ملف اختبار كانوا بيعملوا `open('app.py').read()` ويدوّروا جوّاه على
دالة أو نمط. ساعة ما `app.py` اتقسّم (١٨ سبتمبر ٢٠٢٦) والدوال اتنقلت
لـ`modules/`، الاختبارات دي بقت بين حالتين، والاتنين وحشين:

  • **تقع** بـ«مالقيتش الدالة» — على كود سليم تمامًا.
  • أو أسوأ: **تعدّي وهي عامية.** اختبار زي «مفيش `X` في المسار
    ده» بيعدّي دايمًا لو مابقاش شايف المسار أصلاً.

الحالة التانية مابتبانش. عشان كده كل الاختبارات دي بتقرا من هنا:
`app.py` + `core.py` + كل `modules/*.py`، فالدالة بتتلاقي مهما
اتنقلت.

⚠️ لو هتكتب اختبار جديد بيفتّش في كود السيرفر، استخدم `server_src()`
مش `open('app.py')`.
"""
import glob
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def server_files():
    """الملفات اللي فيها مسارات ومنطق السيرفر."""
    return ([os.path.join(ROOT, 'app.py'), os.path.join(ROOT, 'core.py')]
            + sorted(glob.glob(os.path.join(ROOT, 'modules', '*.py'))))


def server_src():
    """كل ملفات السيرفر في نص واحد — بيتفسّر كموديول بايثون سليم."""
    parts = []
    for path in server_files():
        with open(path, encoding='utf-8') as fh:
            parts.append(fh.read())
    return '\n\n'.join(parts)


def server_fn(name):
    """
    مصدر دالة واحدة بالاسم — أيًا كان الملف اللي هي فيه.

    ⚠️ بديل `inspect.getsource(app.X)`: ده بيقع أول ما `X` تتنقل لوحدة
    تانية، رغم إن الكود سليم.

    ⚠️ وبديل `re.search(r"أول نمط كذا(.*?)نمط تاني", server_src())` — ده
    كان بيعدّي بالصدفة: طول ما كل حاجة في `app.py` كان «أول ظهور» هو
    الدالة الصح. بعد التقسيم، أول ظهور بقى في ملف تاني خالص، والنمط
    غير الجشِع كان بيجري ١٢ ألف حرف لحد ما يلاقي نهايته في دالة
    مالهاش علاقة. التدوير **جوّه الدالة بالاسم** بيقفل الباب ده.
    """
    import ast
    for path in server_files():
        with open(path, encoding='utf-8') as fh:
            src = fh.read()
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                return ast.get_source_segment(src, node)
    raise AssertionError('مالقيتش الدالة %s في أي ملف سيرفر' % name)
