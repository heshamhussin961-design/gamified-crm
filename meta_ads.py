"""
meta_ads.py — سحب أداء الإعلانات من ميتا.

**اللي بيعمله:** بيجيب الصرف والظهور والنقرات لكل حملة من Meta
Insights API وبيحدّثها في `ad_campaigns`. وبيحسب **تكلفة الليد**
من ليدز النظام الفعلية — مش من رقم ميتا.

**ليه من عندنا مش من ميتا:**
ميتا بتعدّ الليد أول ما الفورم تتبعت. النظام بيعدّه لما يدخل
`leads` فعلاً. الرقمين بيختلفوا (ليد ضاع في الطريق، أو ليد مكرر
اتمنع)، والرقم اللي يهمك هو **اللي وصل لمندوب**.

⚠️ **بيقرا بس.** الملف ده مابيعملش ولا بيوقف ولا بيغيّر أي إعلان
على ميتا. حساب الإعلانات فلوس حقيقية بتتصرف؛ التعديل عليه قرار
بني آدم، مش استدعاء API.
"""

import logging
import contextlib
import json
import os
from datetime import datetime

import requests

logger = logging.getLogger(__name__)

GRAPH = 'https://graph.facebook.com/v18.0'
TIMEOUT = 20


def _token():
    """توكن ميتا. `META_ADS_TOKEN` أولاً — ولو مش موجود نستخدم توكن الصفحة."""
    return (os.getenv('META_ADS_TOKEN')
            or os.getenv('FB_PAGE_ACCESS_TOKEN')
            or os.getenv('WHATSAPP_TOKEN') or '').strip()


def _ad_account():
    """
    رقم حساب الإعلانات. بيقبل `act_123` أو `123` — الاتنين شكل
    شائع في لوحة ميتا، ومحدش لازم يفتكر أنهي واحد.
    """
    acc = (os.getenv('META_AD_ACCOUNT_ID') or '').strip()
    if acc and not acc.startswith('act_'):
        acc = 'act_' + acc
    return acc


# ⚠️ القيم الوهمية اللي في `env.example`. لو حد نسخ القالب
# ومغيّرش، المتغيّر بيبقى **مش فاضي** — و«موجود» بتتقري «متظبط».
#
# ده حصل فعلاً: `WHATSAPP_TOKEN` فضل `your_access_token` (١٧ حرف)،
# وفحص «موجود ومش فاضي؟» قال ✅ والربط ماشتغلش ولا مرة.
PLACEHOLDERS = frozenset({
    'your_access_token', 'your_token', 'your_page_access_token',
    'your_facebook_app_secret', 'your_whatsapp_app_secret',
    'your_phone_number_id', 'changeme', 'todo', 'xxx',
})


def looks_real(value, min_len=40):
    """
    القيمة دي مفتاح حقيقي ولا قيمة قالب اتنسيت؟

    مفاتيح ميتا طويلة (١٥٠+ حرف). أي حاجة أقصر من `min_len` أو
    مكتوبة في قايمة القوالب مش مفتاح.
    """
    v = (value or '').strip()
    if not v or v.lower() in PLACEHOLDERS:
        return False
    if v.startswith('your_') or v.startswith('<'):
        return False
    return len(v) >= min_len


def is_configured():
    return looks_real(_token()) and bool(_ad_account())


