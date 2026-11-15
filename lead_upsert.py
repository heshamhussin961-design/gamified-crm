"""
lead_upsert.py — المكان الوحيد اللي بيتعمل فيه ليد جديد.

**المشكلة اللي بيحلها:**
كان فيه ١٠ مسارات مختلفة بتعمل `leads.insert` — إضافة يدوي، استيراد
إكسل، ويبهوك ميتا، ويبهوك عام، واتساب، حصاد أرقام، وسكريبتات. **تلاتة
منهم بس** كانوا بيفحصوا الرقم موجود قبل كده. الباقي بيضيف على طول.

النتيجة (أغسطس ٢٠٢٦): ٢٨ نسخة زيادة من ١٠,٤٧٩ ليد — ونسخة واحدة
منهم عند **مندوبين مختلفين**، يعني اتنين من الفريق بيكلّموا نفس
الشخص من غير ما يعرفوا. والنسبة كانت بتكبر مع كل استيراد.

**القواعد اللي الملف ده بيمشي عليها:**

١. **الرقم هو الهوية.** `phone_clean` (أرقام بس، من غير + ولا مسافات).
   ليد من غير رقم مالوش هوية — بيتضاف عادي من غير فحص.

٢. **مابيتكتبش فوق بيانات موجودة.** الليد الموجود بياخد الخانات
   **الفاضية** بس من الجديد. الاسم اللي المندوب كتبه بإيده ماينفعش
   يتمسح بـ«عميل واتساب» جاي من ويبهوك.

٣. **`assigned_to` مابيتلمسش أبداً.** لو الليد عند مندوب، بيفضل عنده.
   استيراد بيسرق ليد من مندوب أسوأ بكتير من نسخة مكررة.

٤. **الملاحظات بتتضاف مابتتبدلش** — سطر جديد تحت القديم.
"""

import logging
import re

logger = logging.getLogger(__name__)

# خانات ممنوع الوارد الجديد يلمسها في ليد موجود مهما كان.
# `assigned_to` هنا لأن سرقة ليد من مندوب أسوأ من التكرار نفسه.
# `created_by` محمي زي `assigned_to` بالظبط: مين ضاف الليد حقيقة
# تاريخية مابتتغيّرش. من غيره، أول استيراد إكسل أو ويبهوك بيمرّ على
# الرقم بيدهس اسم اللي ضافه أصلاً.
PROTECTED = frozenset({'id', 'assigned_to', 'created_by', 'created_at', 'new_lead_received_at',
                       'is_active', 'phone_clean', 'total_xp', 'contact_count'})


# أكواد الدول اللي بتظهر في الداتا. لازمة عشان نعرف إن `971963…`
# ده رقم سوري اتلزق عليه كود الإمارات، مش رقم إماراتي طويل.
_COUNTRY_CODES = ('971', '966', '974', '973', '968', '965',
                  '20', '963', '962', '961', '964', '91', '92', '90', '44', '1')

_LOCAL_CODE = '971'  # الشركة في دبي — الرقم المحلي `05x` إماراتي


def clean_phone(value) -> str:
    """
    الرقم في صيغة موحّدة — أرقام بس، بكود دولة واحد، من غير صفر محلي.

    ⚠️ ده كان `re.sub(r'\\D', '', …)` وبس، والـdocstring كانت بتدّعي
    إنه بيوحّد الصيغ وهو مابيعملش. النتيجة على بيانات حقيقية: ١٦ رقم
    اتخزّنوا بصيغتين، والفهرس الفريد مشافهمش مكررين لأن المفتاح
    مختلف حرفياً.

    الأنماط اللي اتلاقت في القاعدة (أغسطس ٢٠٢٦):
        9710501233628    → 971501233628   (كود + صفر محلي)
        971971506115013  → 971506115013   (كود مكرر)
        971963997155888  → 963997155888   (كود إماراتي فوق رقم سوري)
        00971501234567   → 971501234567   (بادئة دولية)
        0501234567       → 971501234567   (محلي)

    ⚠️ **مابيصلّحش أخطاء الكتابة.** `99…` بدل `97…` أو `29` بدل `20`
    مش صيغة — دي غلطة إدخال، وتصحيحها تخمين ممكن يوصل رسالة لواحد
    تاني خالص. دي بتتساب للمراجعة اليدوية.
    """
    d = re.sub(r'\D', '', str(value or ''))
    if not d:
        return ''

    if d.startswith('00'):
        d = d[2:]

    # كود متكرر أو كود إماراتي ملزوق فوق رقم دولي كامل.
    # الشرط `len(rest) >= 10` بيمنع إننا نقص كود من رقم قصير أصلاً.
    for _ in range(3):
        if d.startswith(_LOCAL_CODE):
            rest = d[len(_LOCAL_CODE):]
            if rest.startswith('0') and len(rest) == 10:
                d = _LOCAL_CODE + rest[1:]          # 971 + 0 5xxxxxxxx
                continue
            if len(rest) >= 11 and rest.startswith(_COUNTRY_CODES):
                d = rest                             # 971 + رقم كامل
                continue
        break

    # رقم محلي من غير كود دولة: `05xxxxxxxx`
    if d.startswith('0') and len(d) == 10:
        d = _LOCAL_CODE + d[1:]

    return d


