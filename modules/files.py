"""
خدمة الملفات المرفوعة + سجل أخطاء المتصفح

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import time

from flask import Blueprint, current_app, request, send_from_directory

from core import (_env_num, _ip_rate_ok, _verify_token_cached, db, error_response,
                  logger, quiet)

bp = Blueprint('files', __name__)

_storage_path = os.path.abspath(os.getenv('FILE_STORAGE_PATH', 'uploads'))
_files_url = os.getenv('FILE_STORAGE_URL', '/files').rstrip('/')

# ⚠️ الصوت لازم يبقى `inline`. لو اتقدّم كـ`attachment` المتصفح
# بيعامله كتحميل: `<audio>` بيشغّل أول جزء وصل وبعدين بيقف، والتنقّل
# داخل المقطع مابيشتغلش خالص — ده كان سبب «الفويس بيسمع أول ثانيتين
# وبس». الامتدادات دي كلها ملفات وسائط مش قابلة للتنفيذ في المتصفح،
# فتقديمها inline مابيفتحش نفس باب الـHTML/SVG اللي القايمة دي أصلاً
# موجودة عشانه.
_INLINE_SAFE = ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.pdf',
                '.webm', '.ogg', '.oga', '.mp3', '.wav', '.m4a', '.aac')

# البصمة الأولى لكل نوع — بتتقرا من أول بايتات الملف
_MAGIC = (
    (b'%PDF',              'application/pdf'),
    (b'\xff\xd8\xff',      'image/jpeg'),
    (b'\x89PNG\r\n\x1a\n', 'image/png'),
    (b'GIF87a',            'image/gif'),
    (b'GIF89a',            'image/gif'),
)



# ─────────────────────────────────────────────────────────────
#  روابط موقّعة للمستندات
# ─────────────────────────────────────────────────────────────
#  المشكلة: /api/documents بيفلتر المستندات الشخصية صح (الجواز
#  والهوية والراتب لصاحبها وللأدمن بس) — بس **الملف نفسه** كان
#  مفتوح. أي حد يعرف الرابط بيتخطى الفلتر كله.
#
#  ليه توقيع مش توثيق عادي؟ المتصفح مابيبعتش هيدر Authorization
#  مع <img src> ولا مع فتح رابط في تاب جديد. فالتوقيع بيتحط في
#  الرابط نفسه وقت ما القائمة بترجع — والقائمة هي اللي بتفحص
#  الصلاحية أصلاً.
#
#  الصور والبروشورات (avatars/listings/brochures) مفتوحة زي ما
#  هي — مش بيانات حساسة وبتتعرض في <img> في كل مكان.

# ⚠️ `chat_voice/` و`chat_files/` اتضافوا (٩ سبتمبر).
#
# قبل كده كانوا محميين بصعوبة تخمين الاسم بس — ١٢ حرف hex عشوائي
# في أول اسم الملف. ٤٨ بت كفاية عمليًا ضد التخمين، بس مش حماية:
# أي رابط يتسرب (سجل بروكسي، سكرين شوت، تاريخ متصفح على جهاز
# مشترك) بيفضل شغّال للأبد ولأي حد.
#
# ورسايل الشات الصوتية والملفات بين الموظفين محتواها شخصي زي
# المستندات بالظبط.
#
# التوقيع بيخلي الرابط ينتهي بعد ساعتين ويتربط بالمسار نفسه.
_SIGNED_PREFIXES = ('documents/', 'chat_voice/', 'chat_files/')

# كانت ٨ ساعات. المشكلة إن الرابط الموقّع بيشتغل مع أي حد يحصل
# عليه — سجل المتصفح، سكرين شوت في جروب، لوج بروكسي — فمدة
# الصلاحية هي فعليًا نافذة التسريب. ساعتين بتغطي جلسة شغل عادية
# (الروابط بتتولّد كل مرة الصفحة تتفتح)، ولو خلصت الرسالة واضحة
# وبتقول اعمل تحديث. القيمة قابلة للضبط لو طلعت قصيرة عمليًا.
_SIGN_TTL = _env_num('FILE_SIGN_TTL_SECONDS', 2 * 3600, int)

# مفتاح التوقيع. الترتيب: مفتاح مخصص → مفتاح الخدمة كاحتياطي.
# مفيش قيمة افتراضية ثابتة: مفتاح مكتوب في الكود معناه إن أي حد
# يقرا الريبو يزوّر توقيع لأي مستند. لو الاتنين ناقصين والنظام
# في وضع الإنتاج، الإقلاع بيقف — أحسن من نظام شغّال بحماية وهمية.
_FILE_SIGN_KEY_RAW = (
    os.getenv('FILE_SIGN_KEY')
    or os.getenv('SUPABASE_SERVICE_KEY', '')
).strip()

if not _FILE_SIGN_KEY_RAW:
    if os.getenv('FLASK_ENV', '').lower() == 'production':
        raise RuntimeError(
            'FILE_SIGN_KEY مطلوب في الإنتاج — من غيره روابط المستندات '
            'الشخصية مش محميّة. ولّد واحد: python -c "import secrets;'
            'print(secrets.token_hex(32))"'
        )
    # خارج الإنتاج: مفتاح عشوائي لكل تشغيل. الروابط بتبطل بعد
    # إعادة التشغيل، وده مقبول في التطوير ومابيسربش حاجة.
    _FILE_SIGN_KEY_RAW = secrets.token_hex(32)
    logger.warning('FILE_SIGN_KEY مش مضبوط — اتولّد مفتاح مؤقت لهذه الجلسة')

_FILE_SIGN_KEY = _FILE_SIGN_KEY_RAW.encode()

def _sniff_type(relpath):
    """
    نوع الملف من محتواه — للملفات اللي اتحفظت من غير امتداد.

    اسم عربي زي `الهوية.pdf` كان بيتحوّل لـ`pdf` بعد التنظيف
    (secure_filename بتمسح غير اللاتيني)، فالملف بقى بلا امتداد
    والمتصفح بيفتح صفحة بيضا. الاتصلح في الرفع الجديد، بس ده
    بينقذ اللي اترفع قبل كده.
    """
    try:
        full = os.path.join(_storage_path, relpath)
        with open(full, 'rb') as fh:
            head = fh.read(16)
    except OSError:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:8685)', exc_info=True)
        return None
    for sig, mime in _MAGIC:
        if head.startswith(sig):
            return mime
    if head[8:12] == b'WEBP':
        return 'image/webp'
    return None


def _file_sig(relpath, exp, uid=''):
    return hmac.new(
        _FILE_SIGN_KEY, f'{relpath}:{exp}:{uid}'.encode(), hashlib.sha256
    ).hexdigest()[:32]


def sign_file_url(file_url, ttl=_SIGN_TTL, uid=None):
    """بيضيف توقيع للرابط لو الملف من فئة محمية.

    الرابط اللي فيه `?` كان بيترجع زي ما هو من غير توقيع — يعني أي
    مستند اتخزّن رابطه بـquery كان بيتقدّم مكشوف. دلوقتي بنشيل
    الـquery القديم ونوقّع المسار النضيف.

    `uid` (اختياري) — بيتحط جوّه التوقيع نفسه، مش مجرد باراميتر
    زيادة. لو حد غيّره في الرابط التوقيع بيبوظ. الغرض: `serve_uploaded_file`
    يعرف يسجّل **مين فعليًا فتح المستند** من غير Authorization هيدر
    (المتصفح مابيبعتوش مع `<a href>` عادي) — عشان تقرير «مين حمّل إيه».
    """
    if not file_url:
        return file_url
    base = file_url.split('?', 1)[0]
    rel = base.split(_files_url + '/', 1)[-1].lstrip('/')
    if not rel.startswith(_SIGNED_PREFIXES):
        return file_url
    exp = int(time.time()) + ttl
    uid_part = str(uid) if uid else ''
    qs = f'exp={exp}&sig={_file_sig(rel, exp, uid_part)}'
    if uid_part:
        qs += f'&uid={uid_part}'
    return f'{base}?{qs}'


@bp.route(_files_url + '/<path:relpath>')
def serve_uploaded_file(relpath):
    """
    تقديم الملفات المرفوعة.

    الفئات المحمية محتاجة توقيع صالح. الباقي مفتوح (صور وبروشورات).

    الرفع بقى مفلتر بالامتداد (storage_local)، بس الملفات اللي
    اترفعت **قبل** الفلترة لسه موجودة على القرص. فبنجبر تحميلها
    بدل عرضها، ماعدا الصور والـPDF — كده أي HTML قديم بينزل كملف
    مش بيتنفّذ في المتصفح.
    """
    if relpath.startswith(_SIGNED_PREFIXES):
        try:
            exp = int(request.args.get('exp', 0))
        except ValueError:
            exp = 0
        sig = request.args.get('sig', '')
        uid = request.args.get('uid', '')
        if exp < time.time():
            return error_response('انتهت صلاحية الرابط — افتح المستند من النظام', 403)
        if not hmac.compare_digest(sig, _file_sig(relpath, exp, uid)):
            return error_response('رابط غير صالح', 403)
        # ⚠️ ده أول تسجيل فعلي لـ«مين فتح مستند إمتى» في النظام —
        # مفيش جدول لعمليات التنزيل قبل كده خالص. `uid` جاي من داخل
        # التوقيع نفسه (مش هيدر ممكن يتلغى)، فهو نفس اللي طلب الرابط
        # فعلًا من `/api/documents` أو `/api/personal-records/*`.
        #
        # ⚠️ الفعل اتسمّى `document_downloaded` و`admin_id` بيتحط
        # فيه `uid` — يعني السجل بيقول «فلان حمّل الملف ده». وده
        # **مش** اللي احنا عارفينه.
        #
        # الرابط الموقّع بيشتغل مع أي حد يوصله: لينك اتبعت في واتساب،
        # سكرين شوت، سجل متصفح على جهاز مشترك. التوقيع بيثبت إن
        # الرابط اتولّد لـ`uid` — مش إن `uid` هو اللي فتحه.
        #
        # الفرق ده مهم لأن ده سجل تدقيق: لو اتسأل عنه في تحقيق،
        # «حمّل» بتتقري كدليل، و«الرابط بتاعه» بتتقري كقرينة. الأولى
        # ممكن تودّي موظف بريء في داهية.
        #
        # الاسم بقى بيقول اللي حصل بالظبط، و`details` بتوضّح الفرق
        # لأي حد يقرا السجل بعدين.
        if uid:
            with quiet('تسجيل تنزيل مستند', level='debug'):
                db.table('admin_audit_log').insert({
                    'admin_id': uid, 'action': 'document_link_opened',
                    'target_type': 'document_file', 'target_id': None,
                    'details': {
                        'path': relpath,
                        'note': ('الرابط الموقّع اتولّد لصاحب الحساب ده. '
                                 'الرابط بيشتغل مع أي حد يوصله، فده مش '
                                 'إثبات إنه هو اللي فتحه.'),
                    },
                }).execute()

    resp = send_from_directory(_storage_path, relpath)

    low = relpath.lower()
    if low.endswith(_INLINE_SAFE):
        # الصور والـPDF تتعرض في المتصفح — ده اللي المستخدم متوقعه
        resp.headers['Content-Disposition'] = 'inline'
    else:
        # أي حاجة تانية تتحمّل: ملف HTML قديم مايتنفّذش في المتصفح
        resp.headers['Content-Disposition'] = 'attachment'

    # نوع الملف: من الامتداد أولاً، ولو مفيش امتداد نقرا أول بايتات
    # من الملف. ده ضروري للملفات اللي اترفعت قبل إصلاح الامتداد —
    # اسمها بقى زي `abc_pdf` من غير نقطة، والمتصفح مش عارف يعرضها.
    guessed = mimetypes.guess_type(relpath)[0] or _sniff_type(relpath)
    # ⚠️ `.webm` بيترجم لـ`video/webm` — والرسايل الصوتية بتتسجّل
    # webm صوت بس. المتصفح بيتعامل معاها كفيديو، وبيقرا مقدار
    # صغير ويقف. أي حاجة جوّه `chat_voice/` صوت بحكم المسار.
    if relpath.startswith('chat_voice/') and guessed and guessed.startswith('video/'):
        guessed = 'audio/' + guessed.split('/', 1)[1]
    if guessed:
        resp.headers['Content-Type'] = guessed
        if guessed.startswith('image/') or guessed == 'application/pdf':
            resp.headers['Content-Disposition'] = 'inline'

    resp.headers['X-Content-Type-Options'] = 'nosniff'
    # sandbox كان بيمنع عرض الـPDF جوه المتصفح — بنشيله ونكتفي
    # بمنع السكربتات، وده كافي للصور والـPDF
    resp.headers['Content-Security-Policy'] = "default-src 'none'; img-src 'self'; object-src 'self'"
    resp.headers['Cache-Control'] = 'private, max-age=300'
    return resp


def _is_opaque_script_error(d: dict) -> bool:
    """بلاغ «Script error.» اللي المتصفح خفى تفاصيله بالكامل.

    ⚠️ لما سكربت من **أصل تاني** يرمي استثناء، المتصفح بيخفي
    الرسالة والملف والسطر لأسباب أمنية وبيبعت `"Script error."`
    وبس. ده سلوك الويب المعياري مش عطل في المبلّغ.

    البلاغ ده **مستحيل يتصرف فيه**: مفيش ملف ولا سطر ولا أثر.
    وصل واحد منه في ٢٢ سبتمبر ٢٠٢٦ من WebView سامسونج
    (SM-S928B)، والجهاز كمّل شغل عادي بعده على طول.

    ⚠️ وليه الكتم مش تهاون: القناة دي **أهم إشارة في النظام**
    (عطل ٨ سبتمبر: ٣١٧ زرار ميت بصفر أثر في السيرفر). إنذار
    مايتصرفش فيه بيستهلك نفس الانتباه اللي المفروض يروح للعطل
    الحقيقي — والنتيجة إن الناس تكتم القناة، وساعتها العطل
    الحقيقي مايوصلش.

    الشروط **كلها** لازم تتحقق: أي معلومة واحدة (ملف أو سطر أو
    أثر) معناها إن فيه حاجة نفحصها، والإنذار بيتبعت.
    و`page-dead` مابيتكتمش مهما كان شكله — ده أخطر بلاغ عندنا.
    """
    if (d.get('kind') or '') != 'error':
        return False
    msg = str(d.get('message') or '').strip().rstrip('.').lower()
    if msg != 'script error':
        return False
    return not (str(d.get('source') or '').strip()
                or int(d.get('line') or 0)
                or str(d.get('stack') or '').strip())


@bp.route('/api/_clientlog', methods=['POST'])
def _client_error_log():
    """تسجيل أخطاء الواجهة. محدود بمعدّل بالـ IP + حجم ملف أقصى عشان محدش يملّي القرص."""
    if not _ip_rate_ok('clientlog', max_per_min=20):
        return ('', 429)
    try:
        import time as _t
        body = request.get_data(as_text=True) or ''
        # ⚠️ `/var/log/` جوّه الكونتينر بيتمسح مع كل نشر — ونشرنا ١٥ مرة
        # في يوم واحد. `/app/uploads` مربوط على القرص (`docker-compose`)
        # فالسجل بيعيش. من غير كده الأخطاء اللي بنجمّعها بتضيع قبل ما
        # حد يبصلها — نفس العطل اللي كان في تقارير الـCSP.
        _dir = os.getenv('FILE_STORAGE_PATH', '/app/uploads')
        path = os.path.join(_dir, 'clienterr.log') if os.path.isdir(_dir) \
            else '/var/log/alsaeb-clienterr.log'
        # لو الملف كبر عن 20 ميجا نفضّيه (log rotation بسيط)
        with quiet():
            if os.path.exists(path) and os.path.getsize(path) > 20 * 1024 * 1024:
                os.replace(path, path + '.1')
        # ⚠️ **مين اللي البلاغ ده بتاعه؟**
        #
        # السجل كان بيكتب الجهاز والمنصة بس. لما وصلت شكوى «الجلسة
        # بتنتهي»، لقينا ٥ فشل من iPhone 17 و٤ من SM-A055F — ومفيش
        # أي طريقة نعرف بيها دول تليفونات مين. اضطرينا نستنتج من وقت
        # الفشل مقابل آخر ظهور للموظف، وده ترجيح مش دليل.
        #
        # الاسم بيتحل من التوكن لو مبعوت. من غير توثيق؟ بيتكتب زي ما
        # هو — المسار ده لازم يفضل شغّال حتى قبل تسجيل الدخول، لأن
        # أعطال الدخول نفسها بتتبلّغ منه.
        _who = ''
        with quiet():
            _tok = request.headers.get('Authorization', '').replace('Bearer ', '')
            if _tok:
                _u = _verify_token_cached(_tok)
                if _u:
                    _e = db.table('employees').select('full_name').eq(
                        'id', _u[0]).single().execute()
                    _who = ' | ' + ((_e.data or {}).get('full_name') or _u[0])
        with open(path, 'a') as _f:
            _f.write(_t.strftime('%Y-%m-%d %H:%M:%S') + _who + ' | ' + body[:2000] + '\n')

        # ══════════════════════════════════════════════════════════
        #  إنذار: الواجهة وقعت عند موظف حقيقي
        # ══════════════════════════════════════════════════════════
        #
        #  ⚠️ دي **أهم إشارة في النظام كله**، لأنها العيلة الوحيدة
        #  اللي بتفشل من غير أي أثر في السيرفر: استثناء في المتصفح،
        #  زرار ميت، شاشة واقفة. الباك إند شايف كل الطلبات ناجحة
        #  والموظف قدامه شاشة مش شغّالة.
        #
        #  ده بالظبط عطل ٨ سبتمبر: ٣١٧ زرار ميت، صفر أثر في أي لوج
        #  سيرفر، ويوم كامل قبل ما حد ياخد باله.
        #
        #  **ومش هيبعت عمّال على بطّال:** البصمة = الرسالة من غير أي
        #  أرقام + الملف. يعني نفس العطل عند ١٥ موظف وعلى ١٠٠ ليد =
        #  رسالة واحدة. والكتم ٣٠ دقيقة لكل بصمة لوحدها، فعطل تاني
        #  مختلف بيوصل فورًا.
        with quiet('إنذار خطأ الواجهة'):
            import alerting
            _d = json.loads(body) if body.strip().startswith('{') else {}
            _msg = str(_d.get('message') or '')[:200]
            # ⚠️ **فشل تحميل ملف موجود = نت الموظف، مش عطل في النظام.**
            #
            # حصل يوم ١٠ سبتمبر ٢٠٢٦: إنذار «SCRIPT فشل تحميل
            # 05-ai-report.js». اتفحص على طول:
            #
            #   • الملف موجود وبيرجّع 200 والنسخة مطابقة
            #   • صفر طلب فاشل عليه في لوج السيرفر
            #   • الإنذار جه بعد آخر نشر بـ٣٦ دقيقة (مش وقت نشر)
            #   • خطأ واحد بس في ١٢ ساعة
            #
            # يعني الطلب **ماوصلش السيرفر أصلاً** — اتصال الموظف قطع.
            #
            # ولو سبنا ده بيبعت، القناة بتبقى ضجيج: كل موظف نته
            # بيقطع بيولّد إنذار، والواحد بيكتم القناة — فالعطل
            # الحقيقي مايوصلش. وده بالظبط اللي اتبنت القناة عشان
            # تتجنّبه.
            #
            # **بس الفحص مش إسكات:** لو الملف **مش موجود** على
            # السيرفر، ده نشر مكسور — نفس عيلة عطل ٨ سبتمبر
            # بالظبط — والإنذار بيتبعت أقوى.
            # ⚠️ الشرط بيشوف `kind` **قبل** النص.
            #
            # أول نسخة كانت بتشوف النص العربي بس (`'فشل تحميل' in _msg`).
            # وأول تجربة كشفت المشكلة: الرسالة وصلت السيرفر
            # «??? ????? SCRIPT» — الترميز اتكسر في الطريق، فالشرط
            # مامطبقش والإنذار اتبعت.
            #
            # `error-reporter.js` بيبعت `kind: 'resource'` لكل فشل
            # تحميل مورد، وده معرّف برمجي مابيتكسرش في الترميز ولا
            # بيتغيّر لو صياغة الرسالة اتعدّلت. النص فضل كخط تاني
            # للنسخ القديمة اللي لسه شغّالة في متصفحات مفتوحة.
            _skip, _extra = False, ''
            if _d.get('kind') == 'resource' or 'فشل تحميل' in _msg:
                _p = str(_d.get('source') or '')
                _rel = _p.split('/static/', 1)[-1].split('?')[0] if '/static/' in _p else ''
                # ⚠️ **ملف من سيرفر تاني (خطوط جوجل، CDN) = مش عطل عندنا.**
                # ١٦ سبتمبر: إنذار «فشل تحميل LINK css2?family=Inter…Cairo» من
                # آيفون. ده ملف خطوط جوجل؛ الصفحة بتكمل بالخط البديل. نت
                # العميل أو مانع إعلانات — مفيش حاجة نصلّحها عندنا، فبيتسجّل بس.
                # (مورد مفقود من عندنا لسه بينذر تحت — ده نشر ناقص.)
                from urllib.parse import urlparse
                _host = (urlparse(_p).hostname or '').lower()
                if _host and _host not in (request.host.split(':')[0].lower(),
                                           'al-saeb-crm.online', 'www.al-saeb-crm.online'):
                    logger.info('فشل تحميل مورد خارجي (%s) — مش إنذار%s', _host, _who)
                    _skip = True
                    _rel = ''
                if _rel:
                    _full = os.path.join(current_app.static_folder, *_rel.split('/'))
                    if os.path.isfile(_full):
                        # الملف سليم — العطل عند العميل
                        logger.info(
                            'فشل تحميل مورد موجود (%s) — اتصال المستخدم، '
                            'مش إنذار%s', _rel, _who)
                        _skip = True
                    else:
                        _extra = '  ⚠️ الملف **مش موجود على السيرفر** — نشر ناقص'

            # زواحف البحث (bingbot/Googlebot) بتفتح الصفحات ومابتشغّلش كل
            # السكربتات — فبتطلّع «$ is not defined». اتبعت إنذار «الواجهة
            # وقعت عند موظف» من bingbot يوم ١٢ سبتمبر. بيتسجّل بس.
            _ua = (str(_d.get('ua') or '') + ' ' + request.headers.get('User-Agent', '')).lower()
            if any(b in _ua for b in ('bot/', 'bot.htm', 'crawler', 'spider', 'googlebot',
                                      'bingbot', 'headlesschrome', 'lighthouse')):
                _skip = True

            # نتيجة مش سبب: ملف أساسي فشل قبلها والمتصفح عارف (error-reporter.js
            # بيعلّمها). السبب بيوصل لوحده كبلاغ `page-dead` واحد.
            if _d.get('cascade'):
                _skip = True

            # بلاغ أعمى بالكامل — المتصفح خفى كل تفاصيله (شوف
            # `_is_opaque_script_error` فوق). بيتسجّل ومابينبّهش.
            if _is_opaque_script_error(_d):
                _skip = True

            if _msg and not _skip:
                _sig = re.sub(r'\d+', 'N', _msg)[:120]
                _src = str(_d.get('source') or '').split('/')[-1][:60]
                alerting.send(
                    'الصفحة وقفت عند موظف — حدّثها مرتين ومانفعتش'
                    if _d.get('kind') == 'page-dead' else 'الواجهة وقعت عند موظف',
                    '{}  |  {}:{}  |  الصفحة: {}{}{}'.format(
                        _msg, _src, _d.get('line') or '?',
                        str(_d.get('page') or '?')[:60], _who, _extra),
                    key='clienterr:' + _sig + _src)
    except Exception:
        logger.debug('عطل مكتوم في app.py:8845', exc_info=True)
    return ('', 204)