def fetch_insights(days=30):
    """
    أداء كل حملة في آخر `days` يوم.

    بيرجّع: {'ok': bool, 'campaigns': [...], 'error': str|None}

    ⚠️ **بيفشل بصوت وبوضوح.** الفشل بيرجع في `error` بنصّه —
    مايترجعش قايمة فاضية تتقري على إنها «مفيش حملات». الفرق بين
    «مفيش صرف» و«مقدرناش نشوف الصرف» هو الفرق اللي بيخلّي حد
    يقرر بناءً على لا حاجة.
    """
    if not is_configured():
        return {'ok': False, 'campaigns': [],
                'error': 'META_ADS_TOKEN أو META_AD_ACCOUNT_ID مش متظبطين'}

    url = f'{GRAPH}/{_ad_account()}/insights'
    params = {
        'access_token': _token(),
        'level': 'campaign',
        'fields': 'campaign_id,campaign_name,spend,impressions,clicks,ctr',
        'date_preset': 'last_30d' if days > 7 else 'last_7d',
        'limit': 200,
    }
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
    except Exception as e:
        logger.error('meta insights: الاتصال فشل: %s', e)
        return {'ok': False, 'campaigns': [], 'error': f'الاتصال فشل: {e}'}

    if r.status_code != 200:
        # رسالة ميتا نفسها أنفع بكتير من «فشل» — بتقول إن التوكن
        # خلص، ولا الصلاحية ناقصة، ولا الحساب غلط.
        try:
            msg = r.json().get('error', {}).get('message', r.text[:200])
        except Exception:
            msg = r.text[:200]
        logger.error('meta insights: %s — %s', r.status_code, msg)
        return {'ok': False, 'campaigns': [], 'error': f'ميتا ردّت {r.status_code}: {msg}'}

    rows = []
    for it in (r.json().get('data') or []):
        rows.append({
            'campaign_id': it.get('campaign_id'),
            'name': it.get('campaign_name'),
            'spend': float(it.get('spend') or 0),
            'impressions': int(it.get('impressions') or 0),
            'clicks': int(it.get('clicks') or 0),
            'ctr': float(it.get('ctr') or 0),
        })
    return {'ok': True, 'campaigns': rows, 'error': None}


def sync_to_db(db, days=30):
    """
    بيحدّث `ad_campaigns` بأرقام ميتا — **الحملات المربوطة بس**.

    الربط عن طريق `platform_campaign_id`. الحملة اللي مالهاش
    مقابل في النظام بترجع في `unmatched` عشان تعرف إنك محتاج
    تضيفها — مش بتتعمل لوحدها، عشان مايتولدش حملات مالهاش صاحب.
    """
    res = fetch_insights(days)
    if not res['ok']:
        return {'ok': False, 'error': res['error'], 'updated': 0}

    updated, unmatched = 0, []
    for c in res['campaigns']:
        cid = c['campaign_id']
        if not cid:
            continue
        try:
            hit = db.table('ad_campaigns').update({
                'spent': c['spend'],
                'impressions': c['impressions'],
                'clicks': c['clicks'],
                'updated_at': datetime.utcnow().isoformat(),
            }).eq('platform_campaign_id', str(cid)).execute()
        except Exception as e:
            logger.error('meta sync: تعذّر تحديث الحملة %s: %s', cid, e)
            continue
        if hit.data:
            updated += 1
        else:
            unmatched.append({'campaign_id': cid, 'name': c['name'],
                              'spend': c['spend']})

    return {'ok': True, 'updated': updated, 'unmatched': unmatched,
            'error': None}


def cost_per_lead(db, days=30):
    """
    تكلفة الليد لكل حملة — الصرف من ميتا، والليدز **من النظام**.

    ⚠️ الليدز بتتعدّ من `leads` مش من رقم ميتا. ميتا بتعدّ الليد
    أول ما الفورم تتبعت؛ النظام بيعدّه لما يوصل لمندوب فعلاً.
    الرقم التاني هو اللي بتشتري بيه.
    """
    try:
        camps = db.table('ad_campaigns').select(
            'id, name, platform, spent, currency, impressions, clicks'
        ).eq('platform', 'facebook').execute().data or []
    except Exception as e:
        logger.error('cost_per_lead: تعذّر جلب الحملات: %s', e)
        return {'ok': False, 'error': str(e), 'rows': []}

    out = []
    for c in camps:
        try:
            n = db.table('leads').select('id', count='exact').eq(
                'ad_campaign_id', c['id']).limit(1).execute().count or 0
            deals = db.table('leads').select('id', count='exact').eq(
                'ad_campaign_id', c['id']).eq(
                'status', 'closed_won').limit(1).execute().count or 0
        except Exception as e:
            logger.warning('cost_per_lead: عدّ ليدز الحملة %s فشل: %s',
                           c.get('name'), e)
            continue
        spent = float(c.get('spent') or 0)
        out.append({
            'campaign': c.get('name'),
            'spent': spent,
            'currency': c.get('currency') or 'AED',
            'leads': n,
            'deals': deals,
            # مفيش قسمة على صفر: حملة صرفت ومجابتش ليد بترجّع None
            # مش رقم ضخم يبان كأنه تكلفة حقيقية.
            'cost_per_lead': round(spent / n, 2) if n else None,
            'cost_per_deal': round(spent / deals, 2) if deals else None,
        })
    out.sort(key=lambda r: -(r['spent'] or 0))
    return {'ok': True, 'rows': out, 'error': None}


