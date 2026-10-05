"""
ليدز Property Finder / Bayut / Dubizzle بتدخل السيستم لوحدها — ومنقولة من برق (٥ أكتوبر ٢٠٢٦).

⚠️ الإضافة هنا عن نسخة برق: **العميل بيروح للموظف صاحب الإعلان.** كل موظف بيحوّل إيميلات
البوابات بتاعته للإنبوكس ده، فبنعرف صاحبه من: إيميل الوكيل/اسمه جوّه الإشعار، أو مين حوّل
الإيميل (X-Forwarded-For / To). من غير تطابق → بيتوزّع عادي.

الطريقين:
  ١) **الإيميل (شغال من أول يوم):** المواقع دي بتبعت إيميل لكل ليد. المكتب
     يعمل Forward تلقائي من إيميله للإنبوكس المربوط ببرق، وبرق بيقرا كل
     ساعة/٥ دقايق، ويطلّع الاسم والرقم والإيميل والرسالة والإعلان، ويضيف الليد
     (بفحص التكرار)، ويبلّغ.
  ٢) **الربط الرسمي (API/Webhook):** لو المكتب عنده API من البوابة، الدفع بيروح
     على `/webhook/lead/<campaign_id>?key=` الموجود أصلًا (source = propertyfinder…).

مفيش رد أوتوماتيك على الليد من هنا — ده قرار مستقل (يوسف واقف بطلب حسين).
"""
import email
import imaplib
import json
import logging
import os
import re
from datetime import datetime, timedelta
from email.header import decode_header, make_header

logger = logging.getLogger('alsaeb')

PORTALS = {
    'propertyfinder': ('propertyfinder', 'بروبرتي فايندر'),
    'bayut': ('bayut', 'بيوت'),
    'dubizzle': ('dubizzle', 'دوبيزل'),
    'houza': ('houza', 'هوزا'),
}
_SEEN_KEY = 'portal_leads_seen'


def _dec(v):
    try:
        return str(make_header(decode_header(v or '')))
    except Exception:
        logger.debug('هيدر مش مفهوم', exc_info=True)
        return v or ''


def _portal_of(frm: str, subject: str) -> str | None:
    s = f'{frm} {subject}'.lower()
    for k in PORTALS:
        if k in s:
            return k
    return None


def _body(msg) -> str:
    parts = msg.walk() if msg.is_multipart() else [msg]
    html = ''
    for p in parts:
        try:
            t = (p.get_payload(decode=True) or b'').decode(p.get_content_charset() or 'utf-8', 'ignore')
        except Exception:
            logger.debug('جزء من الإيميل مااتقريش', exc_info=True)
            continue
        if p.get_content_type() == 'text/plain' and t.strip():
            return t
        if p.get_content_type() == 'text/html' and not html:
            html = re.sub(r'<[^>]+>', ' ', re.sub(r'(?is)<(script|style).*?</\1>', ' ', t))
    return re.sub(r'[ \t]+', ' ', html)


def parse_lead(portal: str, subject: str, body: str) -> dict | None:
    """يطلّع بيانات الليد من إيميل البوابة. بالذكاء الاصطناعي، وبيرجع للـregex لو فشل."""
    import ai_client
    prompt = ('ده إيميل إشعار بعميل جديد من موقع عقارات. طلّع JSON بالمفاتيح دي بس: '
              'name, phone (بالصيغة الدولية لو ممكن), email, message (كلام العميل), '
              'listing_ref (رقم/مرجع الإعلان), listing_title, price, area, '
              'agent_name و agent_email (الوكيل/الموظف اللي الإعلان باسمه لو مذكور). '
              'اللي مش موجود خليه null. ماتخترعش أي قيمة. لو الإيميل مش عن عميل جديد رجّع {"not_lead": true}.\n\n'
              f'العنوان: {subject}\n\n{body[:5000]}')
    data = {}
    try:
        raw = ai_client.generate_text(prompt, max_tokens=500, json_mode=True, temperature=0) or '{}'
        data = json.loads(re.search(r'\{.*\}', raw, re.S).group(0))
    except Exception:
        logger.warning('تحليل إيميل %s بالذكاء الاصطناعي فشل — regex', portal, exc_info=True)
    if data.get('not_lead'):
        return None
    if not data.get('phone'):
        m = re.search(r'(\+?971[\s-]?\d[\d\s-]{7,}|0?5\d[\s-]?\d{3}[\s-]?\d{4})', body)
        data['phone'] = m.group(1) if m else None
    if not data.get('email'):
        m = re.search(r'[\w.+-]+@(?!.*(propertyfinder|bayut|dubizzle))[\w-]+\.[\w.-]+', body)
        data['email'] = m.group(0) if m else None
    if not data.get('phone') and not data.get('email'):
        return None
    return data


def _norm_phone(p):
    d = re.sub(r'\D', '', str(p or ''))
    if d.startswith('00'):
        d = d[2:]
    if d.startswith('05') and len(d) == 10:
        d = '971' + d[1:]
    if d.startswith('5') and len(d) == 9:
        d = '971' + d
    return ('+' + d) if len(d) >= 9 else None


