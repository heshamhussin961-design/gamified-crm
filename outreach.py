"""
📣 AL SAEB CRM — Bulk WhatsApp Outreach Engine
===============================================
يحصد كل الأرقام اللي اتواصلت مع البيزنس قبل كده ويضمن إنها موجودة كـ leads،
وبعدين يبعتلهم رسالة تواصل جماعي **بقالب معتمد من Meta** (template) على باتشات
مع سقف يومي، وبيكمّل من حيث وقف (resumable) لحد ما يخلّص كل الأرقام.

⚠️ مهم: واتساب الرسمي مابيسمحش تسحب أرقام جهات الاتصال من تطبيق الواتس مباشرة،
والرسائل خارج نافذة الـ24 ساعة لازم تكون قالب معتمد، وإلا بترفض وممكن الرقم يتحظر.
عشان كده المحرّك ده بيبعت بالقوالب بس، وبيتتبّع التقدّم في جدول bot_outreach
عشان مايبعتش لنفس الرقم مرتين بنفس الحملة.
"""

import contextlib
import logging
from datetime import datetime

from lead_upsert import upsert_lead

logger = logging.getLogger(__name__)


def _clean(phone: str) -> str:
    return (phone or '').lstrip('+').replace(' ', '').replace('-', '')


# ═══════════════════════════════════════════════════════════════
# 1) حصاد الأرقام: ضمان إن كل رقم اتواصل قبل كده موجود كـ lead
# ═══════════════════════════════════════════════════════════════

def harvest_numbers(supabase, limit: int = 20000) -> dict:
    """
    يجمع كل الأرقام المعروفة (من المحادثات والرسائل) ويتأكد إن كل رقم
    موجود كـ lead في الـ CRM. بيرجّع {harvested_new, scanned}.
    """
    seen = set()
    scanned = 0

    # الأرقام الموجودة بالفعل كـ leads
    existing = set()
    with contextlib.suppress(Exception):
        rows = supabase.table('leads').select('phone_clean').limit(limit).execute().data or []
        existing = {_clean(r.get('phone_clean')) for r in rows if r.get('phone_clean')}

    # من bot_conversations (فيها الرقم مباشرة)
    with contextlib.suppress(Exception):
        rows = supabase.table('bot_conversations').select('whatsapp_number').limit(limit).execute().data or []
        for r in rows:
            ph = _clean(r.get('whatsapp_number'))
            scanned += 1
            if ph:
                seen.add(ph)

    new_phones = [p for p in seen if p and p not in existing]
    harvested = 0
    # ⚠️ `existing` اتبنت في ذاكرة العملية دي. لو حد ضاف ليد وإحنا
    # بنلف — أو لو الصفحة اتقطعت في النص — الرقم بيعدّي. الفحص في
    # `upsert_lead` بيبص في قاعدة البيانات نفسها لحظة الإضافة.
    for ph in new_phones:
        with contextlib.suppress(Exception):
            _lead, _new = upsert_lead(supabase, {
                'phone': ph, 'phone_clean': ph,
                'source': 'whatsapp_harvest', 'status': 'new',
                'quality': 'warm', 'imported_from': 'harvest',
                'last_contact_at': datetime.utcnow().isoformat(),
            })
            if _new:
                harvested += 1

    return {'harvested_new': harvested, 'scanned': scanned, 'existing': len(existing)}


# ═══════════════════════════════════════════════════════════════
# 2) محرّك التواصل الجماعي (resumable, template-only)
# ═══════════════════════════════════════════════════════════════

def _already_sent_phones(supabase, template_name: str, cap: int = 50000) -> set:
    out = set()
    with contextlib.suppress(Exception):
        rows = supabase.table('bot_outreach').select('phone').eq(
            'template', template_name
        ).limit(cap).execute().data or []
        out = {_clean(r.get('phone')) for r in rows if r.get('phone')}
    return out


def run_bulk_outreach(supabase, send_fn, template_name: str, language: str = 'ar',
                      daily_cap: int = 1000, variables_fn=None) -> dict:
    """
    يبعت قالب التواصل لكل الـ leads اللي لسه ماتبعتلهمش في الحملة دي،
    بحد أقصى daily_cap في المرة الواحدة (شغّلها يومياً لحد ما تخلّص).

    Args:
        send_fn(phone, template_name, language, variables) -> dict {ok: bool, ...}
        template_name: اسم القالب المعتمد من Meta
        daily_cap: أقصى عدد رسائل في التشغيلة دي (احترام حدود واتساب)
        variables_fn(lead) -> list | None: قيم متغيرات القالب لكل lead (اختياري)

    Returns: {sent, failed, skipped_done, remaining}
    """
    if not template_name:
        return {'error': 'template_name مطلوب — لازم قالب معتمد من Meta', 'sent': 0}

    sent = failed = 0
    done = _already_sent_phones(supabase, template_name)

    # هات leads نشطين
    leads = []
    with contextlib.suppress(Exception):
        leads = supabase.table('leads').select(
            'id, phone, phone_clean, name'
        ).eq('is_active', True).limit(max(daily_cap * 5, 5000)).execute().data or []

    targets = []
    for ld in leads:
        ph = _clean(ld.get('phone_clean') or ld.get('phone'))
        if ph and ph not in done:
            targets.append((ph, ld))
        if len(targets) >= daily_cap:
            break

    for ph, ld in targets:
        variables = None
        if variables_fn:
            with contextlib.suppress(Exception):
                variables = variables_fn(ld)
        try:
            res = send_fn(ph, template_name, language, variables)
        except Exception as e:
            res = {'ok': False, 'error': str(e)}
        ok = bool(res and res.get('ok'))
        with contextlib.suppress(Exception):
            supabase.table('bot_outreach').insert({
                'phone': ph, 'template': template_name,
                'status': 'sent' if ok else 'failed',
                'sent_at': datetime.utcnow().isoformat(),
            }).execute()
        if ok:
            sent += 1
        else:
            failed += 1

    remaining = max(0, len(leads) - len(done) - sent - failed)
    return {'sent': sent, 'failed': failed, 'skipped_done': len(done), 'remaining': remaining}
