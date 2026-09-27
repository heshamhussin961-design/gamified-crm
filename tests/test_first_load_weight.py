"""
وزن أول تحميل لصفحة `/admin`.

المشكلة اللي بتحلها
───────────────────
الصفحة كانت بتحمّل ١.٨٠ ميجا (٣٣ ملف جافاسكربت) قبل أول رسمة، وكل
مستخدم بياخد الحِمل كله مهما كان دوره أو لغته.

أكبر كتلة قابلة للتوفير كانت **قواميس الترجمة**: ٣١٢ كيلوبايت
بتتنقل وتتحلّل في كل فتحة صفحة، واستخدامها الوحيد هو الترجمة
للإنجليزي — والفريق كله شغّال عربي (`getLang()` افتراضيها 'ar').

التأجيل آمن هنا تحديدًا لأن `toggleLang` بيعمل `location.reload()`
بعد ما يكتب اللغة، فمفيش أي حالة يكون فيها المستخدم إنجليزي
والقواميس ناقصة.

⚠️ الاختبارات دي **سقّاطة**: الرقم مسموح ينزل مش يزيد. من غير حد
أعلى، أي حد بيضيف ملف جديد بيزوّد الوزن من غير ما ياخد باله، والصفحة
بترجع تتقل بالتدريج زي ما حصل قبل كده.
"""
import io
import os
import re

import pytest

TEMPLATE = os.path.join('templates', 'admin.html')

# الخط الأعلى. لو نزّلت الوزن، نزّل الرقم معاه.
#
# ٢١ سبتمبر ٢٠٢٦: اترفع من ١٦٥٠ لـ١٦٦٠ عشان `polish-v2.css`
# (٧ك) — طبقة الأرضيات الوصولية: حد أدنى لحجم الخط والتباين
# وهدف اللمس، وفصل الأزرق بين «لون نص» و«لون خلفية».
#
# الزيادة مقصودة: ٧ كيلو مقابل صفر عنصر تحت معيار التباين وصفر
# نص تحت 12px (كانوا ٣٨ و٤١). ولو اتشالت، العيوب بترجع كلها.
#
# ٢٢ سبتمبر ٢٠٢٦: اترفع من ١٦٦٠ لـ١٦٦٢ عشان ميزتين (~١.٧ك):
#
#   • ترتيب جدول الليدز بالضغط على رأس العمود. الجدول فيه عمودين
#     تاريخ ومستحيل يترتبوا مع بعض، فمن غير الترتيب عمود التوزيع
#     بيبان مبعثر دايمًا.
#   • العلامة المائية (اسم وإيميل اللي فاتح، باهتة فوق الشاشة).
#     مفيش متصفح بيكتشف لقطة الشاشة، فاللي ينفع إن أي صورة تتسرّب
#     يبقى عليها اسم صاحبها.
#
# ⚠️ ملحوظة على القياس: أول محاولة قالت إن التكلفة ٤.٦ك، وطلع
# إن أغلبها **CRLF** — سكربت بايثون كتب الملف بنهايات ويندوز
# فكل سطر كسب بايت (٤,٣١٨ سطر = ٤,٣١٨ بايت). بعد الرجوع لـLF
# التكلفة الحقيقية طلعت ١.٧ك.
#
# الدرس: أي أداة بتكتب ملف في المشروع لازم تحافظ على LF، وإلا
# الحارس ده بيتهم الميزة بتكلفة مش بتاعتها.
#
# ٢٣ سبتمبر ٢٠٢٦: اترفع من ١٦٦٢ لـ١٦٦٦.
#
# القياس بالبايت (مقارنة بـ1ce7df0):
#   • 04-workflow-approvals.js  +1,175  شاشة الإعلانات: علامة
#     «مؤرشفة» + عدّاد الحملات + شرح ليه الحملات كانت بتختفي.
#   •            05-ai-report.js  +899  زرار «محادثة جديدة» في
#     شاشة الوكيل + سبب تلوّث الذاكرة.
#   • 06-accounts-integrations.js +667  شرح عطل نداء النص كدالة
#     (الكود نفسه اتقصّر، الشرح هو اللي زوّد).
#   •              admin.html     +277  وسم الزرار.
#   ───────────────────────────────────────────
#                              ٣,٠١٨ بايت = ٢.٩٥ ك
#
# ⚠️ وفيه ٠.٣ ك مش بتاعتي: الكوميتات اللي اتسحبت من origin (لحد
# 1ce7df0) لوحدها بتوصل ١٦٦٢.٣١ — يعني الخط كان متخطّي قبل ما
# أضيف حاجة. الرقم الجديد بيستوعب الاتنين.
#
# الزيادة كلها تقريبًا **تعليقات** بتوثّق أعطال حقيقية اتصلحت،
# وده أسلوب المشروع المقصود. لو حد حب يرجّع الرقم، التأجيل أولى
# من مسح الشرح.
# ١٦٦٦ ← ١٦٧٠ (٢٧ سبتمبر ٢٠٢٦): /admin بقت احتياطي (/admin?old=1) — الأساسية /app ووزنها ~٢٨٥ ك مضغوط.
MAX_FIRST_LOAD_KB = 1670
MAX_JS_FILES = 32

