"""
modules/messaging.py — اتفصلت من app.py.

الأقسام المنقولة:
  • WHATSAPP INBOUND WEBHOOK
  • BOT FOLLOW-UPS & ANALYTICS
  • WHATSAPP via QR (Baileys gateway)
  • SMS NOTIFICATIONS

مفيش أي تغيير في السلوك — نفس المسارات ونفس الردود.
"""

from datetime import datetime, timedelta
import os

from flask import Blueprint, request

import contextlib
import hashlib
import hmac

import ai_client
import sms_client
from lead_upsert import clean_phone, upsert_lead
import wa_gateway
import whatsapp_client
from core import (
    XP_CONFIG,
    hidden_lead_owner_ids,
    logger,
    send_push_to_employee,
    fire_webhooks,
    db,
    supabase,
    success_response,
    error_response,
    require_auth,
    check_role,
    audit_log,
    rate_limit,
    require_permission,
    _my_role,
    quiet,
    _client_ip,
)

bp = Blueprint('messaging', __name__)


# ═══════════════════════════════════════════════════════════════════
#  حارس أسرار الكرون — بيفشل **مقفول**
# ═══════════════════════════════════════════════════════════════════
#
# ⚠️ الشكل اللي كان هنا كان بيفشل **مفتوح**:
#
#     secret = os.getenv('CRON_SECRET', '')
#     if secret and request.headers.get('X-Cron-Secret', '') != secret:
#         return error_response('forbidden', 403)
#
# لو `CRON_SECRET` مش متظبط في البيئة، `secret` بيبقى نص فاضي =
# قيمة كاذبة، فالشرط كله بيتخطى **والمسار يبقى مفتوح على النت**.
# يعني السر الناقص مابيقفلش المسار — بيلغي الحراسة أصلاً.
#
# التلات مسارات اللي كانت كده بيبعتوا واتساب جماعي:
#   /api/bot/followups/run   — متابعة كل المحادثات الساكتة
#   /api/escalations/run     — تذكير كل الموظفين
#   /api/bot/outreach/run    — تواصل جماعي، و`daily_cap` من البودي
#
# يعني أي حد على النت كان يقدر يفضّي رصيد الواتساب ويجيب حظر من
# ميتا على رقم الشركة — من غير أي توثيق.
#
# النمط الصح موجود في app.py من الأصل (`if not secret: return error`)
# — الموديولات هي اللي ماخدتش نفس التصحيح وقت الفصل.
#
# المقارنة بـ`compare_digest` مش بـ`!=`: المقارنة العادية بتقف عند
# أول بايت مختلف، فزمن الرد بيسرّب طول البادئة الصحيحة.

def _cron_denied():
    """
    بيرجّع رد رفض لو الطلب مش من الكرون، أو `None` لو مسموح.

    الاستخدام:
        denied = _cron_denied()
        if denied:
            return denied
    """
    secret = os.getenv('CRON_SECRET', '')
    if not secret:
        # سر ناقص = المسار مقفول، مش مفتوح.
        #
        # الرد 403 زي باقي حراس الكرون في app.py — نفس الرقم اللي
        # `test_backup_alert.py::test_rejects_when_secret_not_configured`
        # بيثبّته. الرد مابيفرّقش بين «سر غلط» و«سر ناقص» عن قصد،
        # عشان كده اللوج تحت صريح: اللي بيشغّل الكرون بيلاقي السبب
        # هناك بدل ما يدوّر في 403 غامضة.
        logger.error('CRON_SECRET مش متظبط — المسار %s مقفول', request.path)
        return error_response('forbidden', 403)
    if not hmac.compare_digest(request.headers.get('X-Cron-Secret') or '',
                               secret):
        return error_response('forbidden', 403)
    return None

# إعدادات ودوال خاصة بالمراسلة (اتنقلت من app.py — مكانها الطبيعي هنا)
FB_VERIFY_TOKEN = os.getenv('FB_VERIFY_TOKEN', 'alsaeb_crm_verify')
WHATSAPP_APP_SECRET = os.getenv('WHATSAPP_APP_SECRET', '')

def verify_whatsapp_signature(raw_body: bytes, signature_header: str) -> bool:
    """
    تحقق من صحة توقيع Meta على الـ webhook.
    Meta بتبعت X-Hub-Signature-256: sha256=<hex>
    """
    if not WHATSAPP_APP_SECRET or not signature_header:
        return False
    try:
        prefix, hex_sig = signature_header.split('=', 1)
    except ValueError:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:59)', exc_info=True)
        return False
    if prefix != 'sha256':
        return False
    expected = hmac.new(
        WHATSAPP_APP_SECRET.encode('utf-8'),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    # المقارنة بالبايتات: `compare_digest` بترمي TypeError على نص
    # غير ASCII، والهيدر ده كله من المهاجم. بالبايتات الطول
    # المختلف بيرجّع False عادي من غير استثناء يطلّع 500.
    return hmac.compare_digest(
        expected.encode(), hex_sig.encode('utf-8', 'replace'))


# (audit_log + rate_limit moved up near check_role for import-time availability)

# ==================== WHATSAPP INBOUND WEBHOOK ====================

def _is_bot_conversation_active(phone: str) -> bool:
    """Check if there's an active bot conversation (not yet handed off) for this phone."""
    try:
        r = db.table('bot_conversations').select('state').eq(
            'whatsapp_number', phone
        ).order('created_at', desc=True).limit(1).execute()
        if not r.data:
            return False
        return (r.data[0].get('state') or '') == 'active'
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:84)', exc_info=True)
        return False


def _auto_create_lead_from_whatsapp(phone_clean: str, msg: dict) -> dict | None:
    """
    إنشاء ليد جديد تلقائي لما رقم مش موجود يبعت رسالة واتساب.
    بيكتشف لو جاي من إعلان (Click-to-WhatsApp) ويربطه بالحملة.
    """
    try:
        referral = msg.get('referral') or {}
        profile_name = msg.get('profile_name') or None

        # تحديد المصدر والحملة
        source = 'whatsapp'
        ad_campaign_id = None
        utm_source = None
        utm_medium = None
        utm_campaign = None
        quality = 'warm'  # جاي من واتساب = مهتم

        # لو جاي من إعلان (Click-to-WhatsApp ad)
        if referral.get('source_type') == 'ad' or referral.get('source_id'):
            source = 'instagram_click_to_whatsapp'
            utm_source = 'instagram'
            utm_medium = 'paid'
            utm_campaign = referral.get('headline') or referral.get('body') or None
            quality = 'hot'  # جاي من إعلان وبادر بالتواصل = ساخن

            # حاول تلاقي الحملة من platform_campaign_id أو من الاسم
            source_id = referral.get('source_id', '')
            if source_id:
                camp = db.table('ad_campaigns').select('id').eq(
                    'platform_campaign_id', source_id
                ).limit(1).execute()
                if camp.data:
                    ad_campaign_id = camp.data[0]['id']

            # لو ما لقيناش بالـ ID، جرب بالـ headline
            if not ad_campaign_id and referral.get('headline'):
                camp = db.table('ad_campaigns').select('id').ilike(
                    'name', f"%{referral['headline'][:50]}%"
                ).limit(1).execute()
                if camp.data:
                    ad_campaign_id = camp.data[0]['id']

            # لو لسه ما لقيناش، جرب أي حملة Instagram نشطة
            if not ad_campaign_id:
                camp = db.table('ad_campaigns').select('id').eq(
                    'platform', 'instagram'
                ).eq('status', 'active').order('created_at', desc=True).limit(1).execute()
                if camp.data:
                    ad_campaign_id = camp.data[0]['id']

        # إنشاء الليد
        row = {
            'phone': phone_clean,
            'phone_clean': phone_clean,
            'name': profile_name,
            'source': source,
            'status': 'new',
            'quality': quality,
            'ad_campaign_id': ad_campaign_id,
            'utm_source': utm_source,
            'utm_medium': utm_medium,
            'utm_campaign': utm_campaign,
            'imported_from': 'whatsapp_auto',
            'last_contact_at': datetime.utcnow().isoformat(),
            'contact_count': 0,
        }

        # ⚠️ الدالة بتتنده لما رقم «مش موجود» يبعت رسالة — والفحص اللي
        # فوق بيبص في `bot_conversations` مش في `leads`. فعميل قديم
        # بيبعت أول رسالة واتساب كان بيتعمله ليد تاني.
        # (`excel_import,whatsapp` كان من أكتر أزواج التكرار.)
        new_lead, _was_created = upsert_lead(db, row)
        if not new_lead:
            return None

        # تحديث عداد الحملة لو مربوط
        if ad_campaign_id:
            db.table('ad_campaigns').update({
                'webhook_leads_count': db.table('ad_campaigns').select(
                    'webhook_leads_count'
                ).eq('id', ad_campaign_id).single().execute().data.get('webhook_leads_count', 0) + 1,
                'updated_at': datetime.utcnow().isoformat(),
            }).eq('id', ad_campaign_id).execute()

        # التوزيع التلقائي — round-robin على الإيجنت النشطين
        from modules.ads import _auto_assign_lead  # استيراد متأخر
        _auto_assign_lead(new_lead['id'])

        # Outbound webhook
        fire_webhooks('lead.created', new_lead)

        return new_lead
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:178)', exc_info=True)
        return None


def _record_delivery_updates(payload):
    # Filter the previous state in the database. Retries and out-of-order events
    # cannot take a read message back to delivered, sent or failed.
    allowed = {'sent': ['pending', 'queued', 'unconfirmed'],
               'delivered': ['pending', 'queued', 'unconfirmed', 'sent'],
               'read': ['pending', 'queued', 'unconfirmed', 'sent', 'delivered'],
               'failed': ['pending', 'queued', 'unconfirmed', 'sent']}
    for entry in payload.get('entry') or []:
        for change in entry.get('changes') or []:
            for item in (change.get('value') or {}).get('statuses') or []:
                state, message_id = item.get('status'), item.get('id')
                if state not in allowed or not message_id:
                    continue
                (db.table('whatsapp_messages').update({'wa_status': state})
                    .eq('wa_message_id', message_id).eq('direction', 'outbound')
                    .in_('wa_status', allowed[state]).execute())


@bp.route('/api/webhooks/whatsapp', methods=['POST'])
def whatsapp_inbound():
    """
    يستقبل الرسايل الجاية من WhatsApp Business API.
    بيربطها بالليد عن طريق phone_clean.
    لو الرقم مش موجود — بينشئ ليد جديد تلقائي.
    لو جاي من إعلان (Click-to-WhatsApp) — بيربطه بالحملة.
    محمي بـ HMAC signature verification (Meta standard).
    """
    # ⚠️ **سطر الدخول ده مهم أكتر مما يبان.**
    # المسار ده كان مافيهوش أي تسجيل عند الدخول — يعني لو ميتا
    # بعتت ومحصلش حاجة، مفيش طريقة تعرف إن الطلب وصل أصلاً.
    # السؤال «الإعلان شغّال ومفيش ليدز، ليه؟» كان مالوش إجابة:
    # مش عارف الطلب وصل ووقع، ولا مجاش من الأساس.
    logger.info('واتساب: وصل طلب من ميتا (%d بايت)', len(request.get_data() or b''))

    # 🔐 تحقق من التوقيع قبل أي حاجة — **إجباري**
    #
    # ⚠️ كان `if WHATSAPP_APP_SECRET:` — يعني السر الناقص كان بيلغي
    # التحقق بدل ما يقفل المسار. ونفس المشكلة بالظبط اللي كانت في
    # حراس الكرون: الشرط الكاذب بيتخطى البلوك كله.
    #
    # المسار ده مفتوح على النت وبينشئ **ليدز** ويسجّل رسايل. من غير
    # توقيع، أي حد يقدر يحقن ليدز مزيفة في الـCRM ويلوّث التوزيع
    # والإحصائيات، ويكتب في سجل المحادثات اللي المفروض يكون إثبات.
    #
    # `verify_whatsapp_signature` نفسها كانت fail-closed صح من الأول
    # (بترجّع False لو مفيش سر) — الشرط اللي فوقها هو اللي كان
    # بيمنعها من الشغل أصلاً.
    if not WHATSAPP_APP_SECRET:
        # لوج صريح: الرد 401 مايفرّقش بين «توقيع غلط» و«سر ناقص»،
        # واللي بيظبط الويبهوك محتاج يعرف الفرق.
        logger.error('واتساب: WHATSAPP_APP_SECRET مش متظبط — '
                     'كل طلبات الويبهوك مرفوضة. ظبّطه من إعدادات '
                     'تطبيق ميتا (Settings → Basic → App Secret).')
        return error_response('Webhook not configured', 401)

    sig = request.headers.get('X-Hub-Signature-256', '')
    if not verify_whatsapp_signature(request.get_data(), sig):
        # ⚠️ الرفض ده كان **صامت تماماً**. ميتا بتقولك في
        # لوحتها «الويبهوك فشل» وإنت مش لاقي أي سبب عندك،
        # والسبب غالباً WHATSAPP_APP_SECRET غلط.
        logger.error('واتساب: التوقيع مش مطابق — اتّرفض. '
                     'راجع WHATSAPP_APP_SECRET (طوله دلوقتي %d)',
                     len(WHATSAPP_APP_SECRET))
        return error_response('Invalid signature', 401)

    try:
        payload = request.json or {}
        # يدعم صيغة Meta الأصلية (entry[].changes[]) والصيغة المبسطة
        if 'entry' in payload:
            _record_delivery_updates(payload)
            msgs = whatsapp_client.parse_webhook(payload)
        else:
            msgs = [{
                'from':         (payload.get('from') or '').lstrip('+'),
                'text':         payload.get('text'),
                'message_id':   payload.get('message_id'),
                'type':         payload.get('type', 'text'),
                'profile_name': payload.get('profile_name'),
                'referral':     payload.get('referral'),
            }]

        processed = 0
        new_leads = 0
        for m in msgs:
            from_phone = (m.get('from') or '').strip()
            text = m.get('text') or ''
            if not from_phone:
                continue

            is_new = False
            lead = db.table('leads').select(
                'id, assigned_to, contact_count'
            ).eq('phone_clean', from_phone).eq('is_active', True).limit(1).execute()

            # ===== AUTO-CREATE LEAD لو الرقم مش موجود =====
            if not lead.data:
                new_lead = _auto_create_lead_from_whatsapp(from_phone, m)
                if not new_lead:
                    continue
                lead_data = [new_lead]
                new_leads += 1
                is_new = True
            else:
                lead_data = lead.data

            target = lead_data[0]

            db.table('whatsapp_messages').insert({
                'lead_id':       target['id'],
                'employee_id':   target.get('assigned_to'),
                'direction':     'inbound',
                'message_text':  text,
                'message_type':  m.get('type', 'text'),
                'wa_message_id': m.get('message_id'),
                'wa_status':     'received',
            }).execute()

            db.table('leads').update({
                'last_contact_at': datetime.utcnow().isoformat(),
                'contact_count':   (target.get('contact_count') or 0) + 1,
            }).eq('id', target['id']).execute()

            # mark as read in Meta
            whatsapp_client.mark_as_read(m.get('message_id'))

            # 🤖 BOT HANDLING — لو الليد جديد أو مفيش موظف مكلف بيه أو لسه البوت بيتعامل معاه
            #
            # ⚠️ مفتاح إيقاف: WA_BOT_ENABLED. طلب حسين إن البوت الذكي
            # ما يتدخّلش في الواتساب لحد ما يبقى جاهز يرد صح. لما المفتاح
            # OFF (الافتراضي)، الرسائل بتفضل تتسجّل وتتعمل ليدز عادي —
            # بس البوت **مايردّش خالص**. لتشغيله: WA_BOT_ENABLED=1.
            _bot_on = os.getenv('WA_BOT_ENABLED', '0').strip().lower() in ('1', 'true', 'yes', 'on')
            try:
                from bot_agents import handle_incoming_message
                bot_active = _is_bot_conversation_active(from_phone)
                if _bot_on and ((not target.get('assigned_to')) or is_new or bot_active):
                    bot_media = None
                    if m.get('media_id') and m.get('type') in ('image', 'document', 'audio'):
                        bot_media = {
                            'media_id': m.get('media_id'),
                            'type': m.get('type'),
                            'mime_type': m.get('mime_type'),
                        }
                    bot_result = handle_incoming_message(
                        db, from_phone, text, bot_media, m.get('referral'),
                        has_prior_chat=(not is_new))
                    if bot_result.get('reply'):
                        # ⚠️ نفحص نتيجة الإرسال — send_text بيرجّع {ok:False}
                        # من غير استثناء لو مفاتيح ميتا ناقصة. من غير الفحص
                        # ده الرد بيضيع في صمت والـCRM يفتكر إنه اتبعت.
                        _r = whatsapp_client.send_text(from_phone, bot_result['reply'])
                        if not _r.get('ok'):
                            logger.warning('ميتا: لم يتأكد إرسال رد البوت (skipped=%s)',
                                           _r.get('skipped') is True)
                    # send brochure/document if the bot requested it
                    out_media = bot_result.get('media')
                    if out_media and out_media.get('url'):
                        whatsapp_client.send_document(
                            from_phone, out_media['url'],
                            out_media.get('filename'), out_media.get('caption'),
                        )
                    # If bot handed off, assign the lead to the chosen human
                    if bot_result.get('handoff_to') and target.get('id'):
                        db.table('leads').update({
                            'assigned_to': bot_result['handoff_to'],
                        }).eq('id', target['id']).execute()
                        target['assigned_to'] = bot_result['handoff_to']
                    # Send notification to the human about the handoff
                    notify = bot_result.get('notify')
                    if notify and notify.get('employee_id'):
                        send_push_to_employee(
                            notify['employee_id'],
                            notify.get('title', 'إشعار جديد'),
                            notify.get('body', ''),
                            f"/agent#lead-{target['id']}" if target.get('id') else '/agent',
                        )
            except Exception as bot_err:
                logger.error('Bot handler error: %s', bot_err, exc_info=True)

            # 🎮 XP للموظف لأن العميل رد عليه
            if target.get('assigned_to'):
                xp_config = XP_CONFIG['whatsapp_received']
                db.rpc('award_xp_and_coins', {
                    'p_employee_id': target['assigned_to'],
                    'p_xp':          xp_config['xp'],
                    'p_coins':       xp_config['coins'],
                    'p_reason':      'العميل رد على رسالة',
                    'p_ref_type':    'action',
                }).execute()
                db.table('actions_log').insert({
                    'employee_id': target['assigned_to'],
                    'lead_id':     target['id'],
                    'action':      'whatsapp_received',
                    'xp_earned':   xp_config['xp'],
                }).execute()
            processed += 1

            # 📱 Push Notification للموظف
            if target.get('assigned_to'):
                send_push_to_employee(
                    target['assigned_to'],
                    f"📩 رسالة من {target.get('name') or from_phone}",
                    text[:100] if text else 'رسالة جديدة',
                    f"/agent#lead-{target['id']}",
                )

            # Outbound webhook event
            fire_webhooks('whatsapp.inbound', {
                'lead_id': target['id'], 'from': from_phone,
                'text': text, 'is_new_lead': is_new,
            })

        return success_response({
            'processed': processed,
            'new_leads_created': new_leads,
        }, 'Webhook handled')
    except Exception as e:
        return error_response(f"Webhook Error: {str(e)}", 500)


