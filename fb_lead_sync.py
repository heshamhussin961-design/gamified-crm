"""
fb_lead_sync.py — سحب ليدز إعلانات فيسبوك تلقائيًا وإضافتها للـCRM.

بديل الويبهوك: بدل ما نستنى ميتا تبعت (ده محتاج FB_APP_SECRET
واشتراك)، بنسحب الليدز مباشرة بالتوكن (عنده leads_retrieval).

بيتنده من مكانين:
- endpoint الزر (POST /api/admin/ads/pull-leads)
- مهمة الـcron كل ٥ دقايق (python fb_lead_sync.py) → أوتوماتيك بالكامل

dedup بالتليفون (upsert_lead). التوزيع على العدلي (FB_LEADS_ASSIGN_TO).
"""

import contextlib
import os

import db_client
from core import db, logger
from lead_upsert import clean_phone, upsert_lead
import meta_ads


def _ensure_db():
    """
    لما السكريبت يشتغل مستقل (من الـcron) الـclient بيبقى None لحد
    ما نهيّئه. جوّا التطبيق بيبقى مهيّأ خلاص فده بيعدّي بسرعة.
    """
    if db_client.db is None:
        db_client.init_clients()


def sync(days=7):
    """
    يسحب ليدز آخر `days` يوم ويضيفها. بيرجّع dict بالأعداد.

    الافتراضي ٧ أيام: المهمة بتشتغل كل ٥ دقايق فنافذة صغيرة تكفي
    وتقلّل الحِمل — والتكرار محمي بالـupsert بأي حال.
    """
    _ensure_db()
    res = meta_ads.pull_recent_leads(days=days)
    if not res.get('ok'):
        logger.warning('سحب ليدز فيسبوك التلقائي فشل: %s', res.get('error'))
        return {'ok': False, 'error': res.get('error'), 'created': 0}

    owner = os.getenv('FB_LEADS_ASSIGN_TO', '').strip()
    created = updated = skipped = 0
    for ld in res.get('leads', []):
        phone = ld.get('phone') or ''
        # ⚠️ `facebook_form_id` و`source_detail` **مكانوش بيتحفظوا**.
        # النتيجة اللي اتقاست على القاعدة: ١٠,٦٥٢ ليد و`facebook_form_id`
        # فيهم كلهم = NULL. يعني كنا عارفين إن الليد جاي من إعلان،
        # ومش عارفين **من أنهي إعلان** — والمندوب اللي بيرد عليه
        # مش عارف هو رد على أنهي حملة أصلاً.
        #
        # `pull_recent_leads` بيرجّع `form_id` و`form_name` من الأول،
        # فالمعلومة كانت موجودة وبتترمي.
        row = {
            'phone': phone or None,
            'phone_clean': clean_phone(phone) if phone else None,
            'name': ld.get('name'),
            'email': ld.get('email'),
            'source': 'facebook_lead_ad',
            'source_detail': ld.get('form_name') or None,
            'facebook_form_id': ld.get('form_id') or None,
            'status': 'new',
            'quality': 'warm',
            'imported_from': f"fb_leadgen_{ld.get('leadgen_id')}",
        }
        if owner:
            row['assigned_to'] = owner
        try:
            lead_row, was_created = upsert_lead(db, row)
        except Exception as e:
            logger.warning('سحب ليدز: فشل حفظ %s: %s', ld.get('leadgen_id'), e)
            skipped += 1
            continue
        if was_created:
            created += 1
            extra = ld.get('extra') or {}
            if extra and lead_row and lead_row.get('id'):
                summary = ' • '.join(f'{k}: {v}' for k, v in extra.items())
                note = f"من فورم فيسبوك «{ld.get('form_name') or '—'}» — {summary}"
                with contextlib.suppress(Exception):
                    db.table('lead_notes').insert({
                        'lead_id': lead_row['id'], 'note_text': note,
                    }).execute()
        else:
            updated += 1

    out = {'ok': True, 'fetched': len(res.get('leads', [])),
           'created': created, 'updated': updated, 'skipped': skipped,
           'forms_scanned': res.get('forms_scanned', 0)}
    if created:
        logger.info('سحب ليدز فيسبوك التلقائي: %d ليد جديد دخل', created)
    return out


if __name__ == '__main__':
    import sys
    _days = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    print(sync(days=_days))