# القواميس اللي **مايصحّش** ترجع لوسوم ثابتة في الصفحة
LAZY_DICTS = [
    'i18n-dict.js', 'i18n-dict-extra.js', 'i18n-dict-ui.js',
    'i18n-dict-full.js', 'i18n-dict-pages.js', 'i18n-dict-server.js',
    'i18n_extra.js',
]


def _assets():
    with open(TEMPLATE, encoding='utf-8') as fh:
        html = fh.read()
    js = re.findall(r"src=\"\{\{ asset\('(/static/[^']+)'\) \}\}\"", html)
    css = re.findall(r"href=\"\{\{ asset\('(/static/[^']+\.css)'\) \}\}\"", html)
    return html, set(js), set(css)


def _size(paths):
    total = 0
    for p in paths:
        local = '.' + p
        if os.path.exists(local):
            total += os.path.getsize(local)
    return total


# ═══════════ السقّاطة ═══════════

def test_first_load_stays_under_the_line():
    html, js, css = _assets()
    total = _size(js) + _size(css) + os.path.getsize(TEMPLATE)
    kb = total / 1024
    assert kb <= MAX_FIRST_LOAD_KB, (
        'وزن أول تحميل بقى %.0f ك — الخط %d ك. '
        'لو الزيادة مقصودة، أجّل حاجة تانية أو ارفع الخط بوعي.'
        % (kb, MAX_FIRST_LOAD_KB))


def test_script_count_stays_under_the_line():
    _html, js, _css = _assets()
    assert len(js) <= MAX_JS_FILES, (
        'عدد ملفات الجافاسكربت بقى %d — الخط %d' % (len(js), MAX_JS_FILES))


# ═══════════ القواميس فضلت مؤجّلة ═══════════

@pytest.mark.parametrize('dict_file', LAZY_DICTS)
def test_dictionary_is_not_loaded_upfront(dict_file):
    """
    ⚠️ الرجوع لوسم ثابت هنا بيرجّع ٣١٢ ك على كل مستخدم في كل فتحة.
    التحميل مكانه `static/js/i18n-dicts-loader.js` — ولغة إنجليزي بس.
    """
    html, _js, _css = _assets()
    assert not re.search(
        r"<script[^>]+asset\('/static/(?:js/)?%s'\)" % re.escape(dict_file),
        html), '%s رجع يتحمّل مع كل فتحة صفحة' % dict_file


def test_loader_is_present_and_gated_on_language():
    html, _js, _css = _assets()
    assert 'i18n-dicts-loader.js' in html

    with open(os.path.join('static', 'js', 'i18n-dicts-loader.js'),
                 encoding='utf-8') as fh:
        src = fh.read()
    assert "alsaeb_lang" in src and "'en'" in src, \
        'المحمّل مش بيفحص اللغة — يبقى بيحمّل للكل زي الأول'
    for d in LAZY_DICTS:
        assert d in src, '%s مش في قايمة المحمّل — مش هيتحمّل للإنجليزي' % d


# ═══════════ الإنجليزي لسه شغّال ═══════════

def test_engine_can_reread_the_dictionary_after_it_arrives():
    """
    ⚠️ `DICT` بيتقرا مرة واحدة وقت تحميل المحرّك. القواميس بقت بتوصل
    **بعده**، فمن غير إعادة قراءة، الترجمة بتفضل شغّالة بالقواعد بس
    والقاموس كله يروح — من غير أي خطأ يبان.
    """
    with open(os.path.join('static', 'js', 'i18n.js'), encoding='utf-8') as fh:
        assert '__i18nRefresh' in fh.read()


def test_legacy_engine_cache_is_invalidated():
    """
    المحرّك القديم بيكاشش خريطة عربي→إنجليزي. لو اتبنت قبل وصول
    القاموس بتتكاشش ناقصة وتفضل كده طول الجلسة.
    """
    with open(os.path.join('static', 'i18n.js'), encoding='utf-8') as fh:
        assert '__i18nExtraArrived' in fh.read()


def test_loader_calls_both_hooks():
    with open(os.path.join('static', 'js', 'i18n-dicts-loader.js'),
                 encoding='utf-8') as fh:
        src = fh.read()
    assert '__i18nRefresh' in src
    assert '__i18nExtraArrived' in src