# Meta GET verification (initial webhook setup)
@bp.route('/api/webhooks/whatsapp', methods=['GET'])
def whatsapp_verify():
    """Meta بيبعت GET request أول مرة للتحقق من الـ webhook."""
    verify_token = os.getenv('WHATSAPP_VERIFY_TOKEN', '') or FB_VERIFY_TOKEN
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    if mode == 'subscribe' and token == verify_token and verify_token:
        return challenge or '', 200
    return 'forbidden', 403


# ==================== BOT FOLLOW-UPS & ANALYTICS ====================

@bp.route('/api/bot/quality', methods=['GET'])
@check_role(['admin', 'manager'])
def bot_quality():
    """جودة الإيجنت — مقاييس بتتحسب من الواقع، محدش بيقيّم بإيده.

    ⚠️ كل رقم هنا مربوط بإشارة حقيقية من سلوك العميل، مش تقدير ذاتي
    من الموديل لنفسه. موديل بيقيّم ردوده بنفسه بيدي نسبة عالية دايمًا
    — مؤشر بيطمّن ومابيقولش حاجة.

    المقاييس:
      • معدل الإيصال  — ردود وصلت العميل فعلًا ÷ كل الردود
      • معدل الفهم     — ردود جات من الـAI ÷ كل الردود (الباقي احتياطي)
      • معدل التفاعل   — العميل رد بعد رد البوت (أقوى إشارة جودة)
      • معدل التحويل   — ردود انتهت بتحويل لموظف بشري
    """
    try:
        days = min(max(int(request.args.get('days', 30)), 1), 180)
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()

        msgs = db.table('bot_messages').select(
            'id, conversation_id, role, content, created_at, is_fallback, handoff'
        ).gte('created_at', cutoff).order('created_at').limit(5000).execute().data or []

        bot_msgs = [m for m in msgs if m.get('role') == 'bot']
        user_msgs = [m for m in msgs if m.get('role') == 'user']

        # التحيات الآلية مش ردود — مادخلش في قياس الجودة وإلا بتلعب في الأرقام.
        greet = ('أهلاً بيك تاني', 'مساء الخير 🙏', 'لسه بدوّر لحضرتك')
        real = [m for m in bot_msgs
                if not any(g in (m.get('content') or '') for g in greet)]

        total = len(real)
        ai_replies = sum(1 for m in real if not m.get('is_fallback'))
        handoffs = sum(1 for m in real if m.get('handoff'))

        # الإيصال: رد البوت له مقابل outbound فعلي في نفس الدقيقتين
        sent_rows = db.table('wa_messages').select('ts').eq(
            'direction', 'outbound').gte('ts', cutoff).limit(5000).execute().data or []
        sent_ts = []
        for r in sent_rows:
            with contextlib.suppress(Exception):
                sent_ts.append(datetime.fromisoformat(
                    str(r['ts']).replace('Z', '+00:00')).replace(tzinfo=None))
        delivered = 0
        for m in real:
            with contextlib.suppress(Exception):
                t = datetime.fromisoformat(
                    str(m['created_at']).replace('Z', '+00:00')).replace(tzinfo=None)
                if any(abs((x - t).total_seconds()) < 120 for x in sent_ts):
                    delivered += 1

        # التفاعل: بعد كل رد بوت، هل العميل رد بعديها في نفس المحادثة؟
        by_conv = {}
        for m in msgs:
            by_conv.setdefault(m.get('conversation_id'), []).append(m)
        engaged = 0
        engage_base = 0
        for conv_msgs in by_conv.values():
            for i, m in enumerate(conv_msgs):
                if m.get('role') != 'bot':
                    continue
                if any(g in (m.get('content') or '') for g in greet):
                    continue
                engage_base += 1
                if any(n.get('role') == 'user' for n in conv_msgs[i + 1:]):
                    engaged += 1

        convs = db.table('bot_conversations').select('id, state').gte(
            'created_at', cutoff).limit(2000).execute().data or []

        def pct(a, b):
            return round(a / b * 100, 1) if b else None

        return success_response({
            'period_days': days,
            'totals': {
                'replies': total,
                'customer_messages': len(user_msgs),
                'conversations': len(convs),
            },
            'metrics': {
                'delivery_rate': pct(delivered, total),
                'comprehension_rate': pct(ai_replies, total),
                'engagement_rate': pct(engaged, engage_base),
                'handoff_rate': pct(handoffs, total),
            },
            'raw': {
                'delivered': delivered, 'ai_replies': ai_replies,
                'engaged': engaged, 'engage_base': engage_base,
                'handoffs': handoffs,
            },
        })
    except Exception as e:
        return error_response('خطأ: ' + str(e), 500)


@bp.route('/api/bot/followups/run', methods=['POST'])
def bot_run_followups():
    """يشغّل المتابعة التلقائية لمحادثات البوت الساكتة + إعادة تفعيل الـ handoffs المعلّقة.
    محمي بـ CRON_SECRET (header: X-Cron-Secret) عشان يتنده من جدول/كرون.
    """
    denied = _cron_denied()
    if denied:
        return denied
    try:
        from bot_agents import reactivate_stale_handoffs, run_followups
        idle = int(request.args.get('idle_hours', 24))
        sent = 0
        for item in run_followups(db, idle_hours=idle):
            if item.get('phone') and item.get('message'):
                # الإرسال الحقيقي عبر جيتواي الواتساب المربوط (Baileys).
                # `whatsapp_client` بيروح لـMeta Graph API، واللي بياناته
                # placeholder على السيرفر ده — فكل متابعة كانت بتفشل
                # بـ400 في صمت. الجيتواي هو القناة الشغّالة فعلاً.
                _ok = False
                with quiet('إرسال متابعة البوت'):
                    _acc = db.table('wa_accounts').select('id').eq(
                        'status', 'connected').limit(1).execute().data
                    if _acc:
                        _r = wa_gateway.send_message(
                            _acc[0]['id'], item['phone'], item['message'],
                            reason='followup')
                        _ok = bool(_r.get('ok'))
                if _ok:
                    sent += 1
                    # التسجيل بعد النجاح بس — أرشيف المحادثة لازم يعكس
                    # اللي العميل شافه فعلاً، مش اللي حاولنا نبعته.
                    with quiet():
                        from bot_agents import _append_message
                        _append_message(db, item.get('conv_id'), 'bot',
                                        item.get('bot'), item['message'])
                        db.table('bot_conversations').update({
                            'last_message_at': datetime.utcnow().isoformat(),
                        }).eq('id', item.get('conv_id')).execute()
                else:
                    logger.warning('متابعة البوت ماوصلتش لـ%s', item['phone'])
        # ── تذكير مواعيد البوت (bot_booking.py) ──
        # نفس الكرون (كل ساعة) عشان مانضيفش كرون: التذكير بيروح قبل الميعاد
        # بـ٣ ساعات أو أقل. بيتعلّم `reminded_at` **بعد** نجاح الإرسال بس.
        reminded = 0
        with quiet('تذكير مواعيد البوت'):
            import bot_booking
            _acc_r = db.table('wa_accounts').select('id').eq('status', 'connected').limit(1).execute().data
            for appt in bot_booking.due_reminders(db):
                if not _acc_r:
                    break
                _name = ''
                with quiet():
                    if appt.get('employee_id'):
                        _e = db.table('employees').select('full_name').eq(
                            'id', appt['employee_id']).limit(1).execute().data
                        _name = ((_e or [{}])[0].get('full_name') or '').split(' ')[0]
                _txt = bot_booking.reminder_text(appt, _name)
                _r = wa_gateway.send_message(_acc_r[0]['id'], appt['customer_phone'], _txt,
                                             reason='appointment_reminder')
                if not _r.get('ok'):
                    logger.warning('تذكير الميعاد ماوصلش لـ%s', appt['customer_phone'])
                    continue
                reminded += 1
                db.table('appointments').update({'reminded_at': datetime.utcnow().isoformat()}).eq(
                    'id', appt['id']).execute()
                if appt.get('employee_id'):
                    send_push_to_employee(appt['employee_id'], '📅 ميعاد قرّب',
                                          _txt.replace('تذكير 🙏 ', ''), '/admin')
        reactivated = 0
        for item in reactivate_stale_handoffs(supabase):
            reactivated += 1
            if item.get('employee_id'):
                send_push_to_employee(
                    item['employee_id'], '⏰ عميل مستني رد',
                    'فيه عميل اتحوّل لك من فترة ومردتش — رجّعناه للبوت مؤقتاً.', '/agent',
                )
        # ── حارس الليدز ──
        # المتابعة فوق بتراقب `bot_conversations` بس. الحارس ده بيراقب
        # `leads` — الجدول اللي فيه شغل الشركة، واللي كان بره مجال نظر
        # كل الكرونات. بيتنده من نفس المسار عشان مايحتاجش كرون جديد.
        watchdog = {}

        # ⚠️ **الترتيب هنا جزء من العدل مش تفصيلة تنفيذ.**
        # التوزيع لازم يجري **قبل** التصعيد. لو اتعكسوا، النظام
        # بيحاسب مندوب على إنه مش شغّال وهو أصلاً معندوش ليدز —
        # وده اتهام ظالم، والفريق بيقراه كده ويبطّل ياخد النظام بجد.
        distributed = {}
        with quiet('التوزيع اليومي التلقائي'):
            distributed = _run_auto_distribute()

        try:
            import lead_watchdog
            # ⚠️ **السحب مرة واحدة في اليوم، التنبيهات كل ساعة.**
            #
            # `run_watchdog` كان بيعمل الاتنين في كل ندهة — وهو المسار
            # الوحيد في السلسلة اللي مكانش عليه قفل يومي (التوزيع
            # والتصعيد الاتنين عليهم قفل). يعني الكرون كل ساعة =
            # سحب ٢٤ مرة في اليوم. ولو حد عدّل الجدولة لكل ١٥ دقيقة،
            # يبقى ٩٦ مرة. السحب فعل بيغيّر ملكية ليد — مايتكررش.
            #
            # التنبيهات فضلت كل ساعة عن قصد: دي قراءة مش فعل، و«عميل
            # مستني رد» بعد ٢٤ ساعة مالهاش لازمة.
            wd = lead_watchdog.run_watchdog(db, reclaim=_reclaim_due())
            alerted = _alerted_today()
            fresh = [a for a in wd['alerts'] if a['lead_id'] not in alerted]
            for a in fresh:
                with quiet():
                    send_push_to_employee(
                        a['employee_id'],
                        '🐕 متابعة مطلوبة' if a['kind'] == 'idle' else '⏰ عميل مستني رد',
                        a['message'], '/admin#leads',
                    )
            _mark_alerted(fresh)
            wd['counts']['alerts_suppressed'] = len(wd['alerts']) - len(fresh)
            # تنبيه الإدارة: مين واقف.
            # ده كان ناقص — الحارس كان بيحسب الواقفين ويسجّلهم في اللوج
            # وخلاص، فالأونر مايعرفش غير لما يفتح التقرير بإيده. والحاجة
            # اللي محتاجة تدخّل بشري هي دي بالذات.
            if wd.get('owner_alert'):
                _notify_owners_once_a_day(wd['owner_alert'])
            watchdog = wd['counts']
            watchdog['distributed'] = distributed
            with quiet():
                watchdog['targets'] = _run_target_escalation()
        except Exception as e:
            logger.error('watchdog failed: %s', e)

        return success_response({'followups_sent': sent, 'reminders_sent': reminded, 'reactivated': reactivated,
                                 'watchdog': watchdog})
    except Exception as e:
        return error_response(f'followups error: {str(e)}', 500)


_INACTIVE_EVENT = 'watchdog_inactive'
_RECLAIM_EVENT = 'watchdog_reclaim'
_ALERT_EVENT = 'watchdog_alert'


def _reclaim_due():
    """
    هل السحب اتعمل النهاردة؟ بيرجّع True يعني «اعمله».

    نفس نمط قفل التوزيع بالظبط — الصف في `activity_feed` مش في
    الذاكرة، لأن جونيكورن شغّال ٤ workers وقفل الذاكرة كان هيسمح
    بأربع مرات في اليوم بدل واحدة.

    ⚠️ بيفشل **مقفول**: لو مانقدرش نتأكد، مانسحبش. سحب فايت أهون
    من سحب مكرر — الأول تأخير، والتاني بيشيل ليدز من إيد ناس
    شغالين عليها.
    """
    today = datetime.utcnow().date().isoformat()
    try:
        seen = db.table('activity_feed').select('id').eq(
            'event_type', _RECLAIM_EVENT).gte(
            'created_at', today).limit(1).execute().data or []
    except Exception as e:
        logger.warning('فحص قفل السحب فشل، بنتخطّى السحب: %s', e)
        return False
    if seen:
        return False

    # القفل بيتكتب **قبل** السحب مش بعده. لو اتكتب بعده وحصل عطل في
    # النص، الندهة الجاية هتسحب تاني — وده بالظبط اللي بنمنعه.
    try:
        owner = db.table('employees').select('id').in_(
            'role', ['admin', 'owner']).eq('is_active', True).limit(
            1).execute().data or []
        db.table('activity_feed').insert({
            'employee_id': owner[0]['id'] if owner else None,
            'event_type': _RECLAIM_EVENT, 'title': 'سحب الليدز الخاملة',
            'message': 'الحارس شغّل السحب اليومي', 'icon': '🐕',
            'is_public': False}).execute()
    except Exception as e:
        logger.warning('كتابة قفل السحب فشلت، بنتخطّى: %s', e)
        return False
    return True


def _alerted_today():
    """أرقام الليدز اللي اتنبّه عليها النهاردة — عشان مانكررش."""
    today = datetime.utcnow().date().isoformat()
    try:
        rows = db.table('activity_feed').select('metadata').eq(
            'event_type', _ALERT_EVENT).gte(
            'created_at', today).limit(2000).execute().data or []
    except Exception as e:
        # ⚠️ بيفشل **مفتوح**: لو مانعرفش مين اتنبّه عليه، نبعت.
        # تنبيه مكرر مزعج؛ تنبيه ضايع معناه عميل مستني رد ومحدش عارف.
        logger.warning('فحص تكرار التنبيهات فشل، هنبعت الكل: %s', e)
        return set()
    return {(r.get('metadata') or {}).get('lead_id') for r in rows}


