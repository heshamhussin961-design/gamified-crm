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

def list_campaigns(limit=100):
    """
    قايمة الحملات بحالتها الحالية (للتحكم — تفعيل/تعطيل).

    effective_status = الحالة الفعلية على ميتا (ممكن تختلف عن status
    لو الحساب موقوف أو الإعلان تحت المراجعة).
    """
    if not is_configured():
        return {'ok': False, 'campaigns': [], 'error': 'ربط ميتا مش متظبّط'}
    url = f'{GRAPH}/{_ad_account()}/campaigns'
    params = {
        'access_token': _token(),
        'fields': 'id,name,status,effective_status,objective,'
                  'daily_budget,lifetime_budget,created_time',
        'limit': limit,
    }
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
    except requests.RequestException as e:
        return {'ok': False, 'campaigns': [], 'error': f'الاتصال فشل: {e}'}
    if r.status_code != 200:
        msg = (r.json().get('error', {}) or {}).get('message', r.text[:200])
        return {'ok': False, 'campaigns': [], 'error': f'ميتا ردّت {r.status_code}: {msg}'}
    rows = []
    for c in (r.json().get('data') or []):
        # الميزانية بتيجي بالسنت (أصغر وحدة) — نحوّلها لوحدة العملة.
        db_ = c.get('daily_budget') or c.get('lifetime_budget')
        rows.append({
            'id': c.get('id'),
            'name': c.get('name'),
            'status': c.get('status'),                    # ACTIVE / PAUSED
            'effective_status': c.get('effective_status'),
            'objective': c.get('objective'),
            'budget': (int(db_) / 100.0) if db_ else None,
            'budget_type': 'daily' if c.get('daily_budget') else ('lifetime' if c.get('lifetime_budget') else None),
            'created_time': c.get('created_time'),
        })
    return {'ok': True, 'campaigns': rows, 'error': None}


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
        try:
            _post(new_id, {'name': new_name})
        except requests.RequestException:
            pass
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