# ══════════════════════════════════════════════════════════════
#  الكتابة — تفعيل/تعطيل الحملات (المرحلة A)
# ══════════════════════════════════════════════════════════════
#
# ⚠️ **الفلوس حقيقية.** ACTIVE بيبدأ صرف فورًا؛ PAUSED بيوقفه.
# عشان كده كل تغيير حالة لازم يعدّي على تأكيد في الواجهة/المسار.

# كل الحالات اللي ميتا بتعرفها لحملة.
#
# ⚠️ **ودي سبب اختفاء الحملات.** إندبوينت `/campaigns` في ميتا
# بيرجّع افتراضيًا الحملات **غير المؤرشفة وغير المحذوفة** بس. يعني
# أول ما حد يأرشف حملة من مدير إعلانات فيسبوك، هي بتختفي من الشاشة
# هنا **من غير أي أثر** — لا رسالة، لا صف رمادي، ولا خطأ. اللي
# بيحصل في نظر المستخدم: «الإعلان كان موجود إمبارح وضاع النهاردة».
#
# الأرشفة **مش حذف**: الحملة وتاريخها وفلوسها المصروفة كلها لسه
# موجودة على ميتا. فإخفاؤها بيخبّي صرف حقيقي عن صاحب الحساب.
_ALL_EFFECTIVE_STATUSES = [
    'ACTIVE', 'PAUSED', 'DELETED', 'ARCHIVED',
    'IN_PROCESS', 'WITH_ISSUES',
    'CAMPAIGN_PAUSED', 'ADSET_PAUSED',
    'PENDING_REVIEW', 'DISAPPROVED',
]

# سقف أمان للتصفّح. ٢٠ صفحة × ٢٠٠ = ٤٠٠٠ حملة — أكتر بكتير من أي
# حساب حقيقي، وبيمنع لوب لا نهائي لو ميتا رجّعت مؤشر بيلف على نفسه.
_MAX_PAGES = 20


def list_campaigns(limit=200):
    """
    قايمة الحملات بحالتها الحالية (للتحكم — تفعيل/تعطيل).

    effective_status = الحالة الفعلية على ميتا (ممكن تختلف عن status
    لو الحساب موقوف أو الإعلان تحت المراجعة).

    بترجّع **كل** الحملات: النشطة والموقوفة والمؤرشفة والمحذوفة،
    وبتمشي على كل الصفحات مش أول صفحة بس. السبب الكامل عند
    `_ALL_EFFECTIVE_STATUSES` و`_MAX_PAGES`.
    """
    if not is_configured():
        return {'ok': False, 'campaigns': [], 'error': 'ربط ميتا مش متظبّط'}
    url = f'{GRAPH}/{_ad_account()}/campaigns'
    params = {
        'access_token': _token(),
        'fields': 'id,name,status,effective_status,objective,'
                  'daily_budget,lifetime_budget,created_time',
        'limit': limit,
        'filtering': json.dumps([{
            'field': 'campaign.effective_status',
            'operator': 'IN',
            'value': _ALL_EFFECTIVE_STATUSES,
        }]),
    }
    rows = []
    seen = set()
    pages = 0
    try:
        while url and pages < _MAX_PAGES:
            pages += 1
            # ⚠️ مؤشر الصفحة التالية من ميتا بيجي **ومعاه كل الباراميترز**
            # جوّه اللينك. لو بعتنا `params` تاني معاه بيتضاربوا.
            r = requests.get(url, params=params if pages == 1 else None,
                             timeout=TIMEOUT)
            if r.status_code != 200:
                msg = (r.json().get('error', {}) or {}).get('message', r.text[:200])
                # صفحة أولى فشلت = مفيش أي بيانات؛ صفحة وسط فشلت =
                # معانا اللي جه وبنوقف بدل ما نرمي كله.
                if pages == 1:
                    return {'ok': False, 'campaigns': [],
                            'error': f'ميتا ردّت {r.status_code}: {msg}'}
                logger.warning('تصفّح حملات ميتا وقف عند صفحة %d: %s', pages, msg)
                break
            body = r.json()
            for c in (body.get('data') or []):
                cid = c.get('id')
                if cid in seen:
                    continue
                seen.add(cid)
                # الميزانية بتيجي بالسنت (أصغر وحدة) — نحوّلها لوحدة العملة.
                db_ = c.get('daily_budget') or c.get('lifetime_budget')
                eff = c.get('effective_status')
                rows.append({
                    'id': cid,
                    'name': c.get('name'),
                    'status': c.get('status'),                    # ACTIVE / PAUSED
                    'effective_status': eff,
                    'archived': eff in ('ARCHIVED', 'DELETED'),
                    'objective': c.get('objective'),
                    'budget': (int(db_) / 100.0) if db_ else None,
                    'budget_type': 'daily' if c.get('daily_budget') else ('lifetime' if c.get('lifetime_budget') else None),
                    'created_time': c.get('created_time'),
                })
            url = (body.get('paging') or {}).get('next')
    except requests.RequestException as e:
        if not rows:
            return {'ok': False, 'campaigns': [], 'error': f'الاتصال فشل: {e}'}
        logger.warning('تصفّح حملات ميتا اتقطع: %s', e)

    # الأحدث فوق، والمؤرشفة تحت عشان ماتزحمش الشغّالة.
    # الترتيب على مرحلتين لإن `sort` مستقر — الترتيب الأول بيفضل
    # محفوظ جوّه كل مجموعة بعد الترتيب التاني.
    rows.sort(key=lambda c: c.get('created_time') or '', reverse=True)
    rows.sort(key=lambda c: c['archived'])
    return {'ok': True, 'campaigns': rows, 'error': None}