def _mark_alerted(alerts):
    """تسجيل اللي اتنبّه عليه — صف لكل ليد، بيتقرا في الندهة الجاية."""
    if not alerts:
        return
    with quiet('تسجيل تنبيهات الحارس'):
        db.table('activity_feed').insert([{
            'employee_id': a['employee_id'], 'event_type': _ALERT_EVENT,
            'title': 'تنبيه متابعة', 'message': a['message'][:200],
            'icon': '🐕', 'is_public': False,
            'metadata': {'lead_id': a['lead_id'], 'kind': a['kind']},
        } for a in alerts]).execute()


def _notify_owners_once_a_day(message):
    """
    تنبيه الأونر والمديرين إن فيه مندوبين واقفين — **مرة واحدة في اليوم**.

    ⚠️ القفل في قاعدة البيانات مش في الذاكرة عن قصد. الكرون بيجري كل
    ساعة، وجونيكورن شغّال ٤ workers — يعني قفل بمتغيّر في الذاكرة كان
    هيبعت لحد ٤ رسايل في الساعة، ٩٦ في اليوم. التنبيه اللي بيزنّ بيتقفل،
    وساعتها بيبقى كأنه مش موجود.

    الفحص بيدوّر على صف النهاردة في `activity_feed` — نفس الجدول اللي
    بيتكتب فيه التنبيه، فمفيش جدول جديد ولا migration.
    """
    try:
        owners = db.table('employees').select('id').in_(
            'role', ['admin', 'manager', 'owner']).eq(
            'is_active', True).execute().data or []
    except Exception as e:
        logger.warning('watchdog owners lookup: %s', e)
        return 0
    if not owners:
        return 0

    today = datetime.utcnow().date().isoformat()
    try:
        seen = db.table('activity_feed').select('id').eq(
            'event_type', _INACTIVE_EVENT).gte(
            'created_at', today).limit(1).execute().data or []
        if seen:
            return 0  # اتبعت النهاردة خلاص
    except Exception as e:
        # فشل الفحص = مانبعتش. رسالة ضايعة أهون من ٩٦ رسالة مكررة
        # تخلّي الأونر يقفل الإشعارات ويفوّت اللي بعدها.
        logger.warning('watchdog dedupe check failed, skipping: %s', e)
        return 0

    with quiet():
        db.table('activity_feed').insert([
            {'employee_id': o['id'], 'event_type': _INACTIVE_EVENT,
             'title': 'مندوبين واقفين', 'message': message,
             'icon': '😴', 'is_public': False} for o in owners]).execute()

    sent = 0
    for o in owners:
        with quiet():
            send_push_to_employee(o['id'], '😴 مندوبين واقفين',
                                  message, '/admin#team')
            sent += 1
    # ⚠️ «اتحاولت» مش «اتبعت». `send_push_to_employee` بتشتغل في thread
    # منفصل ومابترجعش نتيجة، فالعدّاد ده بيعدّ المحاولات — بيزيد حتى لو
    # الموظف مالوش أي جهاز مسجّل. لوج بيقول «اتبعت» بيخلّي حد يدوّر على
    # المشكلة في المكان الغلط.
    logger.info('watchdog: تنبيه الواقفين اتحاول لـ%d من الإدارة '
                '(التسليم مش مضمون — شوف لوج فايربيز)', sent)
    return sent


_TARGET_EVENT = 'target_escalation'
_DISTRIBUTE_EVENT = 'auto_distribute'

# سقف اللي كل مندوب المفروض يبقى في إيده. مش هدف — ده **حد كفاية**:
# لو نزل تحته بنكمّله، ولو فوقه مابنديلوش. ٥٠ مش رقم عشوائي: أعلى
# رقم شفناه لمندوب واحد في الفريق ده كان ٦٦، و٥٠٠ ليد في إيد واحد
# معناها إنه مش هيكلّم ولا واحد فيهم.
DISTRIBUTE_FLOOR = int(os.getenv('AUTO_DISTRIBUTE_FLOOR', 50))
# مطفي في المستودع، بيتشغّل في .env — نفس منطق TARGETS_ENFORCE.
# نشر جديد مايبدأش يحرّك ليدز لوحده من غير قرار.
DISTRIBUTE_ON = os.getenv('AUTO_DISTRIBUTE', '0') == '1'


def _run_auto_distribute():
    """
    يملا إيد كل مندوب لحد `DISTRIBUTE_FLOOR` ليد مفتوح.

    **مرة واحدة في اليوم** — نفس قفل `activity_feed` بتاع التصعيد.
    الكرون بيجري كل ساعة، وتوزيع كل ساعة معناه إن المندوب يصحى
    على ١٢ دفعة ومايعرفش يبدأ منين.

    **التوزيع بالنقص مش بالتساوي**: مندوب معاه ٦٦ مايتديش، ومندوب
    معاه صفر ياخد ٥٠. التوزيع الدائري بالتساوي كان هيدي الاتنين نفس
    العدد ويوسّع الفرق بدل ما يقفله.

    وبيحترم **وقف الليدز**: المندوب اللي في مرحلة `hold` مابياخدش
    جديد. سبب الوقف إنه مش بيلمس اللي معاه — فزيادة الرصيد بتزوّد
    المشكلة مش بتحلها.
    """
    if not DISTRIBUTE_ON:
        return {'skipped': 'مطفي (AUTO_DISTRIBUTE=0)'}

    import core
    import lead_batches
    if lead_batches.enabled(core.get_tenant()):
        return lead_batches.tick(core.get_tenant())

    today = datetime.utcnow().date().isoformat()
    try:
        seen = db.table('activity_feed').select('id').eq(
            'event_type', _DISTRIBUTE_EVENT).gte(
            'created_at', today).limit(1).execute().data or []
        if seen:
            return {'skipped': 'اتوزّع النهاردة'}
    except Exception as e:
        # ⚠️ بيفشل **مقفول**. لو مانقدرش نتأكد إنه اتوزّع النهاردة،
        # مانوزّعش — أهون من إننا نوزّع ١٢ مرة في اليوم.
        logger.warning('فحص قفل التوزيع فشل، بنتخطّى: %s', e)
        return {'skipped': 'فشل فحص القفل'}

    import sales_targets
    try:
        agents = db.table('employees').select('id, full_name').eq(
            'role', 'sales_agent').eq('is_active', True).execute().data or []
    except Exception as e:
        logger.error('التوزيع: تعذّر جلب المندوبين: %s', e)
        return {'error': str(e)}
    if not agents:
        return {'assigned': 0, 'reason': 'مفيش مندوبين نشطين'}

    # النقص عند كل واحد
    #
    # ⚠️ العدّ بينده `sales_targets._open_leads` بدل استعلام تاني.
    # النسخة الأولى كتبت الاستعلام من جديد وزوّدت عليه
    # `.neq('status','closed')` — وطلعت بترجّع صفر مندوب محتاج،
    # والفريق كله أصفار. الاستعلام اللي شغّال من شهور أأمن من
    # واحد جديد بيتجرّب على بيانات حقيقية.
    deficits, on_hold, count_failed = [], 0, 0
    for a in agents:
        if sales_targets.is_on_hold(db, a['id']):
            on_hold += 1
            continue
        try:
            open_n = sales_targets._open_leads(db, a['id'])
        except Exception as e:
            # مندوب واحد فشل ≠ نوقف التوزيع كله. بنتخطّاه **بصوت**.
            count_failed += 1
            logger.warning('التوزيع: تعذّر عدّ ليدز %s: %s', a['id'], e)
            continue
        if open_n < DISTRIBUTE_FLOOR:
            deficits.append((a, DISTRIBUTE_FLOOR - open_n))

    if not deficits:
        # ⚠️ **السبب ممنوع يكذب.** النسخة الأولى كانت بتقول «كله فوق
        # الحد» في التلات حالات — يعني الفريق كله أصفار والتقرير
        # بيقول إنهم متخمين. تقرير بيقول السبب الغلط أسوأ من تقرير
        # مابيقولش سبب: بيوديك تدوّر في مكان مفيهوش حاجة.
        if count_failed:
            reason = f'العدّ فشل لـ{count_failed} مندوب — شوف اللوج'
        elif on_hold and on_hold == len(agents):
            reason = f'كل الـ{on_hold} مندوب موقوفين'
        else:
            reason = 'كله فوق الحد'
        return {'assigned': 0, 'reason': reason, 'agents': len(agents),
                'on_hold': on_hold, 'count_failed': count_failed}

    assigned, per_agent = 0, {}
    for a, need in deficits:
        try:
            free = db.table('leads').select('id').eq(
                'is_active', True).is_('assigned_to', 'null').limit(
                need).execute().data or []
        except Exception as e:
            logger.error('التوزيع: تعذّر جلب ليدز حرة: %s', e)
            break
        if not free:
            break
        ids = [f['id'] for f in free]
        try:
            # ⚠️ الشرط `assigned_to IS NULL` في التحديث نفسه مقصود:
            # ٤ عمال جونيكورن ممكن يوصلوا هنا مع بعض، والشرط بيمنع
            # إن ليد يتاخد مرتين.
            db.table('leads').update({
                'assigned_to': a['id'],
                'assigned_at': datetime.utcnow().isoformat(),
            }).in_('id', ids).is_('assigned_to', 'null').execute()
        except Exception as e:
            logger.error('التوزيع: تعذّر تعيين ليدز لـ%s: %s', a['id'], e)
            continue
        per_agent[a.get('full_name') or a['id']] = len(ids)
        assigned += len(ids)

    if not assigned:
        return {'assigned': 0, 'reason': 'مفيش ليدز حرة'}

    with quiet('تسجيل قفل التوزيع'):
        db.table('activity_feed').insert([{
            'employee_id': agents[0]['id'],
            'event_type': _DISTRIBUTE_EVENT, 'title': 'توزيع تلقائي',
            'message': f'{assigned} ليد على {len(per_agent)} مندوب',
            'icon': '📦', 'is_public': False}]).execute()

    # الأونر لازم يعرف إن ليدز اتحركت. حركة بالحجم ده من غير إخطار
    # بتبان بعدين كأن حد لعب في الأرقام.
    _notify_owners(f'📦 توزيع تلقائي: {assigned} ليد على '
                   f'{len(per_agent)} مندوب (الحد {DISTRIBUTE_FLOOR}).')
    return {'assigned': assigned, 'per_agent': per_agent,
            'floor': DISTRIBUTE_FLOOR}


def _run_target_escalation():
    """
    سلّم الحدود: تنبيه → وقف ليدز → سحب.

    بيتنده من نفس مسار الكرون. **مرة واحدة في اليوم** بنفس منطق قفل
    `activity_feed` بتاع تنبيه الواقفين — الكرون بيجري كل ساعة، ورسالة
    «إنت تحت الحد» كل ساعة بتتقفل في نص يوم وتبقى كأنها مش موجودة.
    """
    import sales_targets
    today = datetime.utcnow().date().isoformat()
    try:
        seen = db.table('activity_feed').select('id').eq(
            'event_type', _TARGET_EVENT).gte(
            'created_at', today).limit(1).execute().data or []
        if seen:
            return {'skipped': 'اتبعت النهاردة'}
    except Exception as e:
        logger.warning('target dedupe failed, skipping: %s', e)
        return {'skipped': 'فشل الفحص'}

    res = sales_targets.evaluate(db)
    target = res['target']['target']
    if not res['agents']:
        return {'target': target, 'flagged': 0}

    # سجل القفل مرة واحدة
    with quiet():
        db.table('activity_feed').insert([{
            'employee_id': res['agents'][0]['employee_id'],
            'event_type': _TARGET_EVENT, 'title': 'تقييم الحدود',
            'message': f"{len(res['agents'])} تحت الحد ({target}/يوم)",
            'icon': '🎯', 'is_public': False}]).execute()

    owner_lines, reclaimed = [], 0
    for item in res['agents']:
        to_agent, to_owner = sales_targets.messages_for(item, target)
        # التنفيذ مقفول = مافيش رسالة للمندوب ولا سحب. الأونر بس
        # بيشوف الأرقام. (sales_targets.ENFORCE — TARGETS_ENFORCE=1)
        if sales_targets.ENFORCE:
            with quiet():
                send_push_to_employee(item['employee_id'], '🎯 الحد اليومي',
                                      to_agent, '/admin#leads')
        owner_lines.append(to_owner or f"{item['name']}: "
                           f"{item['days_below']} يوم تحت الحد")
        # مرحلة السحب: بنستخدم نفس دالة الحارس — الليدز الساكتة بس،
        # مش كل ليدز المندوب. اللي بيشتغل على ليد مش بيتسحب منه.
        if item['stage'] == 'reclaim' and sales_targets.ENFORCE:
            # ⚠️ `employee_id` **لازم** يتبعت هنا. من غيره السحب
            # بيقع على كل الفريق: زميل في درجة «وقف» بس كانت
            # ليداته بتتسحب بسبب وصول حد تاني لدرجة السحب.
            with quiet('سحب ليدز مندوب تحت الحد'):
                import lead_watchdog
                reclaimed += len(lead_watchdog.reclaim_untouched_leads(
                    db, employee_id=item['employee_id']))

    if owner_lines:
        mode = '' if sales_targets.ENFORCE else ' — عرض فقط، لسه مش مفعّل'
        _notify_owners(f'🎯 الحد اليومي ({target} حركة){mode}:\n'
                       + '\n'.join(owner_lines[:6]))
    return {'target': target, 'flagged': len(res['agents']),
            'reclaimed': reclaimed, 'enforcing': sales_targets.ENFORCE}


def _notify_owners(message):
    """push للأونر والمديرين — من غير قفل يومي (الـcaller بيقفل)."""
    try:
        owners = db.table('employees').select('id').in_(
            'role', ['admin', 'manager', 'owner']).eq(
            'is_active', True).execute().data or []
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:536)', exc_info=True)
        return 0
    for o in owners:
        with quiet():
            send_push_to_employee(o['id'], '🎯 تقرير الحدود',
                                  message, '/admin#team')
    return len(owners)


@bp.route('/api/targets/preview', methods=['GET'])
@check_role(['admin', 'manager', 'owner'])
def targets_preview():
    """
    شوف الأرقام **قبل** ما تشتغل — مين هيتنبّه ومين هيتوقف.

    مسار قراءة بحت: مابيبعتش ولا بيسحب ولا بيغيّر حاجة.
    """
    import sales_targets
    return success_response(sales_targets.evaluate(db))