def _owner_for(db, data: dict, headers: str):
    """الموظف صاحب الإعلان: إيميله أو اسمه في الإشعار، أو إيميله في هيدرز التحويل."""
    emps = db.table('employees').select('id, full_name, email').eq('is_active', True).execute().data or []
    hay = ' '.join(str(x or '') for x in (data.get('agent_email'), headers)).lower()
    for e in emps:
        if e.get('email') and e['email'].lower() in hay:
            return e['id']
    name = (data.get('agent_name') or '').strip().lower()
    if len(name) >= 3:
        for e in emps:
            fn = (e.get('full_name') or '').strip().lower()
            if fn and (fn in name or name in fn):
                return e['id']
    return None


def save_lead(db, portal: str, data: dict, headers: str = '') -> dict:
    from lead_upsert import upsert_lead
    src, label = PORTALS[portal]
    note = ' · '.join(x for x in [
        f"إعلان: {data.get('listing_title')}" if data.get('listing_title') else '',
        f"مرجع: {data.get('listing_ref')}" if data.get('listing_ref') else '',
        f"سعر: {data.get('price')}" if data.get('price') else '',
        f"منطقة: {data.get('area')}" if data.get('area') else '',
    ] if x)
    row = {'name': (data.get('name') or '')[:120] or None, 'phone': _norm_phone(data.get('phone')),
           'email': data.get('email'), 'source': src, 'industry': 'real_estate',
           'preferred_location': data.get('area'), 'notes': (data.get('message') or '')[:1000] or None}
    owner_emp = _owner_for(db, data, headers)
    if owner_emp:
        row['assigned_to'] = owner_emp
    row = {k: v for k, v in row.items() if v}
    lead, created = upsert_lead(db, row)
    if lead and created and owner_emp:
        try:
            from core import send_push_to_employee
            send_push_to_employee(owner_emp, f'🏠 عميل جديد من {label}',
                                  f"{row.get('name') or ''} {row.get('phone') or ''} — على إعلانك", '/app/leads')
        except Exception:
            logger.warning('إشعار صاحب الإعلان فشل', exc_info=True)
    if lead and (data.get('message') or note):
        try:
            owner = (db.table('employees').select('id').eq('role', 'owner').limit(1).execute().data or [{}])[0].get('id')
            if owner:
                db.table('lead_notes').insert({'lead_id': lead['id'], 'employee_id': owner, 'note_text': (
                    f'🏠 ليد من {label}' + (f' — {note}' if note else '')
                    + (f'\nرسالة العميل: {data["message"]}' if data.get('message') else ''))[:2000]}).execute()
        except Exception:
            logger.warning('ملاحظة ليد البوابة ماتسجّلتش', exc_info=True)
    return {'lead_id': (lead or {}).get('id'), 'created': created, 'portal': portal, 'name': row.get('name'),
            'owner': owner_emp,
            'phone': row.get('phone')}


def poll(db, alert=None, days: int = 2) -> dict:
    """يقرا الإنبوكس المربوط ويضيف ليدز البوابات الجديدة."""
    from core import get_setting, set_setting
    user = os.getenv('PORTAL_LEADS_USER') or os.getenv('SMTP_USER')
    pw = os.getenv('PORTAL_LEADS_PASS') or os.getenv('SMTP_PASS')
    if not (user and pw):
        return {'skipped': 'no_mailbox'}
    seen = set(get_setting(_SEEN_KEY, []) or [])
    since = (datetime.now() - timedelta(days=days)).strftime('%d-%b-%Y')
    added, dup, checked = [], 0, 0
    m = imaplib.IMAP4_SSL('imap.gmail.com', timeout=30)
    try:
        m.login(user, pw)
        m.select('INBOX', readonly=True)
        _, d = m.search(None, f'(SINCE {since})')
        for num in (d[0].split() if d and d[0] else [])[-300:]:
            _, h = m.fetch(num, '(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT MESSAGE-ID X-FORWARDED-FOR TO DELIVERED-TO)])')
            hdr = email.message_from_bytes(next((t[1] for t in h if isinstance(t, tuple)), b''))
            mid = (hdr.get('Message-ID') or '').strip() or num.decode()
            if mid in seen:
                continue
            frm, subj = _dec(hdr.get('From')), _dec(hdr.get('Subject'))
            portal = _portal_of(frm, subj)
            if not portal:
                continue
            seen.add(mid)
            checked += 1
            _, b = m.fetch(num, '(BODY.PEEK[])')
            msg = email.message_from_bytes(next((t[1] for t in b if isinstance(t, tuple)), b''))
            # Forward: البوابة جوه نص الإيميل مش في الـFrom
            data = parse_lead(portal, subj, _body(msg))
            if not data:
                continue
            hdrs = ' '.join(_dec(hdr.get(k)) for k in ('X-Forwarded-For', 'To', 'Delivered-To'))
            # الإيميل المحوَّل يدوي: «---------- Forwarded message --------- To: eltayeb@…» جوّه النص
            res = save_lead(db, portal, data, hdrs + ' ' + _body(msg)[:3000])
            if res.get('created'):
                added.append(res)
                if alert:
                    alert(f"🏠 ليد جديد من {PORTALS[portal][1]}: {res.get('name') or ''} {res.get('phone') or ''}"
                          + (f" — «{(data.get('message') or '')[:120]}»" if data.get('message') else ''))
            else:
                dup += 1
    finally:
        set_setting(_SEEN_KEY, list(seen)[-3000:])
        try:
            m.logout()
        except Exception:
            logger.debug('imap logout', exc_info=True)
    return {'checked': checked, 'added': len(added), 'duplicates': dup}
