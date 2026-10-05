"""لينك واتساب لكل موظف ولكل منصة — العميل اللي جاي من فيديو موظف بيروحله هو.

طلب حسين (٥ أكتوبر ٢٠٢٦، الياسمين): الموظفين بينزّلوا فيديوهات عادية على
إنستجرام/فيسبوك/تيك توك/سناب، والعملاء بييجوا من الكومنتات. كومنتات سناب ورسايل
تيك توك مالهاش ربط رسمي — فالحل اللي بيشتغل على **كل** المنصات: كل موظف عنده لينك
لكل منصة (يحطه في البايو أو يرد بيه على الكومنت). اللينك بيفتح واتساب الشركة برسالة
جاهزة فيها كود قصير، والسيستم لما يشوف الكود:
  • العميل الجديد بيتعمل ليد **باسم الموظف صاحب اللينك** ومصدره المنصة دي
  • العميل الموجود من غير صاحب بياخده الموظف
  • العميل اللي ليه صاحب بيفضل مع صاحبه (مفيش سرقة بلينك)

اللينك: /go/<كود الموظف>-<منصة>  ← 302 → wa.me/<رقم الشركة>?text=...
"""
import re
import secrets
from urllib.parse import quote

from flask import Blueprint, redirect, request

from core import db, error_response, logger, quiet, require_auth, success_response

bp = Blueprint('ref_links', __name__)

PLATFORMS = {
    'ig': ('instagram', 'إنستجرام'), 'fb': ('facebook', 'فيسبوك'), 'tt': ('tiktok', 'تيك توك'),
    'sc': ('snapchat', 'سناب شات'), 'yt': ('youtube', 'يوتيوب'), 'x': ('twitter', 'إكس'),
    'li': ('linkedin', 'لينكدإن'), 'web': ('website', 'الموقع'),
}
# الكود بيظهر للعميل في الرسالة — قصير ومفهوم: «كود ab3k-ig»
_CODE_RX = re.compile(r'كود\s*[:：]?\s*([a-z0-9]{4})-(' + '|'.join(PLATFORMS) + r')\b', re.I)


def _company_whatsapp():
    """رقم واتساب الشركة: الحساب المربوط بالـQR، وإلا COMPANY_WHATSAPP/COMPANY_PHONE."""
    import os
    with quiet('رقم واتساب الشركة'):
        r = db.table('wa_accounts').select('phone').eq('status', 'connected').limit(1).execute().data
        if r and r[0].get('phone'):
            return re.sub(r'\D', '', r[0]['phone'])
    return re.sub(r'\D', '', os.getenv('COMPANY_WHATSAPP') or os.getenv('COMPANY_PHONE') or '')


def code_for(employee_id):
    """كود الموظف (بيتعمل أول مرة ويفضل ثابت)."""
    row = (db.table('employee_ref_codes').select('code').eq('employee_id', employee_id)
           .limit(1).execute().data or [None])[0]
    if row:
        return row['code']
    for _ in range(5):
        code = ''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(4))
        try:
            db.table('employee_ref_codes').insert({'employee_id': employee_id, 'code': code}).execute()
            return code
        except Exception:
            logger.info('كود موظف متكرر — بنجرّب غيره')
    raise RuntimeError('ماقدرتش أعمل كود للموظف')


@bp.route('/api/me/ref-links', methods=['GET'])
@require_auth
def my_ref_links():
    code = code_for(request.user_id)
    base = request.host_url.rstrip('/')
    if base.startswith('http://') and not request.host.startswith(('localhost', '127.')):
        base = 'https://' + base[7:]          # ورا nginx الطلب بيوصل http — اللينك اللي بيتنشر لازم https
    return success_response({
        'code': code, 'whatsapp': _company_whatsapp() or None,
        'links': [{'platform': k, 'label': ar, 'url': f'{base}/go/{code}-{k}'} for k, (_, ar) in PLATFORMS.items()],
    })


@bp.route('/go/<ref>', methods=['GET'])
def go_whatsapp(ref):
    """اللينك اللي في البايو → واتساب الشركة برسالة جاهزة فيها الكود."""
    m = re.fullmatch(r'([a-z0-9]{4})-([a-z]{1,3})', (ref or '').lower())
    if not m or m.group(2) not in PLATFORMS:
        return error_response('لينك مش صحيح', 404)
    num = _company_whatsapp()
    if not num:
        return error_response('واتساب الشركة لسه مش متربط', 503)
    text = f'مرحبا، شفت الفيديو بتاعكم على {PLATFORMS[m.group(2)][1]} وعايز تفاصيل (كود {m.group(1)}-{m.group(2)})'
    return redirect(f'https://wa.me/{num}?text={quote(text)}', 302)


def claim_from_message(phone, body):
    """أول رسالة فيها كود موظف → الليد باسمه ومصدره المنصة. بيرجّع الموظف أو None."""
    m = _CODE_RX.search(body or '')
    if not m or not phone:
        return None
    code, plat = m.group(1).lower(), m.group(2).lower()
    row = (db.table('employee_ref_codes').select('employee_id').eq('code', code).limit(1).execute().data or [None])[0]
    if not row:
        return None
    emp = row['employee_id']
    from lead_upsert import clean_phone, find_existing, upsert_lead
    pc = clean_phone(phone)
    existing = find_existing(db, pc)
    if existing and existing.get('assigned_to') and existing['assigned_to'] != emp:
        return None                       # عميل ليه صاحب — اللينك مابيسرقهوش
    if existing:
        db.table('leads').update({'assigned_to': emp}).eq('id', existing['id']).execute()
    else:
        upsert_lead(db, {'phone': '+' + pc, 'phone_clean': pc, 'source': PLATFORMS[plat][0], 'status': 'new',
                         'quality': 'warm', 'assigned_to': emp,
                         'notes': f'جه من لينك الموظف على {PLATFORMS[plat][1]} (كود {code}-{plat})'})
    with quiet('إشعار الموظف بعميل من لينكه'):
        from core import send_push_to_employee
        send_push_to_employee(emp, '🎯 عميل جديد من لينكك',
                              f'عميل كلّم الشركة من لينكك على {PLATFORMS[plat][1]} — اتسجّل باسمك.', '/app/leads')
    return emp
