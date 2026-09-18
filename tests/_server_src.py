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