def account_summary(days=30):
    """
    إجماليات كل الحساب في آخر `days` يوم — استدعاء واحد (level=account).
    للشريط المجمّع فوق صفحة الإعلانات: صرف/ظهور/نقرات/ليدز/تكلفة ليد.
    """
    if not is_configured():
        return {'ok': False, 'error': 'ربط ميتا مش متظبّط'}
    url = f'{GRAPH}/{_ad_account()}/insights'
    params = {
        'access_token': _token(), 'level': 'account',
        'fields': 'spend,impressions,clicks,reach,ctr,actions',
        'date_preset': 'last_30d' if days > 7 else 'last_7d',
    }
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
    except requests.RequestException as e:
        return {'ok': False, 'error': f'الاتصال فشل: {e}'}
    if r.status_code != 200:
        msg = (r.json().get('error', {}) or {}).get('message', r.text[:200])
        return {'ok': False, 'error': f'ميتا ردّت {r.status_code}: {msg}'}
    data = r.json().get('data') or []
    if not data:
        return {'ok': True, 'summary': {
            'spend': 0, 'impressions': 0, 'clicks': 0, 'reach': 0,
            'leads': 0, 'conversations': 0, 'replies': 0,
            'results': 0, 'result_kind': 'lead', 'cost_per_result': None,
            'cost_per_lead': None}, 'error': None}
    d = data[0]

    # ⚠️ العدّاد ده كان بيحسب **ليدز الفورم بس**، وحملات الشركة كلها
    # Click-to-WhatsApp (العميل بيدوس الإعلان ويفتح واتساب على طول،
    # مفيش فورم خالص). النتيجة اللي كانت على الشاشة:
    #
    #     مصروف ٢٤,٥١٩ درهم · «الليدز: ٢» · تكلفة الليد ١٢,٢٥٩ درهم
    #
    # والحقيقة من نفس رد ميتا: ٥٠٥ محادثة واتساب بدأت، يعني ٤٨.٥٥
    # درهم للمحادثة. الرقم القديم مكانش «تقريبي» — كان بيخلّي حملة
    # ناجحة تبان كارثة، وده رقم بتتاخد عليه قرارات صرف.
    spend = float(d.get('spend', 0) or 0)
    res = _results_from_actions(d.get('actions'), spend)
    return {'ok': True, 'summary': {
        'spend': round(spend, 2),
        'impressions': int(d.get('impressions', 0) or 0),
        'clicks': int(d.get('clicks', 0) or 0),
        'reach': int(d.get('reach', 0) or 0),
        **res,
    }, 'error': None}