@bp.route('/api/reports/employees', methods=['GET'])
@check_role(['admin', 'manager', 'owner'])
def employees_report():
    """
    صفحة الموظفين: كل واحد عمل إيه بالظبط، ورأي صائب فيه.

    ⚠️ الأرقام كلها باستعلامات منفصلة **من غير JOIN**. الاستعلام اللي
    بيجمع الليدز والحركات في JOIN واحد بيضرب الصفوف في بعضها ويطلّع
    أرقام أكبر من الحقيقة بكتير — الغلط ده حصل مرتين في المشروع ده.
    """
    import agent_brain
    import sales_targets
    days = 14
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()

    try:
        emps = db.table('employees').select(
            'id, full_name, role, is_active').eq(
            'role', 'sales_agent').eq('is_active', True).execute().data or []
    except Exception as e:
        return error_response(f'employees report: {e}', 500)

    # الحركات مرة واحدة للكل، بدل استعلام لكل موظف
    try:
        acts = db.table('actions_log').select(
            'employee_id, action, created_at, details').gte(
            'created_at', since).limit(20000).execute().data or []
    except Exception:
        acts = []

    by_emp = {}
    for a in acts:
        by_emp.setdefault(a.get('employee_id'), []).append(a)

    base = sales_targets.compute_daily_baseline(db)
    target = base['target']

    rows = []
    # الفرق الخاصة: أعضاؤها وحركاتهم (بأسماء عملائهم) للمالك بس.
    try:
        _hidden = hidden_lead_owner_ids(request.user_id)
    except Exception:
        logger.error('تقرير الموظفين: تعذّر فحص الفرق الخاصة', exc_info=True)
        return error_response('تعذّر التأكد من الصلاحية — جرّب تاني', 503)
    emps = [e for e in emps if str(e.get('id')) not in _hidden]
    for e in emps:
        mine = by_emp.get(e['id'], [])
        breakdown, outcomes = {}, {}
        for a in mine:
            act = a.get('action') or '—'
            breakdown[act] = breakdown.get(act, 0) + 1
            if act == 'call_made':
                o = (a.get('details') or {}).get('outcome') or 'غير مسجّل'
                outcomes[o] = outcomes.get(o, 0) + 1

        open_leads = sales_targets._open_leads(db, e['id'])
        counted = sum(1 for a in mine if sales_targets._counts(a))
        last = max((a.get('created_at') or '' for a in mine), default=None)

        evaluated = open_leads >= sales_targets.MIN_LEADS_TO_EVALUATE
        days_below = (sales_targets.agent_days_below(db, e['id'], target)
                      if evaluated else 0)

        # سرد بالعامية لآخر حركاته — نفس صيغة «صائب بيحكي».
        # الجدول بيقول «٥ مكالمات»؛ السرد بيقول **مين ومتى وعمل إيه**،
        # وده اللي بيخلّي الرقم قابل للتصديق أو للمراجعة.
        recent = sorted(mine, key=lambda a: a.get('created_at') or '',
                        reverse=True)[:12]
        lead_ids = {a.get('lead_id') for a in recent if a.get('lead_id')}
        lead_names = {}
        if lead_ids:
            with quiet():
                for ld in (db.table('leads').select('id, name, phone').in_(
                        'id', list(lead_ids)).execute().data or []):
                    lead_names[ld['id']] = (ld.get('name')
                                            or ld.get('phone') or 'عميل')
        timeline = [{
            'at': a.get('created_at'),
            'action': a.get('action'),
            'text': agent_brain.narrate(
                a.get('action'), e.get('full_name') or 'موظف',
                lead_names.get(a.get('lead_id'), 'عميل')),
        } for a in recent]

        rows.append({
            'employee_id': e['id'],
            'name': e.get('full_name') or 'موظف',
            'timeline': timeline,
            'open_leads': open_leads,
            'actions_total': len(mine),
            'actions_counted': counted,
            'per_day': round(counted / days, 2),
            'breakdown': breakdown,
            'call_outcomes': outcomes,
            'last_activity': last,
            'evaluated': evaluated,
            'days_below': days_below,
            'stage': sales_targets.stage_for(days_below) if evaluated else None,
            'verdict': agent_brain.employee_verdict(
                name=e.get('full_name') or 'موظف',
                open_leads=open_leads, counted=counted, per_day=counted / days,
                days_below=days_below, evaluated=evaluated,
                outcomes=outcomes, target=target,
                language=request.accept_languages.best_match(['ar', 'en']) or 'ar'),
        })

    rows.sort(key=lambda r: (-r['open_leads'], -r['actions_counted']))
    return success_response({
        'window_days': days,
        'target': base,
        'min_leads_to_evaluate': sales_targets.MIN_LEADS_TO_EVALUATE,
        'enforcing': sales_targets.ENFORCE,
        'employees': rows,
        'summary': agent_brain.team_verdict(rows, target, language=request.accept_languages.best_match(['ar', 'en']) or 'ar'),
    })


@bp.route('/api/watchdog/report', methods=['GET'])
@check_role(['admin', 'manager'])
def watchdog_report():
    """
    تقرير الحارس من غير ما يبعت أي تنبيه ولا يرجّع أي ليد.

    ده اللي تفتحه الصبح: مين سكت، مين مستني رد، ومين واقف.
    `dry_run` بيخلّي الاسترجاع يعرض بس ومايطبّقش.
    """
    try:
        import lead_watchdog
        wd = lead_watchdog.run_watchdog(db, dry_run=True)
        return success_response({
            'counts': wd['counts'],
            'unanswered': lead_watchdog.find_unanswered_customers(db)[:20],
            'idle': lead_watchdog.find_idle_leads(db)[:20],
            'would_reclaim': wd['reclaimed'][:20],
            'inactive_employees': wd['inactive'],
            'calls': lead_watchdog.call_outcome_summary(db),
        })
    except Exception as e:
        return error_response(f'watchdog report error: {e}', 500)


@bp.route('/api/bot/analytics', methods=['GET'])
@check_role(['admin'])
def bot_get_analytics():
    """إحصائيات أداء البوت (للأدمن)."""
    try:
        from bot_agents import bot_analytics
        return success_response(bot_analytics(supabase))
    except Exception as e:
        return error_response(f'analytics error: {str(e)}', 500)


@bp.route('/api/escalations/run', methods=['POST'])
def escalations_run():
    """يبعت/يفكّر الموظفين بالعملاء المحوّلين (كل 30 دقيقة، ودفعة الصبح بعد الهدوء).
    محمي بـ CRON_SECRET. send عبر الـ QR gateway."""
    denied = _cron_denied()
    if denied:
        return denied
    try:
        import escalation
        return success_response(escalation.run_escalations(
            db, _sender('escalation')))
    except Exception as e:
        return error_response(f'escalations error: {str(e)}', 500)


@bp.route('/api/leads/hot-noreply/run', methods=['POST'])
def hot_lead_noreply_run():
    """ليدز 'ساخنة' من غير أي رد لأكتر من ساعتين — تنبيه للمدير/الأدمن.

    محمي بـCRON_SECRET زي باقي مسارات الكرون. المرة الواحدة بس لكل
    ليد (dedupe عبر activity_feed) — أول ما حد يتواصل معاه، الشرط
    (last_contact_at IS NULL) بيبطّل من نفسه.
    """
    denied = _cron_denied()
    if denied:
        return denied
    try:
        cutoff = (datetime.utcnow() - timedelta(hours=2)).isoformat()
        leads = db.table('leads').select(
            'id, name, phone, assigned_to, created_at'
        ).eq('quality', 'hot').eq('status', 'new').eq('is_active', True) \
            .lt('created_at', cutoff).is_('last_contact_at', 'null').limit(200).execute().data or []
        if not leads:
            return success_response({'flagged': 0, 'checked': 0})

        already = db.table('activity_feed').select('metadata').eq(
            'event_type', 'hot_lead_noreply').limit(3000).execute().data or []
        alerted_ids = {(a.get('metadata') or {}).get('lead_id') for a in already}

        managers = db.table('employees').select('id').in_(
            'role', ['admin', 'manager']).eq('is_active', True).execute().data or []

        flagged = 0
        for ld in leads:
            if ld['id'] in alerted_ids:
                continue
            agent_name = 'مش متعين'
            if ld.get('assigned_to'):
                with quiet('اسم مندوب الليد الساخن'):
                    a = db.table('employees').select('full_name').eq(
                        'id', ld['assigned_to']).single().execute().data
                    agent_name = (a or {}).get('full_name') or agent_name
            title = f"🔥 ليد ساخن من غير رد أكتر من ساعتين: {ld.get('name') or ld.get('phone')} — عند {agent_name}"
            for m in managers:
                try:
                    db.table('activity_feed').insert({
                        'employee_id': m['id'], 'event_type': 'hot_lead_noreply',
                        'title': title, 'message': '', 'icon': '🔥', 'is_public': False,
                        'metadata': {'lead_id': ld['id'], 'agent_id': ld.get('assigned_to')},
                    }).execute()
                    send_push_to_employee(m['id'], '🔥 ليد ساخن محتاج رد', title)
                except Exception:
                    logger.debug('فشل تنبيه ليد ساخن لموظف', exc_info=True)
            flagged += 1
        return success_response({'flagged': flagged, 'checked': len(leads)})
    except Exception as e:
        return error_response(f'hot lead check error: {str(e)}', 500)


@bp.route('/api/my/handoffs', methods=['GET'])
@require_auth
def my_handoffs():
    """تحويلات/محادثات البوت الخاصة بالموظف الحالي فقط (للأيجنت)."""
    try:
        r = db.table('lead_handoffs').select(
            'id, customer_name, customer_phone, status, summary, recommended_action, created_at'
        ).eq('employee_id', request.user_id).order('created_at', desc=True).limit(100).execute()
        return success_response({'handoffs': r.data or []})
    except Exception:
        return success_response({'handoffs': []})


@bp.route('/api/handoffs', methods=['GET'])
@check_role(['admin', 'manager'])
def list_handoffs():
    """سجل تحويل العملاء للموظفين + حالتها (للمدير)."""
    try:
        q = db.table('lead_handoffs').select('*').order('created_at', desc=True).limit(200)
        status = request.args.get('status')
        if status:
            q = q.eq('status', status)
        rows = q.execute()
        return success_response({'handoffs': rows.data or []})
    except Exception:
        return success_response({'handoffs': []})


@bp.route('/api/handoffs/stats', methods=['GET'])
@check_role(['admin', 'manager'])
def handoffs_stats():
    """لكل موظف: مين معاه، كام عميل، كام اتصال/رسالة/متابعة (للمدير)."""
    try:
        import escalation
        return success_response({'employees': escalation.employee_stats(supabase)})
    except Exception as e:
        return error_response(f'stats error: {str(e)}', 500)


@bp.route('/api/bot/outreach/harvest', methods=['POST'])
@check_role(['admin'])
def bot_outreach_harvest():
    """يحصد كل الأرقام المعروفة ويضمن إنها موجودة كـ leads (للأدمن)."""
    try:
        import outreach
        return success_response(outreach.harvest_numbers(supabase))
    except Exception as e:
        return error_response(f'harvest error: {str(e)}', 500)


@bp.route('/api/bot/outreach/run', methods=['POST'])
def bot_outreach_run():
    """يبعت قالب التواصل الجماعي على باتش (resumable). شغّلها يومياً لحد ما تخلّص.
    محمي بـ CRON_SECRET (X-Cron-Secret).
    Body/Query: template (اسم القالب المعتمد), language (افتراضي ar), daily_cap.
    """
    # ⚠️ كان فيه شرط تالت هنا: `and not getattr(request, 'user_id', None)`
    # المفروض معناه «أو دور admin» زي ما الـdocstring كان بيقول. بس
    # المسار ده مالوش `@require_auth`، يعني `request.user_id` **عمره
    # ما بيتحط** — الشرط كان بيتحقق دايماً وماكانش بيفتح لحد. الأدمن
    # اللي بينده من الواجهة كان بياخد 403 زي أي حد.
    #
    # شيلناه بدل ما نسيبه شرط ميت بيوسّع الحارس من غير فايدة. لو
    # عايز الأدمن ينده المسار فعلاً، النمط الشغّال موجود في
    # app.py عند `/api/leads/followup-sweep` — بيتحقق من الـJWT صريح.
    denied = _cron_denied()
    if denied:
        return denied
    try:
        import outreach
        body = request.get_json(silent=True) or {}
        template = body.get('template') or request.args.get('template') or os.getenv('OUTREACH_TEMPLATE', '')
        language = body.get('language') or 'ar'
        daily_cap = int(body.get('daily_cap') or request.args.get('daily_cap') or 1000)
        if not template:
            return error_response('template مطلوب — لازم قالب معتمد من Meta', 400)

        def _send(phone, tpl, lang, variables):
            return whatsapp_client.send_template(phone, tpl, lang, variables)

        result = outreach.run_bulk_outreach(db, _send, template, language, daily_cap)
        return success_response(result)
    except Exception as e:
        return error_response(f'outreach error: {str(e)}', 500)


# ==================== WHATSAPP via QR (Baileys gateway) ====================
# Multi-account WhatsApp linked by QR. A separate Node gateway holds the live
# sockets; these endpoints manage accounts and bridge messages in/out.

def _verify_gateway_secret() -> bool:
    secret = os.getenv('WA_GATEWAY_SECRET', '')
    return bool(secret) and hmac.compare_digest(
        request.headers.get('X-Gateway-Secret') or '', secret)


def _wa_upsert_chat(account_id, chat_jid, name=None, phone=None, is_group=False):
    """Find or create a wa_chats row; returns its id (or None)."""
    try:
        existing = db.table('wa_chats').select('id').eq(
            'account_id', account_id
        ).eq('chat_jid', chat_jid).limit(1).execute()
        if existing.data:
            chat_id = existing.data[0]['id']
            db.table('wa_chats').update({
                'name': name, 'phone': phone,
                'last_message_at': datetime.utcnow().isoformat(),
            }).eq('id', chat_id).execute()
            return chat_id
        created = db.table('wa_chats').insert({
            'account_id': account_id, 'chat_jid': chat_jid, 'name': name,
            'phone': phone, 'is_group': is_group,
            'last_message_at': datetime.utcnow().isoformat(),
        }).execute()
        return (created.data or [{}])[0].get('id')
    except Exception as e:
        logger.error('wa_upsert_chat failed: %s', e)
        return None


def _wa_ensure_lead(phone, name=None):
    """Create a lead for a WhatsApp number if it doesn't exist (dedupe by phone)."""
    if not phone:
        return None
    try:
        # ⚠️ التنضيف القديم (`lstrip('+').replace(' ','')`) بيسيب
        # الشرط والأقواس، فـ`+971-50-123` و`971 50 123` كانوا مفتاحين
        # مختلفين لنفس العميل. `clean_phone` بتشيل أي حاجة مش رقم.
        _lead, _new = upsert_lead(db, {
            'name': name or 'عميل واتساب', 'phone': phone,
            'phone_clean': clean_phone(phone),
            'source': 'whatsapp_history', 'status': 'new', 'quality': 'cold',
        })
        return (_lead or {}).get('id')
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:839)', exc_info=True)
        return None


def _wa_refresh_analysis(account_id, chat_id, chat_jid, min_gap_min=10):
    """
    يحدّث ملخّص وتقييم المحادثة من الرسايل المخزّنة.

    ⚠️ **بيقرا ويكتب في قاعدة البيانات بس — عمره ما بيبعت حاجة.**
    ده اللي بيخلّي وضع المراقبة مفيد: صائب بيفهم المحادثة ويقدر
    ينبّه المدير، من غير ما العميل يحس إن حد تاني في النص.

    وبيتنفّذ كل ١٠ دقايق للمحادثة الواحدة على الأكثر — مش مع كل
    رسالة. المحادثة الواتساب بتيجي رسالة ورا رسالة، ونداء موديل
    على كل واحدة تكلفة من غير فايدة: الملخّص مابيتغيّرش بين
    «تمام» و«اوك».
    """
    if os.getenv('WA_AUTO_ANALYZE', '1').lower() not in ('1', 'true', 'yes', 'on'):
        return False
    if not chat_id:
        return False
    try:
        row = db.table('wa_chats').select('ai_analyzed_at, name, phone').eq(
            'id', chat_id).single().execute().data or {}
        last = row.get('ai_analyzed_at')
        if last:
            from datetime import datetime, timedelta, timezone
            prev = datetime.fromisoformat(str(last).replace('Z', '+00:00'))
            if datetime.now(timezone.utc) - prev < timedelta(minutes=min_gap_min):
                return False

        msgs = db.table('wa_messages').select('direction, body, ts').eq(
            'chat_id', chat_id).order('ts', desc=True).limit(40).execute().data or []
        if not msgs:
            return False
        msgs = list(reversed(msgs))

        res = ai_client.analyze_chat(row.get('name'), row.get('phone'), msgs)
        db.table('wa_chats').update({
            'ai_summary': res.get('summary'), 'ai_score': res.get('score'),
            'ai_status': res.get('status'),
            'ai_analyzed_at': datetime_now_iso(),
        }).eq('id', chat_id).execute()
        return True
    except Exception as e:
        # ⚠️ **مش مكتوم.** فشل التحليل مابيوقّفش تسجيل الرسايل
        # (اللي فوق خلص خلاص)، بس لازم يبان — عشان «الملخّص قديم»
        # يبقى سؤال ليه إجابة في اللوج.
        logger.warning('wa: فشل تحديث تحليل المحادثة %s: %s', chat_id, e)
        return False


def datetime_now_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _wa_analyze_chats(account_id, chats):
    """Run AI analysis over a batch of chats and store summary/score on wa_chats."""
    if os.getenv('WA_AUTO_ANALYZE', '1').lower() not in ('1', 'true', 'yes', 'on'):
        return
    for ch in chats or []:
        try:
            res = ai_client.analyze_chat(ch.get('name'), ch.get('phone'), ch.get('messages') or [])
            db.table('wa_chats').update({
                'ai_summary': res.get('summary'), 'ai_score': res.get('score'),
                'ai_status': res.get('status'),
            }).eq('account_id', account_id).eq('chat_jid', ch.get('jid')).execute()
        except Exception:
            logger.debug('عطل مكتوم في modules/messaging.py:852', exc_info=True)
            continue


# ---- Admin: account management ----

