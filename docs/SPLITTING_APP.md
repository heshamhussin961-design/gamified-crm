# تقسيم `app.py` — الطريقة والإثبات

## الوضع الحقيقي (١٨ سبتمبر ٢٠٢٦)

`app.py` = **١٣,١٦٦ سطر · ٢٧١ مسار · ٦٥ قسم**.

بس التقسيم **مش من الصفر** — النصف الأول اتعمل خلاص:

| الملف | أسطر | اللي فيه |
|---|---|---|
| `core.py` | ١,٩٣١ | الطبقة المشتركة: `db` · `supabase` · الديكوريترز · الصلاحيات · الردود |
| `modules/messaging.py` | ٢,٧٦٤ | الرسايل والواتساب |
| `modules/gamification.py` | ١,٢٥٤ | الألعاب والنقاط |
| `modules/accounting.py` | ١,٠٠٤ | الحسابات |
| `modules/agent_chat.py` | ٧٨٠ | شات الوكيل |
| `modules/offers.py` | ٧٢٨ | العروض |
| `modules/system_health.py` | ٢٢٧ | صحة النظام |
| `modules/bot_admin.py` | ١٦٦ | إدارة البوت |

يعني **٦,٩٢٤ سطر اتنقلوا بالفعل** في ٧ Blueprints، والنمط اشتغل وثبت.
اللي فاضل هو تكملة نفس الشغل على `app.py`، مش اختراع طريقة جديدة.

## النمط (متبّع بالفعل — اتبعه زي ما هو)

```python
# modules/<المجال>.py
from flask import Blueprint
from core import check_role, db, success_response      # ← من النواة بس

bp = Blueprint('<المجال>', __name__)                    # ← من غير url_prefix

@bp.route('/api/...')                                   # ← المسار زي ما هو بالحرف
@check_role(['admin'])
def handler(): ...
```

ثم في `app.py` تضيف الاسم لسطر التسجيل الموجود:

```python
for _bp in (accounting_bp, offers_bp, ..., <الجديد>_bp):
    app.register_blueprint(_bp)
```

⚠️ **من غير `url_prefix`.** المسارات لازم تفضل حرفيًا زي ما هي — أي بادئة
جديدة بتكسر كل نداء في الواجهة وكل تكامل خارجي.

## الإثبات — من غيره ماتنقلش سطر

```bash
python tools/route_snapshot.py --write   # مرة واحدة، قبل ما تبدأ (اتعملت)
python tools/route_snapshot.py           # بعد كل خطوة
pytest tests/test_route_table.py
```

الصورة الذهبية (`tests/route_table.golden.json`) فيها **٤١٣ قاعدة**،
منها **٣٤٦ بحُرّاسها** (`@check_role` بأدوارها، `@rate_limit` بحدودها،
`@require_data_owner` …).

**الخطر اللي الأداة دي موجودة عشانه:** مسار يتنقل ويفقد `@check_role`.
النظام بيفضل شغّال عادي، كل الاختبارات الوظيفية بتعدّي، ومحدش ياخد باله
إن المسار بقى مفتوح للكل. الاختبار ده بيمسكها وبيقولك «كان: … بقى: —».

اتجرّب فعليًا: شيلنا `@check_role(['admin', 'manager'])` من مسار حقيقي،
والاختبار سقط بالرسالة الصح، ورجع يعدّي لما رجّعناها.

المقارنة شغّالة تلقائيًا جوّه `npm run lint:backend` → يعني جوّه
`npm run check` → يعني في الـpre-push hook.

## اتعمل — ١٨ سبتمبر ٢٠٢٦

`app.py`: **١٣,١٦٦ → ٧,٥٣٣ سطر** (تحت خط الـ١٠ آلاف). جدول المسارات:
٤١٣ قاعدة، **صفر فرق** في كل مرحلة. الاختبارات: ١٦٠٠ عدّى.