# ══════════════════════════════════════════════════════════════
#  «النتيجة» في الإعلان — ليد فورم ولا محادثة واتساب؟
# ══════════════════════════════════════════════════════════════
#
# ⚠️ المنطق ده كان **مكرر في مكانين** (ملخّص الحساب وتفاصيل
# الحملة) وكل واحد بيحسب ليدز الفورم بس. وحملات الشركة كلها
# Click-to-WhatsApp — العميل بيدوس ويفتح واتساب على طول، مفيش
# فورم خالص. فالشاشة كانت بتقول «الليدز ٢» و«تكلفة الليد ١٢,٢٥٩
# درهم» بينما الحقيقة ٥٠٥ محادثة بـ٤٨.٥٥ درهم للواحدة.
#
# نسختين من نفس الحساب = واحدة بتتصلّح والتانية تفضل غلط.
def _results_from_actions(actions, spend):
    """يرجّع قاموس النتائج من مصفوفة actions اللي ميتا بترجّعها."""
    got = {}
    for a in (actions or []):
        with contextlib.suppress(Exception):
            got[a.get('action_type')] = int(float(a.get('value', 0)))

    def _s(*keys):
        return sum(got.get(k, 0) for k in keys)

    leads = _s('lead', 'leadgen_grouped', 'onsite_conversion.lead_grouped')
    # «محادثة بدأت» هي النتيجة الفعلية لحملة مراسلة.
    conversations = (_s('onsite_conversion.messaging_conversation_started_7d')
                     or _s('onsite_conversion.total_messaging_connection'))
    replies = _s('onsite_conversion.messaging_first_reply')

    if conversations:
        results, kind = conversations, 'conversation'
    else:
        results, kind = leads, 'lead'

    return {
        'leads': leads,
        'conversations': conversations,
        'replies': replies,
        'results': results,
        'result_kind': kind,
        'cost_per_result': round(spend / results, 2) if results else None,
        # متسيبة للتوافق — الواجهة بقت بتقرا cost_per_result
        'cost_per_lead': round(spend / leads, 2) if leads else None,
    }
def get_campaign_details(campaign_id):
    """
    تفاصيل حملة واحدة للعرض: الحالة والهدف والميزانية + إحصائيات
    الأداء (صرف/ظهور/نقرات/وصول/تكلفة النتيجة) + مجموعاتها الإعلانية.
    """
    if not is_configured():
        return {'ok': False, 'error': 'ربط ميتا مش متظبّط'}
    tok = _token()
    try:
        c = requests.get(f'{GRAPH}/{campaign_id}', params={
            'access_token': tok,
            'fields': 'id,name,status,effective_status,objective,'
                      'daily_budget,lifetime_budget,created_time,start_time,stop_time',
        }, timeout=TIMEOUT).json()
    except requests.RequestException as e:
        return {'ok': False, 'error': f'الاتصال فشل: {e}'}
    if c.get('error'):
        return {'ok': False, 'error': c['error'].get('message', 'تعذّر جلب الحملة')}

    db_ = c.get('daily_budget') or c.get('lifetime_budget')
    detail = {
        'id': c.get('id'), 'name': c.get('name'),
        'status': c.get('status'), 'effective_status': c.get('effective_status'),
        'objective': c.get('objective'),
        'budget': (int(db_) / 100.0) if db_ else None,
        'budget_type': 'daily' if c.get('daily_budget') else ('lifetime' if c.get('lifetime_budget') else None),
        'created_time': c.get('created_time'),
        'start_time': c.get('start_time'), 'stop_time': c.get('stop_time'),
    }

    # إحصائيات الأداء (كل عمر الحملة)
    insights = {}
    try:
        ins = requests.get(f'{GRAPH}/{campaign_id}/insights', params={
            'access_token': tok,
            'fields': 'spend,impressions,clicks,reach,ctr,cpc,cpm,actions',
        }, timeout=TIMEOUT).json().get('data', [])
        if ins:
            d = ins[0]
            spend = float(d.get('spend', 0) or 0)
            insights = {
                'spend': spend,
                'impressions': int(d.get('impressions', 0) or 0),
                'clicks': int(d.get('clicks', 0) or 0),
                'reach': int(d.get('reach', 0) or 0),
                'ctr': round(float(d.get('ctr', 0) or 0), 2),
                'cpc': round(float(d.get('cpc', 0) or 0), 2),
                **_results_from_actions(d.get('actions'), spend),
            }
    except requests.RequestException:
        pass
    detail['insights'] = insights

    # المجموعات الإعلانية
    adsets = []
    try:
        for a in requests.get(f'{GRAPH}/{campaign_id}/adsets', params={
            'access_token': tok, 'fields': 'id,name,status,daily_budget,lifetime_budget', 'limit': 50,
        }, timeout=TIMEOUT).json().get('data', []):
            ab = a.get('daily_budget') or a.get('lifetime_budget')
            adsets.append({
                'id': a.get('id'), 'name': a.get('name'), 'status': a.get('status'),
                'budget': (int(ab) / 100.0) if ab else None,
            })
    except requests.RequestException:
        pass
    detail['adsets'] = adsets
    return {'ok': True, 'campaign': detail, 'error': None}


