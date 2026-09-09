#!/usr/bin/env python3
"""
يبني docs/FULL_DOCUMENTATION.md بدمج كل ملفات التوثيق في ملف واحد.

الملف المدمج كان بيتعمل بالإيد وبيقدم بسرعة (فضل شهرين بيقول Phaser
و agent.html بعد ما الاتنين اتشالوا). السكريبت ده بيولّده من المصادر
عشان مايحصلش تاني.

    python scripts/build_full_docs.py

⚠️ متعدّلش docs/FULL_DOCUMENTATION.md بالإيد — عدّل المصدر وشغّل السكريبت.
"""

from __future__ import annotations

# كونسول ويندوز الافتراضي cp1252 — الرسايل العربية بترمي
# UnicodeEncodeError، فالسكربت كان بيبان كإنه فشل وهو خلّص شغله.
with __import__('contextlib').suppress(Exception):
    __import__('sys').stdout.reconfigure(encoding='utf-8', errors='replace')

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'docs' / 'FULL_DOCUMENTATION.md'

# (العنوان في الملف المدمج، المسار نسبةً لجذر المشروع)
SOURCES: list[tuple[str, str]] = [
    ('README', 'README.md'),
    ('خريطة المشروع (MAP)', 'MAP.md'),
    ('دليل التسليم (Handover)', 'docs/HANDOVER.md'),
    ('System Documentation', 'docs/SYSTEM_DOCUMENTATION.md'),
    ('User Guide', 'docs/USER_GUIDE.md'),
    ('Mobile App Guide', 'docs/MOBILE_APP_GUIDE.md'),
    ('AlSaeb Pixxi Clone Guide', 'docs/ALSAEB_PIXXI_CLONE_GUIDE.md'),
    ('Pixxi Structure Guide', 'docs/PIXXI_STRUCTURE_GUIDE.md'),
    ('Changelog V3', 'docs/CHANGELOG_V3.md'),
    ('WhatsApp QR Plan', 'docs/WHATSAPP_QR_PLAN.md'),
    ("What's New", 'docs/WHATS_NEW.md'),
    ('Bot Changes', 'docs/BOT_CHANGES.md'),
    # ⚠️ القايمة دي كانت واقفة عند يوليو ٢٠٢٦ — كل توثيق أغسطس
    # وسبتمبر مكانش داخل «المرجع الواحد» أصلاً. يعني الملف اللي
    # الغرض منه إنه يجمع كل حاجة كان ناقص أهم حاجة فيه.
    #
    # أي ملف توثيق جديد لازم يتضاف هنا، وإلا بيفضل بره المرجع
    # من غير ما حد ياخد باله.
    ('الشغل اللي لسه فاضل', 'docs/WORK_REMAINING.md'),
    ('سجل التغييرات — سبتمبر ٢٠٢٦', 'docs/CHANGELOG_2026_09.md'),
    ('تشديد الأمان — ٧ سبتمبر', 'docs/HARDENING_2026_09_07.md'),
    ('مراجعة الوكيل — ١١ أغسطس', 'docs/AGENT_AUDIT_2026_08_11.md'),
    ('مراجعة الأداء — ١٠ أغسطس', 'docs/PERF_AUDIT_2026_08_10.md'),
    ('سياسة الأمان', 'SECURITY.md'),
    ('الشغل من أي مكان', 'REMOTE_SETUP.md'),
    ('Gateway README', 'gateway/README.md'),
    ('Mobile README', 'apps/mobile/README_البناء.md'),
    ('Desktop README', 'apps/desktop/README.md'),
]


def anchor(title: str) -> str:
    """رابط داخلي بأسلوب GitHub — بيسيب العربي زي ما هو."""
    keep = [c for c in title.lower() if c.isalnum() or c in ' -_']
    return ''.join(keep).strip().replace(' ', '-')


def demote_headings(text: str) -> str:
    """
    ينزّل كل العناوين مستوى واحد عشان `#` بتاع المصدر مايتعارضش مع
    `#` بتاع القسم في الملف المدمج. بيتخطى بلوكات الكود عشان
    التعليقات (`# install`) ماتتلخبطش كعناوين.
    """
    out, in_fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith('```'):
            in_fence = not in_fence
        if not in_fence and line.startswith('#'):
            line = '#' + line
        out.append(line)
    return '\n'.join(out)


def main() -> int:
    missing = [p for _, p in SOURCES if not (ROOT / p).exists()]
    if missing:
        print('ملفات مصدر ناقصة:', ', '.join(missing), file=sys.stderr)
        return 1

    parts = [
        '# AlSaeb CRM — Full Documentation',
        '',
        '> ملف مدمج بيجمع كل توثيق المشروع في مرجع واحد.',
        f'> **متولّد آلياً** بـ `scripts/build_full_docs.py` في {date.today().isoformat()}.',
        '> متعدّلوش بالإيد — عدّل الملف المصدر وشغّل السكريبت تاني.',
        '',
        '---',
        '',
        '## Table of Contents',
        '',
    ]
    parts += [f'{i}. [{t}](#{anchor(t)})' for i, (t, _) in enumerate(SOURCES, 1)]

    for title, rel in SOURCES:
        body = (ROOT / rel).read_text(encoding='utf-8').rstrip()
        parts += [
            '',
            '---',
            '',
            f'# {title}',
            '',
            f'> *المصدر: `{rel}`*',
            '',
            demote_headings(body),
        ]

    OUTPUT.write_text('\n'.join(parts) + '\n', encoding='utf-8')
    lines = len(OUTPUT.read_text(encoding='utf-8').splitlines())
    print(f'اتكتب {OUTPUT.relative_to(ROOT)} — {len(SOURCES)} مصدر، {lines} سطر.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