def _blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _first(data):
    """
    أول صف من رد PostgREST.

    ⚠️ `res.data` ممكن ترجع **قايمة** أو **صف واحد**: `.single()`
    بترجّع كائن، والعادي بيرجّع قايمة. الافتراض إنها قايمة دايماً
    بيرمي `KeyError` على الصف الواحد — والاستثناء ده كان بيتبلع في
    مسار استيراد الإكسل ويخلّي العدّاد صفر من غير سبب باين.
    """
    if not data:
        return None
    if isinstance(data, dict):
        return data
    return data[0] if len(data) else None


def find_existing(db, phone_clean: str):
    """
    الليد الموجود بنفس الرقم، أو None.

    ⚠️ بيدوّر في **النشط وغير النشط**. الليد المؤرشف لسه بيحمل تاريخ
    وملاحظات؛ لو تجاهلناه هنعمل نسخة جديدة ونفقد اللي فات.
    """
    if not phone_clean:
        return None
    res = db.table('leads').select('*').eq(
        'phone_clean', phone_clean
    ).order('created_at', desc=False).limit(1).execute()
    return _first(res.data)


def merge_fields(existing: dict, incoming: dict) -> dict:
    """
    اللي هيتحدّث في الليد الموجود — الخانات الفاضية بس.

    الملاحظات استثناء: بتتضاف تحت القديمة بدل ما تمسحها.
    """
    updates = {}
    for k, v in (incoming or {}).items():
        if k in PROTECTED or _blank(v):
            continue
        if k == 'notes':
            old = (existing.get('notes') or '').strip()
            new = str(v).strip()
            if new and new not in old:
                updates['notes'] = f'{old}\n{new}'.strip()
            continue
        if _blank(existing.get(k)):
            updates[k] = v
    return updates


def upsert_lead(db, row: dict, *, allow_reactivate: bool = True):
    """
    بيعمل الليد، أو بيحدّث الموجود لو الرقم متكرر.

    بيرجّع: `(lead: dict|None, created: bool)`

    ⚠️ **بيرفع الاستثناء لو الإضافة فشلت** بدل ما يرجّع None بصمت.
    المسار اللي بيندهه هو اللي يقرر يبلّغ ولا يسجّل — بس لازم يعرف.
    """
    phone_clean = row.get('phone_clean') or clean_phone(row.get('phone'))
    if phone_clean:
        row = {**row, 'phone_clean': phone_clean}

    existing = None
    if phone_clean:
        try:
            existing = find_existing(db, phone_clean)
        except Exception as e:
            # ⚠️ الفحص فشل ≠ الرقم مش موجود. بنسجّل بصوت عالي عشان
            # النسخة المكررة اللي هتتعمل دلوقتي يبقى ليها سبب مكتوب.
            # (المسار القديم كان بيسجّل ده على debug ويكمّل — فالتكرار
            # كان بيحصل من غير ما حد يعرف.)
            logger.error('فحص التكرار فشل لـ%s — الليد هيتضاف وممكن يتكرر: %s',
                         phone_clean, e)

    if existing:
        updates = merge_fields(existing, row)
        if not existing.get('is_active') and allow_reactivate:
            updates['is_active'] = True
        # ليد موجود من غير صاحب = مالوش من يسرقه. اللي بيضيف الرقم
        # دلوقتي ياخده. من غير ده المندوب بيضيف رقم، الطلب بينجح،
        # وبعدين مالاقيش الليد في قايمته ولا يقدر يعدّله — أشهر
        # شكوى وصلت من الفريق. assigned_to لسه محمي لو ليه صاحب.
        if not existing.get('assigned_to') and (row or {}).get('assigned_to'):
            updates['assigned_to'] = row['assigned_to']
        if updates:
            try:
                db.table('leads').update(updates).eq('id', existing['id']).execute()
                existing.update(updates)
            except Exception as e:
                logger.error('تحديث الليد المكرر %s فشل: %s', existing['id'], e)
        return existing, False

    res = db.table('leads').insert(row).execute()
    return _first(res.data), True