def set_campaign_status(campaign_id, active):
    """
    فعّل (active=True) أو عطّل (active=False) حملة.

    ⚠️ محتاج توكن بصلاحية ads_management (متأكّدين إنها موجودة).
    ACTIVE = صرف فوري. المسار اللي بينده الدالة دي لازم يكون
    محمي بـadmin + تأكيد.
    """
    if not is_configured():
        return {'ok': False, 'error': 'ربط ميتا مش متظبّط'}
    status = 'ACTIVE' if active else 'PAUSED'
    url = f'{GRAPH}/{campaign_id}'
    try:
        r = requests.post(url, data={'status': status, 'access_token': _token()}, timeout=TIMEOUT)
    except requests.RequestException as e:
        return {'ok': False, 'error': f'الاتصال فشل: {e}'}
    if r.status_code != 200:
        msg = (r.json().get('error', {}) or {}).get('message', r.text[:200])
        logger.error('set_campaign_status %s → %s: %s', campaign_id, status, msg)
        return {'ok': False, 'error': f'ميتا ردّت {r.status_code}: {msg}'}
    logger.info('حملة %s → %s', campaign_id, status)
    return {'ok': True, 'status': status, 'error': None}


# ══════════════════════════════════════════════════════════════
#  الإنشاء بالنسخ (المرحلة B) — «اعمل إعلان زي ده»
# ══════════════════════════════════════════════════════════════
#
# ليه نسخ مش من الصفر؟ الإنشاء الكامل بيحتاج فورم ليدز + رفع صورة +
# استهداف — كلها قطع معقّدة وخطر تتظبط غلط على حساب فلوس حقيقي.
# النسخ بيعيد استخدام حملة **مُجرّبة** (فورمها وتصميمها واستهدافها)
# ويطلّع نسخة **PAUSED** بميزانية جديدة — المستخدم يراجع ويشغّل.

def _post(path, data):
    data = {**data, 'access_token': _token()}
    r = requests.post(f'{GRAPH}/{path}', data=data, timeout=TIMEOUT)
    return r