@bp.route('/api/wa/accounts', methods=['POST'])
@check_role(['admin'])
@audit_log('wa_account_create', 'wa_account')
def wa_create_account():
    """إنشاء حساب واتساب جديد وبدء الربط (يطلّع QR)."""
    data = request.json or {}
    label = (data.get('label') or '').strip()
    if not label:
        return error_response('اسم الحساب مطلوب', 400)
    try:
        row = db.table('wa_accounts').insert({
            'label': label, 'team_id': data.get('team_id'),
            'status': 'connecting', 'provider': data.get('provider', 'baileys'),
            'created_by': request.user_id,
        }).execute()
        acc = (row.data or [{}])[0]

        # ⚠️ نتيجة `start_session` كانت **بتترمي**. لو الجيتواي مش
        # شغّال أو مش متظبط، الحساب بيتعمل بحالة «جاري الربط» ومحدش
        # بدأ جلسة — فالواجهة تفضل تستنى QR مش جاي أبداً، والمستخدم
        # مش عارف إن فيه حاجة أصلاً واقفة.
        res = wa_gateway.start_session(acc.get('id'))
        if not res.get('ok'):
            reason = res.get('reason') or res.get('error') or 'unknown'
            logger.error('wa start_session failed for %s: %s',
                         acc.get('id'), reason)
            with quiet():
                db.table('wa_accounts').update(
                    {'status': 'disconnected'}).eq('id', acc.get('id')).execute()
            return success_response(
                {**acc, 'gateway_error': reason},
                'الحساب اتعمل بس **بوابة الواتساب مش شغّالة** — '
                'مفيش QR هيطلع. راجع الجيتواي وبعدين اضغط «إعادة اتصال».')
        return success_response(acc, 'تم إنشاء الحساب — امسح الـ QR للربط')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/wa/channel-status', methods=['GET'])
@check_role(['owner', 'admin', 'manager'])
def wa_channel_status():
    """Report current prerequisites without treating stored credentials as a connection."""
    import requests
    missing = [label for value, label in (
        (whatsapp_client.PHONE_ID, 'معرّف رقم واتساب الرسمي'),
        (whatsapp_client.TOKEN, 'رمز الوصول من ميتا'),
        (WHATSAPP_APP_SECRET, 'مفتاح التحقق من رسائل تطبيق ميتا'),
        (os.getenv('WHATSAPP_VERIFY_TOKEN') or FB_VERIFY_TOKEN, 'رمز ربط استقبال الرسائل'),
    ) if not value]
    official = {'state': 'incomplete', 'missing': missing,
                'message': 'ربط واتساب الرسمي غير مكتمل؛ استقبال رسائل العملاء غير جاهز'}
    if not missing:
        try:
            response = requests.get(
                whatsapp_client.API_URL + '/' + whatsapp_client.PHONE_ID,
                params={'fields': 'verified_name,display_phone_number,quality_rating'},
                headers={'Authorization': 'Bearer ' + whatsapp_client.TOKEN}, timeout=5)
            value = response.json()
            if response.ok and value.get('id'):
                official.update(state='configured', verified_name=value.get('verified_name'),
                                message='ميتا تقبل بيانات الرقم؛ اكتمال الاستقبال والرد يتأكد برسالة اختبار واردة')
            else:
                official.update(state='provider_error', error_code=(value.get('error') or {}).get('code'),
                                message='ميتا رفضت التحقق من الرقم؛ بيانات الربط تحتاج مراجعة')
        except (requests.RequestException, ValueError):
            logger.warning('WhatsApp channel status could not verify provider response')
            official.update(state='unknown', message='تعذّر التحقق من ميتا الآن؛ حالة الاتصال غير مؤكدة')
    try:
        accounts = db.table('wa_accounts').select('status,bot_enabled').execute().data or []
    except Exception:
        logger.exception('WhatsApp channel status could not read linked accounts')
        return error_response('تعذّر قراءة حالة حسابات واتساب', 503)
    return success_response({'official': official,
        'qr_connected': sum(a.get('status') == 'connected' for a in accounts),
        'bot_enabled': os.getenv('WA_BOT_ENABLED', '0').lower() in ('1', 'true', 'yes', 'on')})


