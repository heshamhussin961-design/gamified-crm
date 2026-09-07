# -*- coding: utf-8 -*-
"""
إخفاء بيانات التواصل عن غير مالك النظام.

طلب حسين (٧ سبتمبر ٢٠٢٦): الشاشات ما تعرضش داتا النظام لغير
المالك. أخطر داتا في الـCRM هي **أرقام العملاء** — دي اللي لو
اتسحبت بتمشي مع الموظف.

⚠️ **الإخفاء بيحصل في السيرفر مش في الواجهة.** لو الرقم اتبعت
للمتصفح وبس اتخفى بالـCSS، أي حد يفتح devtools أو ينسخ ردّ الشبكة
ياخد الليست كلها. اللي مابيوصلش المتصفح مايتسرّبش.

⚠️ **الرقم لسه لازم يشتغل.** زرار المكالمة والواتساب بيتبنوا من
الرقم الخام، فمن غير بديل الفريق بيقف تمامًا. البديل:
`/api/leads/<id>/contact` — بيرجّع رقم **ليد واحد** وقت الضغط،
وبيتسجّل في `admin_audit_log` باسم اللي فتحه. يعني السحب بالجملة
اتقفل، وكل كشف ليه أثر.

⚠️ **الافتراضي مطفي.** اتجرّب على الإنتاج يوم ٧ سبتمبر ٢٠٢٦، وحسين
قرر إن الأرقام والبيانات تبان للفريق عادي وإن المنع يبقى على
**التحميل** وحده (`downloads-guard.js` في الواجهة و
`require_data_owner` في السيرفر). الكود سايب هنا عشان لو الرأي
اتغيّر يبقى `MASK_CONTACTS=1` في `.env` وخلاص — من غير نشر.
"""
import os
import re

_DIGITS = re.compile(r'\D')


def masking_enabled() -> bool:
    # الافتراضي مطفي — شوف الشرح فوق.
    return (os.getenv('MASK_CONTACTS', '0') or '0').strip().lower() in ('1', 'true', 'yes')


def mask_phone(phone):
    """يسيب آخر ٣ أرقام بس: `+9715•••••234`.

    آخر تلاتة عن قصد — الموظف بيفرّق بيهم بين ليدين في القايمة من
    غير ما يقدر يركّب الرقم.
    """
    if not phone:
        return phone
    s = str(phone)
    digits = _DIGITS.sub('', s)
    if len(digits) <= 4:
        return '•' * len(digits)
    head = s[:4] if s.startswith('+') else ''
    return f'{head}{"•" * 5}{digits[-3:]}'


def mask_email(email):
    """`ah•••@gmail.com` — النطاق بيفضل عشان مصدر الليد يفضل باين."""
    if not email or '@' not in str(email):
        return email
    local, _, domain = str(email).partition('@')
    keep = local[:2] if len(local) > 2 else local[:1]
    return f'{keep}•••@{domain}'


def mask_row(row, fields=('phone', 'email')):
    """بيخفي الحقول في صف واحد، وبيسيب علامة تقول إنه متخفي."""
    if not isinstance(row, dict):
        return row
    touched = False
    for f in fields:
        if row.get(f):
            row[f] = mask_phone(row[f]) if f == 'phone' else mask_email(row[f])
            touched = True
    if touched:
        # الواجهة بتقرا العلم ده عشان تعرف إنها تطلب الرقم وقت
        # الضغط بدل ما تبني `tel:` من قيمة متخفية.
        row['contact_masked'] = True
    return row


def mask_rows(rows, fields=('phone', 'email')):
    for r in (rows or []):
        mask_row(r, fields)
    return rows