def duplicate_campaign(campaign_id, new_name=None):
    """
    ينسخ حملة (بكل مجموعاتها وإعلاناتها) كـPAUSED.

    ⚠️ ميتا بتحدّ النسخ المتزامن بأقل من ٣ عناصر. الحملة الكبيرة
    مافيهاش نسخ عميق مرة واحدة. الحل: ننسخ **قشرة الحملة** الأول
    (من غير مجموعات)، وبعدين ننسخ **كل مجموعة لوحدها** جوّاها (المجموعة
    وإعلاناتها غالبًا أقل من ٣). كله PAUSED — مفيش صرف لحد المراجعة.
    """
    if not is_configured():
        return {'ok': False, 'error': 'ربط ميتا مش متظبّط'}
    # ١) قشرة الحملة (من غير مجموعات)
    try:
        r = _post(f'{campaign_id}/copies', {'status_option': 'PAUSED', 'deep_copy': 'false'})
    except requests.RequestException as e:
        return {'ok': False, 'error': f'الاتصال فشل: {e}'}
    if r.status_code != 200:
        msg = (r.json().get('error', {}) or {}).get('message', r.text[:200])
        return {'ok': False, 'error': f'ميتا ردّت {r.status_code}: {msg}'}
    new_id = r.json().get('copied_campaign_id') or r.json().get('id')
    if not new_id:
        return {'ok': False, 'error': 'ميتا مرجّعتش رقم النسخة'}
    # ٢) اسم النسخة
    if new_name:
        with contextlib.suppress(requests.RequestException):
            _post(new_id, {'name': new_name})
    # ٣) انسخ كل مجموعة جوّا النسخة
    copied, failed = 0, 0
    try:
        adsets = requests.get(f'{GRAPH}/{campaign_id}/adsets',
                              params={'access_token': _token(), 'fields': 'id', 'limit': 100},
                              timeout=TIMEOUT).json().get('data', [])
    except requests.RequestException:
        adsets = []
    for a in adsets:
        try:
            ar = _post(f"{a['id']}/copies", {
                'campaign_id': new_id, 'deep_copy': 'true', 'status_option': 'PAUSED',
            })
            if ar.status_code == 200:
                copied += 1
            else:
                failed += 1
                logger.warning('نسخ مجموعة %s فشل: %s', a['id'], ar.text[:150])
        except requests.RequestException:
            failed += 1
    logger.info('اتنسخت حملة %s → %s (PAUSED) | مجموعات %d/%d',
                campaign_id, new_id, copied, len(adsets))
    return {'ok': True, 'new_campaign_id': new_id,
            'adsets_copied': copied, 'adsets_failed': failed, 'error': None}


def delete_campaign(campaign_id):
    """يمسح حملة نهائيًا من ميتا. (للتنظيف/التجربة.)"""
    if not is_configured():
        return {'ok': False, 'error': 'ربط ميتا مش متظبّط'}
    try:
        r = requests.delete(f'{GRAPH}/{campaign_id}', params={'access_token': _token()}, timeout=TIMEOUT)
    except requests.RequestException as e:
        return {'ok': False, 'error': f'الاتصال فشل: {e}'}
    if r.status_code != 200:
        msg = (r.json().get('error', {}) or {}).get('message', r.text[:200])
        return {'ok': False, 'error': f'ميتا ردّت {r.status_code}: {msg}'}
    return {'ok': True, 'error': None}


# ══════════════════════════════════════════════════════════════
#  سحب ليدز فيسبوك مباشرة (بديل الويبهوك)
# ══════════════════════════════════════════════════════════════
#
# الويبهوك بيحتاج FB_APP_SECRET + اشتراك من ميتا. لحد ما ده يتظبّط
# (أو حتى بعده كباك-أب)، بنسحب الليدز مباشرة من فورمات الصفحات
# بالتوكن (اللي عنده leads_retrieval). ده بيخلّي الليدز **تبان**
# من غير انتظار أي بلمبة. دالة نقية بترجّع ليدز متطبّعة — المسار
# اللي بينده هو اللي يكتبها في الـDB ويوزّعها.

# أسماء حقول ميتا القياسية → حقولنا
_STD_NAME = {'full_name', 'name', 'first_name', 'الاسم', 'الاسم_الكامل'}
_STD_PHONE = {'phone_number', 'phone', 'رقم_الهاتف', 'الهاتف', 'رقم_الجوال'}
_STD_EMAIL = {'email', 'البريد_الإلكتروني', 'الايميل'}


def _map_lead_fields(field_data):
    """يقسّم field_data لـ(name, phone, email, extra{تسمية:قيمة})."""
    name = phone = email = None
    extra = {}
    for fd in field_data or []:
        key = (fd.get('name') or '').strip()
        vals = fd.get('values') or []
        val = vals[0] if vals else ''
        low = key.lower()
        if low in _STD_NAME and not name:
            name = val
        elif low in _STD_PHONE and not phone:
            phone = val
        elif low in _STD_EMAIL and not email:
            email = val
        elif val:
            # حقل مخصّص (ميزانية، هدف، توقيت...) — للملخّص
            label = key.replace('_', ' ').replace('؟', '').strip()
            extra[label] = val
    return name, phone, email, extra


class LeadReadError(RuntimeError):
    """Safe to display: no provider URLs, access tokens or lead fields."""