@bp.route('/api/wa/accounts', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_list_accounts():
    """كل حسابات الواتساب + حالتها."""
    try:
        rows = db.table('wa_accounts').select(
            'id, label, phone, status, provider, team_id, last_seen, '
            'created_at, bot_enabled, owner_employee_id'
        ).order('created_at', desc=True).execute()
        accounts = rows.data or []

        # ⚠️ اسم الصاحب بيتجاب بطلب منفصل مش بـJOIN — PostgREST
        # بيرجّع علاقات متداخلة، والواجهة كانت هتحتاج تفكّها. ده
        # طلب واحد زيادة على جدول صغير، والمقابل إن الشكل بيفضل مسطّح.
        ids = {a.get('owner_employee_id') for a in accounts if a.get('owner_employee_id')}
        names = {}
        if ids:
            with quiet('قراءة أسماء أصحاب أرقام الواتساب'):
                emps = db.table('employees').select('id, full_name').in_(
                    'id', list(ids)).execute().data or []
                names = {e['id']: e.get('full_name') for e in emps}
        for a in accounts:
            a['owner_name'] = names.get(a.get('owner_employee_id'))
            # وضع الرقم في كلمة واحدة — الواجهة مش محتاجة تحسبه
            a['mode'] = 'يرد' if a.get('bot_enabled') else 'مراقبة'
        return success_response({'accounts': accounts})
    except Exception:
        return success_response({'accounts': []})


@bp.route('/api/wa/accounts/<account_id>/qr', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_account_qr(account_id):
    """يجيب الـ QR الحالي للحساب من الـ gateway."""
    return success_response(wa_gateway.get_qr(account_id))


@bp.route('/api/wa/accounts/<account_id>/logout', methods=['POST'])
@check_role(['admin'])
@audit_log('wa_account_logout', 'wa_account')
def wa_account_logout(account_id):
    wa_gateway.logout(account_id)
    with quiet():
        db.table('wa_accounts').update({'status': 'disconnected'}).eq('id', account_id).execute()
    return success_response({}, 'تم فصل الحساب')


@bp.route('/api/wa/accounts/<account_id>/reconnect', methods=['POST'])
@check_role(['admin'])
@audit_log('wa_account_reconnect', 'wa_account')
def wa_account_reconnect(account_id):
    """إعادة الاتصال بحساب مفصول — يبدأ جلسة جديدة فيطلّع QR للمسح."""
    res = wa_gateway.start_session(account_id)
    if not res.get('ok'):
        reason = res.get('reason') or res.get('error') or 'unknown'
        logger.error('wa reconnect failed for %s: %s', account_id, reason)
        return error_response(
            f'بوابة الواتساب مش مستجيبة ({reason}) — مفيش QR هيطلع.', 503)
    with quiet():
        db.table('wa_accounts').update({'status': 'connecting'}).eq('id', account_id).execute()
    return success_response({}, 'جاري إعادة الاتصال — امسح الـ QR')


@bp.route('/api/wa/accounts/<account_id>', methods=['DELETE'])
@check_role(['admin'])
@audit_log('wa_account_delete', 'wa_account')
def wa_account_delete(account_id):
    wa_gateway.logout(account_id)
    with quiet():
        db.table('wa_accounts').delete().eq('id', account_id).execute()
    return success_response({}, 'تم حذف الحساب')


@bp.route('/api/wa/my/chats', methods=['GET'])
@check_role(['admin', 'manager', 'sales_agent'])
def wa_my_chats():
    """
    صندوق وارد المندوب — محادثات عملائه هو بس.

    كان الوصول للمحادثات أدمن ومدير فقط، يعني المندوب بيدّي واتساب
    موبايله للنظام وماياخدش منه فايدة. الأداة اللي بتراقب بس الناس
    بتقاومها؛ اللي بتشيل شغل بيستخدموها. ده اللي بيخلّي الربط مكسب
    للمندوب مش عبء.
    """
    if _my_role() in ('admin', 'manager', 'owner'):
        lead_ids = None          # بيشوفوا الكل زي الأول
    else:
        lead_ids = _wa_my_lead_ids()
        if not lead_ids:
            return success_response({'chats': []})
    try:
        q = db.table('wa_chats').select('*').eq('is_group', False)
        if lead_ids is not None:
            q = q.in_('lead_id', lead_ids)
        rows = q.order('last_message_at', desc=True).limit(300).execute()
        return success_response({'chats': rows.data or []})
    except Exception:
        return success_response({'chats': []})


# ══════════════════════════════════════════════════════════════════
#  الحجز التحقيقي
# ══════════════════════════════════════════════════════════════════

@bp.route('/api/wa/holds', methods=['POST'])
@require_permission('wa.hold.manage')
@audit_log('wa_hold_start', 'employee')
def wa_hold_start():
    """
    بدء حجز تحقيقي على حساب واتساب.

    Body: {"account_id": "...", "subject_id": "...", "reason": "..."}

    من لحظة التفعيل، **كل** محادثات الحساب تتسجّل — مش محادثات
    العملاء بس. السبب مطلوب مكتوب: هو اللي بيفرّق بين تحقيق في
    واقعة محددة وبين تجسّس عام، وهو الفرق اللي بيحدد لو الدليل
    هيقف قدام محامي ولا لأ.
    """
    b = request.get_json() or {}
    account_id, subject_id = b.get('account_id'), b.get('subject_id')
    reason = (b.get('reason') or '').strip()
    if not account_id or not subject_id:
        return error_response('account_id و subject_id مطلوبين', 400)
    if len(reason) < 10:
        return error_response('اكتب سبب واضح للحجز (10 حروف على الأقل)', 400)
    try:
        res = db.table('wa_holds').insert({
            'account_id': account_id, 'subject_id': subject_id,
            'reason': reason, 'started_by': request.user_id, 'active': True,
        }).execute()
    except Exception as e:
        return error_response(f'تعذّر بدء الحجز (يمكن فيه حجز نشط بالفعل): {e}', 409)
    _wa_log_access('hold_start', subject_id=subject_id, reason=reason)
    return success_response({'hold': (res.data or [{}])[0] if res.data else {}},
                            'الحجز اتفعّل — التسجيل الكامل شغّال من دلوقتي')


@bp.route('/api/wa/holds/<hold_id>', methods=['DELETE'])
@require_permission('wa.hold.manage')
@audit_log('wa_hold_end', 'employee')
def wa_hold_end(hold_id):
    """إنهاء الحجز — الحساب يرجع لتسجيل محادثات العملاء بس."""
    try:
        res = db.table('wa_holds').update({
            'active': False, 'ended_by': request.user_id,
            'ended_at': datetime.utcnow().isoformat(),
        }).eq('id', hold_id).eq('active', True).execute()
        if not res.data:
            return error_response('مفيش حجز نشط بالمعرّف ده', 404)
    except Exception as e:
        return error_response(f'تعذّر الإنهاء: {e}', 500)
    _wa_log_access('hold_end', subject_id=(res.data[0] or {}).get('subject_id'))
    return success_response({}, 'الحجز اتقفل')


@bp.route('/api/wa/holds', methods=['GET'])
@require_permission('wa.hold.manage')
def wa_hold_list():
    try:
        rows = db.table('wa_holds').select('*').order(
            'started_at', desc=True).limit(100).execute()
        return success_response({'holds': rows.data or []})
    except Exception:
        return success_response({'holds': []})


# ══════════════════════════════════════════════════════════════════
#  التصدير كدليل
# ══════════════════════════════════════════════════════════════════

@bp.route('/api/wa/chats/<chat_id>/export', methods=['POST'])
@require_permission('wa.investigate')
@audit_log('wa_chat_export', 'wa_chat')
def wa_chat_export(chat_id):
    """
    تصدير محادثة كاملة بسلسلة الهاش — للاستخدام كدليل.

    Body: {"reason": "..."}  (مطلوب)

    بيرجّع كل رسالة ومعاها `wa_msg_id` (المعرّف الأصلي من واتساب،
    مش رقم من عندنا) والتوقيت وبصمة السلسلة، **وحالة التحقق**:
    لو حد عدّل أو مسح رسالة في النص، السلسلة بتتكسر عند النقطة دي
    والتصدير بيقولها صراحةً بدل ما يخفيها.

    تصدير بيقول "فيه كسر في السلسلة عند الرسالة ٤٧" أصدق — وأقوى —
    من تصدير بيدّعي إن كله سليم.
    """
    reason = ((request.get_json() or {}).get('reason') or '').strip()
    if len(reason) < 10:
        return error_response('اكتب سبب التصدير (10 حروف على الأقل)', 400)

    try:
        chat = db.table('wa_chats').select('*').eq('id', chat_id).single().execute()
        if not chat.data:
            return error_response('المحادثة غير موجودة', 404)
        rows = db.table('wa_messages').select('*').eq(
            'chat_id', chat_id).order('ts', desc=False).limit(5000).execute()
    except Exception as e:
        return error_response(f'تعذّر التصدير: {e}', 500)

    msgs = rows.data or []
    broken_at, prev = None, None
    for i, m in enumerate(msgs):
        expected = _wa_row_hash(prev, m.get('wa_msg_id'), m.get('direction'),
                                m.get('body'), m.get('ts'))
        if m.get('row_hash') and m['row_hash'] != expected and broken_at is None:
            broken_at = i + 1
        prev = m.get('row_hash')

    _wa_log_access('export', chat_id=chat_id, reason=reason)

    return success_response({
        'chat': chat.data,
        'messages': msgs,
        'message_count': len(msgs),
        'exported_by': request.user_id,
        'exported_at': datetime.utcnow().isoformat(),
        'reason': reason,
        'integrity': {
            'verified': broken_at is None,
            'broken_at_message': broken_at,
            'note': ('السلسلة سليمة — مفيش تعديل بعد التخزين'
                     if broken_at is None else
                     f'⚠️ السلسلة مكسورة عند الرسالة رقم {broken_at} — '
                     'يعني اتعدّلت أو اتمسحت رسالة قبلها'),
        },
    })


@bp.route('/api/wa/access-log', methods=['GET'])
@require_permission('wa.investigate')
def wa_access_log():
    """مين وصل لمحادثات مين. بيحميك إنت الأول."""
    try:
        rows = db.table('wa_access_log').select(
            # تحديد العلاقة بالعمود مش باسم القيد — أقل عرضة للكسر.
            # (wa_access_log فيه actor_id و subject_id، والتاني من غير FK،
            #  بس التحديد الصريح بيحمينا لو اتضاف FK عليه بعدين.)
            '*, employees!actor_id(full_name)'
        ).order('created_at', desc=True).limit(200).execute()
        return success_response({'entries': rows.data or []})
    except Exception:
        try:
            rows = db.table('wa_access_log').select('*').order(
                'created_at', desc=True).limit(200).execute()
            return success_response({'entries': rows.data or []})
        except Exception:
            return success_response({'entries': []})


@bp.route('/api/wa/accounts/<account_id>/bot', methods=['POST'])
@check_role(['admin'])
@audit_log('wa_account_bot_toggle', 'wa_account')
def wa_account_toggle_bot(account_id):
    """
    تشغيل/إطفاء البوت على حساب واتساب.

    Body: {"enabled": true|false}

    مطفي = مراقبة وتسجيل بس. الرسايل بتتخزّن عادي، بس البوت
    مايردّش ومفيش تصعيد تلقائي. ده الوضع المناسب لأرقام المندوبين
    اللي بيتابعوا عملاءهم بنفسهم.

    التغيير بيتسجّل في admin_audit_log — مين شغّل البوت على أنهي
    رقم وإمتى سؤال هيتسأل يوم ما البوت يرد رد غلط.
    """
    body = request.get_json() or {}
    if 'enabled' not in body:
        return error_response('enabled مطلوب (true أو false)', 400)
    enabled = bool(body['enabled'])

    # ⚠️ **البوت ممنوع يشتغل على رقم موظف.** الرقم اللي ليه صاحب
    # هو رقم بني آدم بيكلّم عملاءه بنفسه؛ بوت بيرد بدله على واتساب
    # الشخصي مش ميزة — ده رد بيتنسب لموظف ماقالوش.
    # الحماية هنا مش في الواجهة عن قصد: زرار في الواجهة ممكن
    # يتخطّى بطلب مباشر، والفحص ده مايتخطّاش.
    if enabled:
        try:
            acc = db.table('wa_accounts').select(
                'owner_employee_id').eq('id', account_id).single().execute()
        except Exception as e:
            return error_response(f'تعذّر قراءة الحساب: {e}', 500)
        if (acc.data or {}).get('owner_employee_id'):
            return error_response(
                'الرقم ده مربوط بموظف — البوت مايردش على رقم موظف. '
                'شيل ربط الموظف الأول لو ده رقم الشركة فعلاً.', 400)

    try:
        res = db.table('wa_accounts').update(
            {'bot_enabled': enabled}).eq('id', account_id).execute()
        if not res.data:
            return error_response('الحساب غير موجود', 404)
    except Exception as e:
        return error_response(f'تعذّر التحديث: {e}', 500)
    return success_response(
        {'account_id': account_id, 'bot_enabled': enabled},
        'البوت اشتغل على الحساب ✅' if enabled else 'الحساب بقى مراقبة بس 👁️')


@bp.route('/api/wa/accounts/<account_id>/owner', methods=['PUT'])
@check_role(['admin'])
@audit_log('wa_account_owner', 'wa_account')
def wa_account_set_owner(account_id):
    """
    مين صاحب الرقم ده؟

    Body: {"employee_id": "uuid"} أو {"employee_id": null} لرقم الشركة.

    **ليه ده مهم:** من غيره كل الأرقام المتربطة شكلها واحد، ومحدش
    يعرف الرقم ده بتاع مين. ولما يتقال «الرقم ده بيرد غلط» أو
    «الرقم ده لازم يتفصل»، السؤال الأول بيبقى «بتاع مين؟» ومفيش
    إجابة في النظام.

    الرقم اللي `owner_employee_id = null` هو **رقم الشركة** —
    وهو الوحيد اللي المفروض البوت يشتغل عليه.
    """
    body = request.get_json() or {}
    if 'employee_id' not in body:
        return error_response('employee_id مطلوب (أو null لرقم الشركة)', 400)
    emp_id = body['employee_id'] or None

    if emp_id:
        try:
            e = db.table('employees').select('id, is_active').eq(
                'id', emp_id).single().execute()
            if not (e.data or {}).get('is_active'):
                return error_response('الموظف ده مش نشط', 400)
        except Exception:
            return error_response('الموظف ده مش موجود', 404)

    try:
        res = db.table('wa_accounts').update(
            {'owner_employee_id': emp_id}).eq('id', account_id).execute()
        if not res.data:
            return error_response('الحساب غير موجود', 404)
    except Exception as e:
        return error_response(f'تعذّر التحديث: {e}', 500)

    return success_response(
        {'account_id': account_id, 'owner_employee_id': emp_id},
        'الرقم اتربط بالموظف ✅' if emp_id else 'الرقم بقى رقم الشركة 🏢')


@bp.route('/api/wa/accounts/<account_id>/chats', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_account_chats(account_id):
    """محادثات حساب معيّن."""
    try:
        rows = db.table('wa_chats').select('*').eq(
            'account_id', account_id
        ).order('last_message_at', desc=True).limit(500).execute()
        return success_response({'chats': rows.data or []})
    except Exception:
        return success_response({'chats': []})


@bp.route('/api/wa/chats/<chat_id>/messages', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_chat_messages(chat_id):
    try:
        rows = db.table('wa_messages').select('*').eq(
            'chat_id', chat_id
        ).order('ts', desc=False).limit(300).execute()
        return success_response({'messages': rows.data or []})
    except Exception:
        return success_response({'messages': []})


@bp.route('/api/wa/conversations', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_all_conversations():
    """كل المحادثات عبر كل الحسابات."""
    try:
        rows = db.table('wa_chats').select(
            '*, wa_accounts(label)'
        ).order('last_message_at', desc=True).limit(500).execute()
        return success_response({'conversations': rows.data or []})
    except Exception:
        return success_response({'conversations': []})


@bp.route('/api/wa/send', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def wa_send_message():
    """إرسال رسالة يدوية من موظف عبر حساب مربوط."""
    data = request.json or {}
    account_id = data.get('account_id')
    to = data.get('to')
    text = (data.get('text') or '').strip()
    if not account_id or not to or not text:
        return error_response('account_id و to و text مطلوبين', 400)
    dedicated = os.getenv('WA_INBOUND_ONLY_ACCOUNT_ID', '').strip()
    if dedicated:
        if account_id != dedicated:
            return error_response('This number is not configured for this company', 400)
        # Keep the canonical LID chat when the UI submits its resolved phone.
        known = db.table('wa_chats').select('chat_jid,phone,name').eq('account_id', dedicated).eq('phone', str(to).split('@')[0].lstrip('+')).limit(1).execute().data or []
        chat = known[0] if known else {}
        jid = chat.get('chat_jid') or (str(to) if '@' in str(to) else str(to).lstrip('+') + '@s.whatsapp.net')
        res = wa_gateway.send_message(account_id, jid, text, reason='manual')
        if not isinstance(res, dict) or res.get('ok') is not True or not res.get('message_id'):
            return error_response('WhatsApp did not confirm sending; do not repeat automatically', 503)
        from wa_inbound_only import ingest
        import time
        ingest(os.getenv('DEFAULT_ORG_ID'), {'account_id': account_id, 'chat_jid': jid,
            'from': chat.get('phone') or str(to).split('@')[0], 'name': chat.get('name'),
            'body': text, 'direction': 'outbound', 'wa_msg_id': res['message_id'], 'timestamp': time.time()})
        return success_response(res)
    # إرسال يدوي — موظف ضاغط زرار، مش رسالة آلية
    res = wa_gateway.send_message(account_id, to, text, reason='manual')
    if not isinstance(res, dict) or res.get('ok') is not True or res.get('skipped'):
        return error_response('WhatsApp did not confirm sending. Check before retrying.', 502)
    # ✋ موظف رد بنفسه من شاشة الـCRM → البوت يسكت في الشات ده، زي
    # الرد من الموبايل (الرسالة دي مابترجعش من البوابة فلازم هنا).
    _to_phone = str(to).split('@')[0].lstrip('+')
    if _to_phone.isdigit() and '@g.us' not in str(to):
        try:
            from bot_agents import mark_human_takeover
            mark_human_takeover(db, _to_phone)
        except Exception:
            logger.warning('تعذّر إسكات البوت بعد رد الموظف لـ%s', _to_phone, exc_info=True)
    with quiet():
        chat_id = _wa_upsert_chat(account_id, to, phone=to)
        db.table('wa_messages').insert({
            'account_id': account_id, 'chat_id': chat_id, 'direction': 'outbound',
            'body': text, 'type': 'text',
        }).execute()
    return success_response(res)


# ═══════════════════════════════════════════════════════════════════
#  وسائط الواتساب — بروكسي موثّق
# ═══════════════════════════════════════════════════════════════════
#  ⚠️ الجيتواي كان بيبعت `http://localhost:8088/media/<file>` وده
#  كان بيتخزّن في القاعدة وبيترسم في الواجهة. جوّه دوكر `localhost`
#  معناها كونتينر فلاسك مش الجيتواي، والمنفذ مربوط على 127.0.0.1
#  أصلاً — فمتصفح المستخدم عمره ما كان هيوصله. كل صور ومستندات
#  الواتساب كانت مكسورة في العرض.
#
#  دلوقتي الجيتواي بيبعت مسار نسبي، وبنخزّن رابط **بروكسي** بيعدّي
#  من فلاسك: التوثيق بيتفحص هنا، والسر بيتبعت للجيتواي من هنا.
#  المتصفح مايشوفش الجيتواي ولا سره خالص.

_WA_MEDIA_PREFIX = '/api/wa/media/'


def _wa_media_proxy_url(gateway_path):
    """`/media/ABC.ogg` → `/api/wa/media/ABC.ogg`. بيسيب أي حاجة تانية."""
    if not gateway_path:
        return None
    name = str(gateway_path).rsplit('/', 1)[-1]
    return _WA_MEDIA_PREFIX + name if name else None


@bp.route('/api/wa/media/<path:name>', methods=['GET'])
@require_auth
def wa_media_proxy(name):
    """بيقدّم ملف وسائط من جيتواي الواتساب للمستخدم الموثّق."""
    from flask import Response as _Resp

    # اسم الملف من الجيتواي هو `<wa_msg_id>.<ext>` — مفيش مسارات.
    # أي شرطة مايلة أو نقطتين = محاولة خروج، بترفض.
    if '/' in name or '\\' in name or '..' in name:
        return error_response('اسم ملف غير صالح', 400)

    data = wa_gateway.fetch_media('/media/' + name)
    if data is None:
        return error_response('الملف مش متاح', 404)

    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    ctype = {
        'jpeg': 'image/jpeg', 'jpg': 'image/jpeg', 'png': 'image/png',
        'ogg': 'audio/ogg', 'mp4': 'video/mp4', 'pdf': 'application/pdf',
    }.get(ext, 'application/octet-stream')

    resp = _Resp(data, mimetype=ctype)
    # نفس تحصين تقديم الملفات في app.py: منع التنفيذ والتخمين
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['Content-Security-Policy'] = (
        "default-src 'none'; img-src 'self'; media-src 'self'")
    resp.headers['Cache-Control'] = 'private, max-age=300'
    if ctype == 'application/octet-stream':
        resp.headers['Content-Disposition'] = 'attachment'
    return resp


# ---- Internal: called by the Node gateway (secret-protected) ----

@bp.route('/api/wa/gateway/status', methods=['POST'])
def wa_gateway_status():
    if not _verify_gateway_secret():
        return error_response('unauthorized', 401)
    data = request.json or {}
    acc_id = data.get('account_id')
    if not acc_id:
        return error_response('account_id required', 400)
    # تجاهل أي account_id مش UUID صالح (زي testqr) عشان مايضربش الداتابيز بـ 400
    import uuid as _uuid
    try:
        _uuid.UUID(str(acc_id))
    except (ValueError, AttributeError, TypeError):
        return success_response({'skipped': True})
    upd = {'status': data.get('status', 'connecting')}
    if data.get('phone'):
        upd['phone'] = data['phone']
    if data.get('status') == 'connected':
        upd['last_seen'] = datetime.utcnow().isoformat()
    with quiet():
        db.table('wa_accounts').update(upd).eq('id', acc_id).execute()
    return success_response({})


# ═══════════════════════════════════════════════════════════════════
#  سلسلة الهاش — كشف العبث على الرسايل المخزّنة
# ═══════════════════════════════════════════════════════════════════
#  بصمة كل رسالة بتشمل بصمة اللي قبلها في نفس المحادثة. لو حد عدّل
#  أو مسح رسالة في النص، السلسلة بتتكسر عند النقطة دي وبتبان في
#  التحقق. دي مش حماية من الحذف — دي إثبات إن اللي موجود ماتعدلش.
#
#  من غيرها، أي شات تطلّعه من قاعدة بيانات إنت الأدمن عليها بيترد
#  عليه بـ«إنت كاتبه بإيدك».

def _wa_last_hash(chat_id):
    try:
        r = db.table('wa_messages').select('row_hash').eq(
            'chat_id', chat_id).order('ts', desc=True).limit(1).execute()
        return (r.data or [{}])[0].get('row_hash') if r.data else None
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:1261)', exc_info=True)
        return None


def _wa_row_hash(prev_hash, wa_msg_id, direction, body, ts):
    payload = '|'.join([prev_hash or 'GENESIS', str(wa_msg_id or ''),
                        direction, body or '', str(ts or '')])
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _wa_bot_enabled(account_id):
    """
    هل البوت مسموح له يرد على الحساب ده؟

    الحساب اللي `bot_enabled = false` وضعه «مراقبة»: الرسايل بتتسجّل
    عادي، بس مفيش رد تلقائي ولا تصعيد. ده الوضع الصح لأرقام المندوبين
    الشخصية — التسجيل مطلوب، والبوت اللي يرد بدل المندوب على عميله
    كارثة.

    بيفشل **مغلق**: أي خطأ = البوت ساكت. رد غلط من بوت على عميل
    أغلى من رد متأخر من إنسان.
    """
    if not account_id:
        return False
    try:
        r = db.table('wa_accounts').select('bot_enabled').eq(
            'id', account_id).single().execute()
        return bool((r.data or {}).get('bot_enabled'))
    except Exception as e:
        logger.warning('wa: تعذّر قراءة bot_enabled للحساب %s: %s', account_id, e)
        return False


def _wa_account_on_hold(account_id):
    """هل الحساب ده تحت حجز تحقيقي نشط؟ (بيفشل مغلق = مفيش حجز)"""
    if not account_id:
        return False
    try:
        r = db.table('wa_holds').select('id').eq(
            'account_id', account_id).eq('active', True).limit(1).execute()
        return bool(r.data)
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:1302)', exc_info=True)
        return False


def _wa_log_access(action, chat_id=None, subject_id=None, reason=None):
    """سجل مين وصل لإيه. بيحمي المحقّق زي ما بيحمي المتحقَّق معاه."""
    with quiet():
        db.table('wa_access_log').insert({
            'actor_id': getattr(request, 'user_id', None),
            'action': action,
            'chat_id': chat_id,
            'subject_id': subject_id,
            'reason': reason,
            # ⚠️ العنوان الحقيقي مش الهيدر الخام. السجل ده «بيحمي
            # المحقّق زي ما بيحمي المتحقَّق معاه» — وعنوان مزوّر
            # بيلغي الحمايتين.
            'ip_address': _client_ip(),
        }).execute()


def _wa_my_lead_ids():
    """الليدز المتعيّنة للمستخدم الحالي — أساس صندوق وارد المندوب."""
    try:
        r = db.table('leads').select('id').eq(
            'assigned_to', request.user_id).eq('is_active', True).limit(2000).execute()
        return [x['id'] for x in (r.data or [])]
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (modules/messaging.py:1325)', exc_info=True)
        return []


def _wa_lead_id(phone):
    """معرّف الليد المطابق للرقم — أو None."""
    if not phone:
        return None
    try:
        r = db.table('leads').select('id').eq(
            'phone_clean', phone).eq('is_active', True).limit(1).execute()
        return (r.data or [{}])[0].get('id') if r.data else None
    except Exception as e:
        logger.warning('wa: تعذّر البحث عن ليد للرقم %s: %s', phone, e)
        return None


# ── وسم مصدر الإرسال ──
#
# ٣ مسارات (التصعيد والبوت) بتاخد دالة الإرسال **كوسيط** وبتنديها
# جوّه. تغيير توقيعها كلها عشان تمرّر السبب تغيير واسع ملوش لازمة —
# اللفّة دي بتثبّت السبب في مكان النداء وبس.
def _sender(reason):
    def _send(account_id, to, text=None, media=None):
        return wa_gateway.send_message(account_id, to, text, media, reason=reason)
    return _send


def _wa_is_customer(phone):
    """هل الرقم ده عميل مسجّل عندنا؟"""
    if not phone:
        return False
    try:
        r = db.table('leads').select('id').eq(
            'phone_clean', phone).eq('is_active', True).limit(1).execute()
        return bool(r.data)
    except Exception as e:
        logger.warning('wa: تعذّر التحقق إن %s عميل: %s', phone, e)
        # نفشل **مغلق**: لو مش متأكدين، مانخزّنش. تسجيل محادثة
        # شخصية بالغلط أسوأ من ضياع رسالة عميل.
        return False


# ═══════════════ بوت التأهيل (٦ أسئلة، من غير AI) ═══════════════
# الحالة بتتخزّن في جدول wa_qual_sessions (phone PK). المحرّك في
# qual_flow.py — نقي وبيتّختبر لوحده. التوصيل على بوابة الـQR (نص عادي).

def _qual_get(phone):
    """حالة الجلسة النشطة للرقم — أو None."""
    try:
        r = db.table('wa_qual_sessions').select('state').eq(
            'phone', phone).limit(1).execute()
        return r.data[0]['state'] if r.data else None
    except Exception as e:
        logger.warning('qual: تعذّر جلب جلسة %s: %s', phone, e)
        return None


def _qual_set(phone, acc, state):
    with quiet('حفظ جلسة التأهيل'):
        db.table('wa_qual_sessions').upsert({
            'phone': phone, 'account_id': acc, 'state': state,
            'updated_at': datetime.utcnow().isoformat(),
        }).execute()


def _qual_clear(phone):
    with quiet('مسح جلسة التأهيل'):
        db.table('wa_qual_sessions').delete().eq('phone', phone).execute()


def _qual_complete(phone, lead, ad=None):
    """
    يحطّ إجابات التأهيل على **نفس ليد الإعلان**، ويسجّل الملخّص كملاحظة.

    ⚠️ الدمج مقصود مش صدفة. الشخص ده أصلاً ليد جاي من إعلان (ده
    الشرط الوحيد اللي بيخلّي البوت يكلّمه). لو عملنا ليد تاني،
    المندوب هيلاقي نسختين لنفس العميل: واحدة فيها إنه جه من أنهي
    إعلان، وواحدة فيها إجاباته — ومحدش يعرف يربطهم.

    `upsert_lead` بيدمج بالتليفون وبيملّى **الخانات الفاضية بس**،
    فمصدر الإعلان و`imported_from` بيفضلوا زي ما هما.

    ⚠️ `phone_clean` كان بياخد `phone` زي ما هو — فرقم فيه شرطة أو
    مسافة كان بيبقى مفتاح مختلف عن نفس الرقم في جدول الليدز،
    والدمج يفشل ويتعمل ليد جديد. `clean_phone` هي نفس الدالة
    اللي الليدز اتخزّنت بيها.
    """
    summary = lead.pop('_summary', '')
    row = dict(lead)
    row['phone'] = phone
    row['phone_clean'] = clean_phone(phone)
    # جه من إعلان → نسجّل الإعلان نفسه. من غير ده الليد بيبقى
    # «تأهيل واتساب» وبس، ومحدش يعرف أنهي حملة جابته.
    if ad:
        row['source'] = 'facebook_lead_ad'
        row['source_detail'] = (ad.get('title') or '')[:200] or None
        if ad.get('source_id'):
            row['imported_from'] = 'wa_ad_' + str(ad['source_id'])[:60]
    from fb_lead_sync import legacy_assignment_owner
    owner = legacy_assignment_owner()
    if owner:
        row['assigned_to'] = owner
    lead_id = None
    with quiet('إنشاء ليد التأهيل'):
        lead_row, _created = upsert_lead(db, row)
        if isinstance(lead_row, dict):
            lead_id = lead_row.get('id')
    # الليد خلّص الـ٦ أسئلة → بقى **ساخن**. بيتحدّث صراحةً لأن
    # `upsert_lead` مابيدهسش قيمة موجودة، والليد الجاي من الإعلان
    # بيبقى `warm` أصلاً.
    #
    # ⚠️ `hot` مش اختيار عشوائي: الواجهة بتعرف ٤ قيم بس
    # (hot/warm/cold/unknown) وفلتر الجودة مبني عليها. أي قيمة
    # تانية بتظهر خام ومش بتتفلتر — يعني الليد المؤهّل يضيع في
    # القايمة بدل ما يبان.
    if lead_id:
        with quiet('ترقية جودة ليد التأهيل'):
            db.table('leads').update({'quality': 'hot'}).eq(
                'id', lead_id).execute()
    if summary and lead_id:
        with quiet('ملاحظة التأهيل'):
            db.table('lead_notes').insert({
                'lead_id': lead_id,
                'note_text': 'تأهيل واتساب — ' + summary,
            }).execute()
    logger.info('qual: ليد مؤهّل اتعمل من %s واتوزّع على %s', phone, owner or '(غير محدد)')


def _qual_handle(acc_id, from_phone, chat_jid, chat_id, body, is_customer,
                 ad_referral=None):
    """
    يدير جلسة التأهيل للرسالة الجاية. يرجّع Response لو تعامل معاها
    (نبدأ/نكمّل جلسة)، أو None لو مفيش دعوة للتأهيل (يكمّل التدفق العادي).
    """
    import qual_flow
    sess = _qual_get(from_phone)

    # جلسة نشطة → نكمّل
    if sess is not None:
        state, reply, lead = qual_flow.advance(sess, body)
        if lead is not None:
            _qual_complete(from_phone, lead, sess.get('ad'))
            _qual_clear(from_phone)
        else:
            _qual_set(from_phone, acc_id, state)
        wa_gateway.send_message(acc_id, chat_jid, reply, reason='qual')
        return success_response({'chat_id': chat_id, 'qual': 'done' if lead else 'step'})

    # ══════════════════════════════════════════════════════════
    #  مين يستاهل الـ٦ أسئلة؟
    # ══════════════════════════════════════════════════════════
    #
    # ⚠️ الشرط القديم كان `if not is_customer` — يعني «الرقم مش في
    # جدول الليدز؟ ابعتله الأسئلة». وده كان بيعمل **عكس** المطلوب
    # بالظبط:
    #
    #   · ليد جاي من إعلان بيتسجّل في `leads` أول ما ييجي من
    #     فيسبوك → فالنظام يحسبه «عميل قائم» و**يتخطّاه**، وهو
    #     بالظبط اللي المفروض ياخد الأسئلة.
    #   · رقم غريب لقى الرقم من صاحبه → مش في `leads` →
    #     **بياخد الأسئلة**، وهو اللي المفروض نسيبه.
    #
    # الترتيب دلوقتي بيسأل التلات أسئلة الصح:
    #
    #   ١. فيه شات قديم؟        → مانقربش. دي علاقة قايمة مع مندوب،
    #                              وبوت بيقاطعها كارثة.
    #   ٢. ليد جاي من إعلان؟    → دي الحالة الوحيدة اللي بنكلّم فيها.
    #   ٣. غير كده              → سكوت. نسجّل وخلاص.
    # رقم التجربة معناه «اعتبر ده ضغط على إعلان دلوقتي» — يبقى لازم
    # يتخطى حارس الشات القديم كمان، وإلا أول تجربة بتخلّي كل اللي
    # بعدها متقفول وبيبقى بلا فايدة.
    is_test = _is_test_number(from_phone)

    # قبل أي حاجة: ده شات مع بني آدم أصلاً؟
    if not _is_personal_chat(chat_jid):
        logger.info('qual: تجاهلنا شات مش شخصي: %s', chat_jid)
        return None

    if not is_test and _wa_has_prior_chat(acc_id, chat_jid, chat_id):
        return None

    # ⚠️ الشرط ده هو **الأهم**، وهو اللي كان ناقص.
    #
    # حملات الشركة كلها Click-to-WhatsApp — مفيش فورمات خالص.
    # يعني اللي بيدوس الإعلان مش بيعدّي على أي فورم، وبالتالي
    # **مش موجود في جدول `leads`** لما يبعت أول رسالة. الشرط
    # اللي تحت (`_is_fresh_ad_lead`) بيدوّر في الجدول — فكان
    # هيتخطّى ٥٠٥ محادثة في الشهر، وهم بالظبط اللي عايزين نكلّمهم.
    #
    # واتساب بيرفق بيانات الإعلان مع **أول رسالة** بس. الجيتواي
    # بيقراها ويبعتها هنا (`ad_referral`). دي أوثق إشارة عندنا:
    # مالهاش دعوة بالقاعدة ولا بتوقيت أي مزامنة.
    from_ad_now = bool(ad_referral)

    # أرقام تجربة: من غيرها مفيش أي طريقة نتأكد إن البوت شغّال قبل ما
    # حملة حقيقية تشتغل — لأن إشارة الإعلان بتيجي من واتساب نفسه ومش
    # ممكن نزوّرها من تليفوننا. بتتحط في `WA_QUAL_TEST_NUMBERS`
    # (مفصولة بفاصلة) وبتتساب فاضية في الوضع العادي.
    if not from_ad_now and is_test:
        from_ad_now = True

    if not from_ad_now and not _is_fresh_ad_lead(from_phone):
        return None

    state, msg = qual_flow.start()
    # بيانات الإعلان بتتحفظ مع الجلسة: لما الأسئلة تخلص، الليد
    # بيتعمل وهو عارف **من أنهي إعلان** جه — من غير كده كنا
    # هنعرف إنه من إعلان وبس.
    if ad_referral:
        state = {**state, 'ad': ad_referral}
    _qual_set(from_phone, acc_id, state)
    wa_gateway.send_message(acc_id, chat_jid, msg, reason='qual')
    return success_response({'chat_id': chat_id, 'qual': 'started',
                             'from_ad': bool(ad_referral)})


# ── مصادر الليدز اللي تُعتبر «إعلان» ──
#
# ⚠️ الاعتماد على نص `source` مش اختيار — هو الموجود. اتأكدت من
# القاعدة: `ad_campaign_id` و`facebook_form_id` و`utm_source`
# كلهم **NULL في كل ليد** (٠ من ١٠٦٥٢). لما `fb_lead_sync` يبدأ
# يحفظ الحملة، نضيفها هنا كشرط أدق.
_AD_SOURCES = ('facebook_lead_ad', 'meta', 'fb_', 'instagram', 'ad')

# الليد بيتعتبر «طازة» لمدة كام يوم. الستين ليد بتوع يونيو ماينفعش
# يتبعتلهم أسئلة لو بعتوا رسالة النهاردة — العلاقة بقت قديمة.
_AD_LEAD_FRESH_DAYS = int(os.getenv('WA_QUAL_AD_DAYS', '30'))


def _is_personal_chat(chat_jid):
    """
    الشات ده محادثة مع شخص فعلاً؟

    ⚠️ حارس تاني مستقل عن الجيتواي.

    `status@broadcast` = حالات واتساب (الستوري) بتاعة كل جهات
    الاتصال. واتساب بيسلّمها كأنها رسايل عادية، وهي **مش جروب**
    فبتعدّي من كل الحراسات اللي بتفحص `is_group`.

    حصل فعلاً: أول ما البوت اتفعّل، حد نشر حالة، والبوت فتح جلسة
    تأهيل باسم «status» وحاول يبعت الـ٦ أسئلة على الـbroadcast.

    الجيتواي بقى بيفلترها قبل ما يبعت، والحارس ده هنا عشان أي
    مصدر تاني للرسايل مايعدّيش. البوت بيبعت لناس حقيقيين —
    حارس واحد مش كفاية.

    المسموح: رقم عادي (`@s.whatsapp.net`) أو معرّف مستعار (`@lid`).
    """
    j = str(chat_jid or '')
    if not j:
        return False
    if j.endswith('@g.us') or j.endswith('@broadcast') or j.endswith('@newsletter'):
        return False
    return j.endswith('@s.whatsapp.net') or j.endswith('@lid')


def _is_test_number(phone):
    """الرقم ده في قايمة أرقام التجربة؟ (فاضية في الوضع العادي)"""
    raw = os.getenv('WA_QUAL_TEST_NUMBERS', '').strip()
    if not raw:
        return False
    want = clean_phone(phone)
    return any(clean_phone(p) == want for p in raw.split(',') if p.strip())


def _is_fresh_ad_lead(phone):
    """الرقم ده ليد جاي من إعلان في آخر `_AD_LEAD_FRESH_DAYS` يوم؟"""
    if not phone:
        return False
    try:
        r = db.table('leads').select(
            'id, source, created_at, imported_from, ad_campaign_id'
        ).eq('phone_clean', clean_phone(phone)).eq(
            'is_active', True).limit(3).execute()
    except Exception as e:
        # بنفشل **مغلق**: لو مش متأكدين، مانكلّمش. رسالة آلية غلط
        # لشخص غلط أسوأ من إننا نفوّت ليد.
        logger.warning('qual: تعذّر التحقق إن %s ليد إعلان: %s', phone, e)
        return False

    cutoff = datetime.utcnow() - timedelta(days=_AD_LEAD_FRESH_DAYS)
    for row in (r.data or []):
        src = (row.get('source') or '').lower()
        from_ad = (row.get('ad_campaign_id')
                   or (row.get('imported_from') or '').startswith('fb_leadgen_')
                   or any(k in src for k in _AD_SOURCES))
        if not from_ad:
            continue
        created = row.get('created_at') or ''
        try:
            when = datetime.fromisoformat(str(created).replace('Z', '+00:00'))
            if when.tzinfo:
                when = when.replace(tzinfo=None)
        except Exception:
            when = None
        if when is None or when >= cutoff:
            return True
    return False


def _wa_has_prior_chat(account_id, chat_jid, current_chat_id):
    """
    فيه محادثة مع الرقم ده **قبل** الرسالة دي؟

    ⚠️ التوقيت هنا حسّاس: `_wa_upsert_chat` بيتنده قبل التأهيل في
    نفس الطلب، فصف `wa_chats` بيبقى **موجود دايماً** لما نوصل هنا.
    عشان كده بنسأل على عدد الرسايل المخزّنة مش على وجود الصف:
    شات اتعمل دلوقتي لسه مالوش رسايل سابقة.
    """
    if not chat_jid:
        return False
    try:
        if current_chat_id:
            r = db.table('wa_messages').select('id').eq(
                'chat_id', current_chat_id).limit(2).execute()
            # رسالة واحدة = اللي لسه واصلة. أكتر = فيه تاريخ.
            if len(r.data or []) > 1:
                return True
        # الاستيراد وقت الربط بيملّى `wa_chats` بآخر ٢٠٠ محادثة —
        # فوجود صف **باسم** أو تاريخ رسالة أقدم من دلوقتي = تاريخ.
        c = db.table('wa_chats').select('id, created_at, last_message_at').eq(
            'account_id', account_id).eq('chat_jid', chat_jid).limit(1).execute()
        row = (c.data or [{}])[0]
        created = row.get('created_at')
        if created:
            when = datetime.fromisoformat(str(created).replace('Z', '+00:00'))
            if when.tzinfo:
                when = when.replace(tzinfo=None)
            # الصف اتعمل من أكتر من دقيقتين = مش الرسالة دي
            if (datetime.utcnow() - when) > timedelta(minutes=2):
                return True
    except Exception as e:
        # فشل مغلق برضه — الشك يمنع الكلام
        logger.warning('qual: تعذّر فحص الشات القديم لـ%s: %s', chat_jid, e)
        return True
    return False


@bp.route('/api/wa/gateway/inbound', methods=['POST'])
def wa_gateway_inbound():
    """
    استقبال رسالة من بوابة الواتساب — **صادرة أو واردة**.

    ⚠️ قاعدة التخزين: محادثات العملاء بس.

    ربط الجيتواي بيوصّلنا واتساب الموظف كله — بما فيه كلامه مع أهله
    وأصحابه. تخزين ده مسؤولية قانونية وكسر ثقة، فبنطابق الرقم بجدول
    `leads` الأول:

      • رقم عميل  → بيتخزّن بالاتجاهين (كلام العميل وكلام الموظف)
      • رقم مش عميل، **واردة**  → مابيتخزّنش دلوقتي، بس بيعدّي على
        البوت (يمكن يكون عميل جديد بيكلّمنا لأول مرة). لو البوت
        عمله ليد، بنخزّن الرسالة بعدها — فأول رسالة مابتضيعش.
      • رقم مش عميل، **صادرة** → بتتجاهل تماماً. دي محادثة شخصية.
    """
    if not _verify_gateway_secret():
        return error_response('unauthorized', 401)
    data = request.json or {}
    # Dedicated new installations have a durable, metered inbound-only worker.
    # Return before every legacy qualification, escalation or analysis path.
    if os.getenv('WA_INBOUND_ONLY_ACCOUNT_ID', '').strip():
        from wa_inbound_only import ingest
        try:
            return success_response(ingest(os.getenv('DEFAULT_ORG_ID'), data))
        except ValueError as error:
            return error_response(str(error), 400)
    acc_id = data.get('account_id')
    chat_jid = data.get('chat_jid')
    from_phone = (data.get('from') or '').lstrip('+')
    body = data.get('body') or ''
    direction = 'outbound' if data.get('direction') == 'outbound' else 'inbound'
    if not acc_id or not chat_jid:
        return error_response('account_id and chat_jid required', 400)
    # LID من غير رقم (الجيتواي ماعرفش يحلّه) → نشوف لو الشات ده اتربط برقم
    # حقيقي قبل كده. من غيره نفس الشخص بيبقى «رقمين»: البوت يرد مرتين،
    # ورد عمرو من الموبايل مايسكّتش البوت في محادثة الرقم الحقيقي.
    if str(chat_jid).endswith('@lid') and from_phone == str(chat_jid).split('@')[0]:
        with quiet():
            _r = db.table('wa_chats').select('phone').eq('chat_jid', chat_jid).neq(
                'phone', from_phone).limit(1).execute()
            if _r.data and (_r.data[0].get('phone') or '').isdigit():
                from_phone = _r.data[0]['phone']

    # ✋ موظف (عمرو) كتب بإيده من موبايل الشركة → البوت يسكت في الشات ده.
    # رسايل البوت نفسها مابتوصلش هنا (البوابة بتبعت `notify` بس، وBaileys
    # بيرجّع اللي بيتبعت من السيرفر `append`)، فأي صادرة هنا = إيد بني آدم.
    # ده **قبل** خروج «مش عميل» — البياع أو العميل الجديد برده لازم يسكت.
    if (direction == 'outbound' and not data.get('is_group') and from_phone
            and _is_personal_chat(chat_jid)):
        try:
            from bot_agents import mark_human_takeover
            mark_human_takeover(db, from_phone)
        except Exception:
            logger.warning('تعذّر إسكات البوت بعد رد الموظف لـ%s', from_phone, exc_info=True)

    is_customer = _wa_is_customer(from_phone)

    # رسالة صادرة لرقم مش عميل = كلام شخصي. نخرج من غير ما نلمسها.
    # الاستثناء الوحيد: الحساب تحت حجز تحقيقي.
    if direction == 'outbound' and not is_customer and not _wa_account_on_hold(acc_id):
        return success_response({'skipped': 'not_a_customer'})

    # 🛡️ Idempotency: البوابة ممكن تسلّم نفس الرسالة أكتر من مرة (retry/reconnect)
    # فلو الـ wa_msg_id ده اتعالج قبل كده، نتجاهله عشان مايتبعتش رد مكرر.
    _wmid = data.get('wa_msg_id')
    if _wmid:
        with quiet():
            _seen = db.table('wa_messages').select('id').eq(
                'wa_msg_id', _wmid).eq('direction', 'inbound').limit(1).execute()
            if _seen.data:
                return success_response({'duplicate': True})

    chat_id = _wa_upsert_chat(acc_id, chat_jid, data.get('name'), from_phone,
                              bool(data.get('is_group')))

    # 🎯 عميل جاي من لينك موظف (بايو/كومنت على إنستجرام/تيك توك/سناب…) → الليد باسمه
    if direction == 'inbound' and not data.get('is_group') and from_phone:
        with quiet('لينك الموظف'):
            from modules.ref_links import claim_from_message
            if claim_from_message(from_phone, body):
                is_customer = True

    # A paid enquiry must reach the CRM even when the replying bot is disabled.
    # Do not turn unrelated personal contacts, outgoing messages or groups into leads.
    if (direction == 'inbound' and not is_customer and not data.get('is_group')
            and _is_personal_chat(chat_jid) and from_phone
            and (data.get('ad_referral') or {}).get('source_id')):
        created = _auto_create_lead_from_whatsapp(clean_phone(from_phone), {
            'referral': data['ad_referral'], 'profile_name': data.get('name'),
        })
        is_customer = bool(created)

    def _store_message():
        """
        تخزين الرسالة في **الجدولين**:

          • `wa_messages`      — صندوق المحادثات + سلسلة الهاش (دليل)
          • `whatsapp_messages` — تايملاين الليد في الـCRM

        ليه الاتنين؟ الجيتواي كان بيكتب في `wa_messages` بس، وهي مش
        مربوطة بليد. فالنتيجة:
          - صفحة الليد مابتوريش محادثته
          - `ai_client.analyze_lead(lead, messages)` بيحلّل لاشيء
          - خصيصة «الرسائل الواردة» في الموديل وزنها 0.000
          - كاشف «العميل رد ومحدش ردّ عليه» أعمى

        نقطة كتابة واحدة للاتنين أحسن من قارئ بيحاول يوفّق بينهم.
        """
        ts = datetime.utcnow().isoformat()
        # ⚠️ الرابط اللي بيتخزّن هو **رابط البروكسي** مش مسار
        # الجيتواي. الجيتواي مش مكشوف للمتصفح (مربوط على 127.0.0.1
        # وتحت حارس سر)، فالمتصفح لازم يعدّي من فلاسك.
        stored_media = _wa_media_proxy_url(data.get('media_url'))
        with quiet():
            prev = _wa_last_hash(chat_id)
            db.table('wa_messages').insert({
                'account_id': acc_id, 'chat_id': chat_id, 'direction': direction,
                'body': body, 'type': data.get('type', 'text'),
                'media_url': stored_media, 'wa_msg_id': data.get('wa_msg_id'),
                'ts': ts,
                'prev_hash': prev,
                'row_hash': _wa_row_hash(prev, data.get('wa_msg_id'),
                                         direction, body, ts),
            }).execute()

        # الجدول المربوط بالليد — بيتكتب لو الرقم ليد معروف
        lead_id = _wa_lead_id(from_phone)
        if not lead_id:
            return
        with quiet():
            db.table('whatsapp_messages').insert({
                'lead_id': lead_id,
                'direction': direction,
                'message_text': body,
                'message_type': data.get('type', 'text'),
                'media_url': stored_media,
                'wa_message_id': data.get('wa_msg_id'),
                'created_at': ts,
            }).execute()
        # اربط المحادثة بالليد كمان — عشان صفحة الليد تلاقيها
        with quiet():
            db.table('wa_chats').update({'lead_id': lead_id}).eq(
                'id', chat_id).is_('lead_id', 'null').execute()

    # الحجز التحقيقي بيتخطى فلتر "العملاء بس": الحساب المحجوز
    # بيتسجّل كامل. ده استثناء مؤقت ومبرّر ومسجّل — مش الوضع الطبيعي.
    stored = False
    if is_customer or _wa_account_on_hold(acc_id):
        _store_message()
        stored = True

    # رسالة الموظف الصادرة لعميل: اتخزّنت خلاص. مالهاش دعوة بالبوت
    # ولا بالتصعيد — دول للرسايل الجاية من العميل.
    if direction == 'outbound':
        return success_response({'chat_id': chat_id, 'stored': stored,
                                 'direction': 'outbound'})

    # ═══ بوت التأهيل المنظّم (٦ أسئلة — من غير ذكاء اصطناعي) ═══
    # طلب حسين: يرد على العملاء الجدد بأسئلة ثابتة ويطلّع ليد مؤهّل
    # يتوزّع على محمد العدلي. محرّك حالة نقي (qual_flow.py) — مفيش AI.
    # بيشتغل مستقل عن البوت الذكي (المقفول)، فمحطوط قبل فحص المراقبة.
    # WA_QUAL_ENABLED=0 يوقفه. بيشتغل للرسايل الجاية بس (inbound).
    if (os.getenv('WA_QUAL_ENABLED', '1').strip().lower() in ('1', 'true', 'yes', 'on')
            and not data.get('is_group') and from_phone):
        try:
            handled = _qual_handle(acc_id, from_phone, chat_jid, chat_id, body,
                                   is_customer, data.get('ad_referral'))
            if handled is not None:
                return handled
        except Exception as e:
            logger.error('qual flow failed: %s', e)

    # ── وضع المراقبة ──
    # الحساب المطفي بوته: سجّلنا الرسالة فوق وخلاص. مفيش رد ولا
    # تصعيد ولا أي حاجة تظهر للعميل. الحساب ده بيتفرّج بس.
    if not _wa_bot_enabled(acc_id):
        # بس **بيحلّل**. التحليل كان بيتعمل مرة واحدة بس وقت ربط
        # الرقم، فملخّص المحادثة كان بيتجمّد على أول يوم مهما
        # اتقال بعده. المراقبة اللي مابتتحدّثش مش مراقبة.
        analyzed = _wa_refresh_analysis(acc_id, chat_id, chat_jid)
        return success_response({'chat_id': chat_id, 'stored': stored,
                                 'analyzed': analyzed,
                                 'bot': 'observe_only'})

    # ── استلام الموظف: "خلاص بقى معايا" → نوقف التذكير ونبعتله العميل اللي بعده ──
    if not data.get('is_group') and from_phone:
        with quiet():
            import escalation
            ack = escalation.acknowledge(db, from_phone, body)
            if ack.get('acked', 0) > 0:
                wa_gateway.send_message(
                    acc_id, chat_jid,
                    'تمام يا فندم، وقفنا التذكير ✅ شكراً على المتابعة.',
                    reason='escalation')
                # ابعت العميل اللي بعده فوراً لو فيه
                escalation.send_next_pending(
                    db, ack.get('employee_id'), _sender('escalation'))
                return success_response({'chat_id': chat_id, 'employee_ack': True})

    # route to the bots (skip groups)
    #
    # ⚠️ نفس حارسين بوت التأهيل فوق — كانوا عنده **بس**، والبوت الذكي
    # بيرد على أي حد. `_is_personal_chat` بيشيل الحالات والقنوات، و
    # `_wa_has_prior_chat` بيقول لو الرقم ده ليه كلام قديم مع الشركة.
    # القرار نفسه (يرد ولا يسكت) جوّه `handle_incoming_message`، لأن
    # المحادثة اللي البوت بدأها بتفضل مكمّلة حتى لو بقى ليها تاريخ.
    replied = False
    if not data.get('is_group') and from_phone and _is_personal_chat(chat_jid):
        try:
            from bot_agents import handle_incoming_message
            _prior = _wa_has_prior_chat(acc_id, chat_jid, chat_id)
            media = None
            if data.get('media_id') and data.get('type') in ('image', 'document', 'audio'):
                media = {
                    'media_id': data.get('media_id'),
                    'type': data.get('type'),
                    'mime_type': data.get('mime_type'),
                    'media_url': data.get('media_url')
                }
            bot_result = handle_incoming_message(db, from_phone, body, media,
                                                 ad_referral=data.get('ad_referral'),
                                                 has_prior_chat=_prior)
            reply = bot_result.get('reply')
            if reply:
                # ⚠️ **لازم نفحص نتيجة الإرسال قبل ما نسجّلها.**
                #
                # كان بيدوّر `send_message` ويكتب صف `outbound` طوالي من غير ما يبص
                # على الرد. والدالة دي بترجّع `{ok: False, skipped: True}` من غير
                # ما ترمي استثناء في حالتين على الأقل: قفل الإرسال
                # (`WA_SEND_ONLY_QUAL`) وفشل الجيتواي.
                #
                # النتيجة كانت أسوأ من رسالة ضايعة: الـCRM بيقول للمستخدم
                # إن البوت رد، والعميل ماوصلوش حاجة خالص — فمحدش بيتابعه
                # لأن الشاشة مطمّناهم. سجل غلط أخطر من مفيش سجل.
                _snd = wa_gateway.send_message(acc_id, chat_jid, reply, reason='bot')
                if _snd.get('ok'):
                    replied = True
                    with quiet():
                        db.table('wa_messages').insert({
                            'account_id': acc_id, 'chat_id': chat_id, 'direction': 'outbound',
                            'body': reply, 'type': 'text',
                        }).execute()
                else:
                    logger.warning('wa: لم يتأكد إرسال رد البوت (skipped=%s)',
                                   _snd.get('skipped') is True)
            # ── لو حصل تحويل لموظف، نسجّله ونبعت للموظف على الواتساب ──
            notify = bot_result.get('notify') or {}
            if notify.get('type') in ('sales_handoff', 'hr_handoff'):
                _create_escalation_from_bot(acc_id, from_phone, chat_jid, bot_result)
            elif notify.get('type') == 'manager_escalation':
                with quiet():
                    import escalation
                    _cust_name = None
                    _lr = db.table('leads').select('name').eq(
                        'phone_clean', from_phone).eq('is_active', True).limit(1).execute()
                    if _lr.data:
                        _cust_name = _lr.data[0].get('name')
                    escalation.notify_management(
                        supabase, _sender('bot'), account_id=acc_id,
                        customer_phone=from_phone, customer_name=_cust_name,
                        complaint_text=notify.get('complaint', ''))
        except Exception as e:
            logger.error('wa inbound bot routing failed: %s', e)

    # الرقم مكانش عميل لما الرسالة وصلت — نشوف بقى عميل بعد ما البوت
    # اشتغل. لو أيوه، يبقى دي أول رسالة من عميل جديد ولازم تتخزّن؛
    # هي غالباً أهم رسالة في المحادثة كلها ("عايز شقة في التجمع").
    if not stored and not data.get('is_group') and _wa_is_customer(from_phone):
        _store_message()
        stored = True

    return success_response({'chat_id': chat_id, 'replied': replied, 'stored': stored})


def _create_escalation_from_bot(account_id, customer_phone, chat_jid, bot_result):
    """ينشئ تحويل ويبعت أول إشعار للموظف على الواتساب (مع نصيحة الذكاء)."""
    try:
        import escalation
        notify = bot_result.get('notify') or {}
        employee_id = notify.get('employee_id') or bot_result.get('handoff_to')
        summary = notify.get('body') or ''
        customer_name, lead_id, score, ai_action = None, None, 50, 'follow_up'
        with quiet():
            # ⚠️ كان بيختار ٣ حقول ويبعت `[]` رسايل — يعني التحليل
            # عند **لحظة التحويل** بيحصل وهو أعمى تمامًا: من غير
            # المحادثة اللي العميل لسه عاملها مع البوت، ومن غير
            # المصدر والمطوّر والملاحظات.
            #
            # ودي أهم لحظة في رحلة العميل: السكور والتوصية اللي
            # بيتحسبوا هنا هما اللي بيوصلوا للمندوب في الإشعار.
            lead = db.table('leads').select('*').eq(
                'phone_clean', customer_phone).eq('is_active', True).limit(1).execute()
            if lead.data:
                lead_id = lead.data[0]['id']
                customer_name = lead.data[0].get('name')
                res = ai_client.analyze_lead(
                    lead.data[0],
                    ai_client.gather_lead_context(db, lead.data[0]))
                score = res.get('lead_score', 50)
                ai_action = res.get('recommended_action')
        rec = escalation.recommend_action(score, ai_action)
        h = escalation.create_handoff(
            db, lead_id=lead_id, employee_id=employee_id,
            customer_phone=customer_phone, customer_name=customer_name, summary=summary,
            recommended_action=rec, ai_score=score, account_id=account_id, chat_jid=chat_jid)
        if h:
            escalation.send_first_notification(db, h, _sender('escalation'))

        # ⚠️ التحويل كان بيبعت واتساب للموظف **وبس**. لو الرسالة
        # ماوصلتش (قفل إرسال، رقم مش مسجّل، الموظف مش شايف واتساب
        # الشغل)، الليد بيتسند له ومحدش بيقوله. اتقاس على الإنتاج:
        # تحويلين حقيقيين لـReem ومحمد elsayed من غير أي إشعار.
        # دلوقتي نفس مسار الإشعارات المستخدم في كل النظام — جرس
        # داخل الصفحة + بوش على الموبايل.
        if employee_id:
            _t = '🤖 ليد جديد من البوت'
            _b = (summary or customer_name or customer_phone or '')[:160]
            with quiet():
                db.table('activity_feed').insert({
                    'employee_id': employee_id, 'event_type': 'bot_handoff',
                    'title': _t + ': ' + (customer_name or customer_phone or ''),
                    'message': _b, 'icon': '🤖', 'is_public': False,
                    'metadata': {'lead_id': lead_id, 'phone': customer_phone},
                }).execute()
            with quiet():
                send_push_to_employee(employee_id, _t, _b,
                                      '/admin#lead-' + str(lead_id) if lead_id else '/admin')
    except Exception as e:
        logger.error('escalation creation failed: %s', e)


@bp.route('/api/wa/gateway/history', methods=['POST'])
def wa_gateway_history():
    """يستقبل قائمة الشاتات عند ربط الحساب → يخزّن + ينشئ leads + يحلّل."""
    if not _verify_gateway_secret():
        return error_response('unauthorized', 401)
    data = request.json or {}
    acc_id = data.get('account_id')
    chats = data.get('chats') or []
    if not acc_id:
        return error_response('account_id required', 400)
    stored = 0
    for ch in chats:
        cid = _wa_upsert_chat(acc_id, ch.get('jid'), ch.get('name'),
                              ch.get('phone'), bool(ch.get('is_group')))
        if cid:
            lead_id = _wa_ensure_lead(ch.get('phone'), ch.get('name'))
            if lead_id:
                with quiet():
                    db.table('wa_chats').update({'lead_id': lead_id}).eq('id', cid).execute()
            stored += 1
    # analyze (inline — heuristic fallback is instant; real AI batched by gateway)
    _wa_analyze_chats(acc_id, chats)
    return success_response({'stored': stored, 'total': len(chats)})


# ==================== SMS NOTIFICATIONS ====================

@bp.route('/api/notifications/sms', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@rate_limit('sms_send', max_per_min=20)
def send_sms_notification():
    """إرسال SMS لرقم (للأرقام اللي مش على واتساب). يفشل بأمان لو مفيش إعدادات."""
    data = request.json or {}
    to = (data.get('to') or '').strip()
    body = (data.get('body') or '').strip()
    if not to or not body:
        return error_response('to و body مطلوبين', 400)
    res = sms_client.send_sms(to, body)
    if res.get('skipped'):
        return error_response('SMS غير مفعّل — ظبّط مفاتيح Twilio', 503)
    if not res.get('ok'):
        return error_response(f"فشل الإرسال: {res.get('error')}", 502)
    return success_response(res, 'تم إرسال الرسالة')


@bp.route('/api/bot/portal-leads/run', methods=['POST'])
def bot_portal_leads_run():
    """ليدز Property Finder / Bayut / Dubizzle من الإيميل → السيستم، وكل عميل لصاحب الإعلان. CRON_SECRET."""
    denied = _cron_denied()
    if denied:
        return denied
    try:
        import portal_leads
        return success_response(portal_leads.poll(db))
    except Exception as e:
        logger.warning('ليدز البوابات فشلت', exc_info=True)
        return error_response(f'خطأ: {e}', 500)