| وحدة جديدة | أسطر | اللي فيها |
|---|---|---|
| `modules/leads.py` | ١,٦٦٧ | القايمة، الفتح (`lead_guard`)، الحالة، الإضافة، الاستيراد، التوزيع |
| `modules/ads.py` | ٩٥٥ | الحملات + ويبهوك Meta + استقبال الليدز |
| `modules/profile.py` | ٨٢٩ | ملف الموظف + المستندات الشخصية |
| `modules/listings.py` | ٦٣٦ | العقارات + فيد Property Finder / Bayut |
| `modules/attendance.py` | ٥٨٧ | الحضور والانصراف + إعدادات الموقع |
| `modules/reports.py` | ٥٢٠ | التقارير |
| `modules/files.py` | ٣٩٢ | الملفات المرفوعة + الروابط الموقّعة |
| `modules/admin_tools.py` | ٣٦٦ | محادثات البوت، التوظيف، الإصدارات، المتصلين |
| `modules/api_docs.py` | ١٦٠ | OpenAPI / Swagger |

مساعدات عامة اتنقلت لـ`core.py`: `_env_num`، `geocode_location`،
`_is_admin_user`، `LEAD_OPEN_CAP`/`_open_leads_count`.

### الأدوات

```bash
python tools/extract_routes.py --section "NAME" --list         # شوف القسم
python tools/extract_routes.py --functions "a,b,c" --module x   # انقل بالاسم
python tools/fix_module_imports.py modules/x.py                # كمّل الاستيرادات
python tools/move_defs.py modules/x.py CONST_A helper_b        # انقل ثوابت/مساعدات
python tools/route_snapshot.py                                 # قارن بالصورة
```

⚠️ **اللافتات مش حدود.** قسم «API DOCS» كان جوّاه صفحات الهبوط ومعالج
الأخطاء العام. انقل بـ`--functions` بأسماء صريحة.

### اللي الإثبات مسكه في الطريق — اقراه قبل ما تنقل حاجة تانية

1. **باتش على المكان الغلط = اختبار عامي.** اختبارات توقيع ويبهوك فيسبوك
   كانت بتعمل `monkeypatch.setattr(app, 'FB_APP_SECRET', ...)`. بعد النقل
   الكود بيقرا من `modules.ads` — فالباتش على `app` ماكانش بيغيّر حاجة.
   **ابتش الوحدة اللي بتقرا الاسم، مش `app`.**
2. **«أول ظهور في المصدر» بيتكسر.** اختبار كان بيدوّر على أول
   `query = db.table('leads')` في `app.py`. بعد التقسيم أول ظهور بقى في
   `gamification.py`، والنمط جرى ١٢ ألف حرف لدالة تانية. استخدم
   `server_fn('get_leads')` من `tests/_server_src.py` — بيدوّر بالاسم.
3. **اختبار كان أعمى من الأول.** اختبار عمود `followup_deadline` كان
   بيلاقي الكلمة في **التعليق** اللي فوق العمود، فكان بيعدّي حتى لو
   العمود اتمسح. اتكشف لما جرّبنا إنه يقدر يفشل. اتصلح.

## الترتيب المقترح للباقي

| # | القسم | أسطر | ملاحظة |
|---|---|---|---|
| ١ | API DOCS | ٥٤٩ | مقفول على نفسه — بروفة آمنة |
| ٢ | FILE SERVING | ٣٧١ | مسارين بس |
| ٣ | ATTENDANCE · LISTINGS | ١,١٩١ | حدودها واضحة |
| ٤ | AD WEBHOOK · AD CAMPAIGNS | ٩٣٢ | الويبهوك ليه اختبارات كويسة |
| ٥ | EMPLOYEE PROFILE | ١,١٣٦ | ٢٦ مسار وبيلمس الصلاحيات — ركّز |
| ٦ | **LEADS** | ٢,١٤٥ | **آخر واحد.** أخطر قسم في النظام |

بعدها `app.py` بيبقى ~٨٠٠ سطر (تركيب بس) وأكبر ملف تاني ~٢,١٤٥.

## قواعد لازمة

1. **مرحلة = كوميت = نشر.** مش كلهم مرة واحدة. لو مرحلة وقّعت حاجة،
   الرجوع خطوة مش سبعة.
2. **مسار جديد مقصود؟** حدّث الصورة (`npm run routes:snapshot`) **وقول
   في الكوميت ليه**. تحديث الصورة من غير سبب مكتوب = إلغاء الحارس.
3. **مسار واحد في المرة عند LEADS.** ٢,١٤٥ سطر مايتنقلوش في كوميت واحد.