def _lead_edge(path, token, params):
    rows, after, seen = [], None, set()
    for _ in range(_MAX_PAGES):
        query = dict(params)
        if after:
            query['after'] = after
        try:
            response = requests.get(f'{GRAPH}/{path}', params=query,
                                    headers={'Authorization': 'Bearer ' + token}, timeout=TIMEOUT)
            body = response.json()
        except (requests.RequestException, ValueError):
            raise LeadReadError('Meta lead retrieval connection failed; no successful empty result') from None
        if response.status_code != 200 or body.get('error'):
            error = body.get('error') or {}
            raise LeadReadError(f"Meta lead retrieval rejected: HTTP {response.status_code}, code {error.get('code', 'unknown')}")
        if not isinstance(body.get('data'), list):
            raise LeadReadError('Meta returned an invalid lead collection')
        rows.extend(body['data'])
        paging = body.get('paging') or {}
        if not paging.get('next'):
            return rows
        after = (paging.get('cursors') or {}).get('after')
        if not after or after in seen:
            raise LeadReadError('Meta lead pagination is incomplete; retry required')
        seen.add(after)
    raise LeadReadError('Meta lead pagination limit reached; result is incomplete')


def pull_recent_leads(days=30, per_form=200, page_ids=None):
    """Read all bounded pages and forms; never treat a provider error as zero leads.

    Instant forms only. Click-to-WhatsApp enquiries arrive through the linked
    WhatsApp channel, not this endpoint. Returned credentials remain in memory.
    """
    from datetime import timezone
    if not isinstance(days, int) or not 1 <= days <= 90:
        return {'ok': False, 'leads': [], 'error': 'Lead lookback must be 1 to 90 days'}
    if not looks_real(_token()):
        return {'ok': False, 'leads': [], 'error': 'Meta lead access is not configured'}
    token = _token()
    out, forms_scanned, seen_leads, no_contact = [], 0, set(), 0
    try:
        pages = _lead_edge('me/accounts', token, {'fields': 'id,name,access_token', 'limit': 100})
        if page_ids is not None:
            allowed = set(map(str, page_ids))
            pages = [page for page in pages if str(page.get('id')) in allowed]
            if {str(page.get('id')) for page in pages} != allowed:
                raise LeadReadError('A configured Meta page is inaccessible; review its lead permissions')
        if not pages:
            raise LeadReadError('No accessible Meta pages; verify page and lead permissions')
        since = int(datetime.now(timezone.utc).timestamp()) - days * 86400
        for page in pages:
            page_id = page.get('id')
            page_token = page.get('access_token')
            if not page_id or not page_token:
                raise LeadReadError('A Meta page access token is unavailable')
            forms = _lead_edge(f'{page_id}/leadgen_forms', page_token,
                               {'fields': 'id,name,leads_count', 'limit': 100})
            for form in forms:
                if not form.get('id'):
                    raise LeadReadError('Meta returned a form without an identifier')
                forms_scanned += 1
                if form.get('leads_count') == 0:
                    continue
                leads = _lead_edge(f"{form['id']}/leads", page_token, {
                    'fields': 'id,created_time,field_data', 'limit': min(200, max(1, per_form)),
                    'filtering': json.dumps([{'field': 'time_created', 'operator': 'GREATER_THAN', 'value': since}]),
                })
                for lead in leads:
                    lid = lead.get('id')
                    if not lid or lid in seen_leads:
                        continue
                    seen_leads.add(lid)
                    name, phone, email, extra = _map_lead_fields(lead.get('field_data'))
                    if not phone and not email:
                        no_contact += 1
                        continue
                    out.append({'leadgen_id': lid, 'form_id': form['id'],
                                'form_name': form.get('name'), 'page_id': page_id,
                                'created_time': lead.get('created_time'), 'name': name,
                                'phone': phone, 'email': email, 'extra': extra})
    except LeadReadError as error:
        logger.warning('Meta lead retrieval failed: %s', error)
        return {'ok': False, 'leads': [], 'forms_scanned': forms_scanned, 'error': str(error)}
    return {'ok': True, 'leads': out, 'forms_scanned': forms_scanned,
            'no_contact': no_contact, 'error': None, 'channel': 'instant_forms'}
