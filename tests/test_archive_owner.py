"""
الأرشيف: اسم صاحب الملف — من غير كسر حاجز الخصوصية.

**السياق:**
الملفات كلها أصلاً في جدول واحد ومسار واحد وصفحة واحدة. اللي كان
ناقص إن الكرت بيقول «👤 موظف» وبس، فمكتبة فيها ٥٠٠ ملف مالهاش
لازمة — مش عارف الملف بتاع مين.

⚠️ **وفيه حاجز مقصود لازم يفضل:** المستندات الشخصية (جواز، هوية،
إقامة، شهادة راتب، عقد) **مابتظهرش** في الأرشيف العام — حتى للأدمن.
السبب مكتوب في `app.py`: المكتبة بتتفتح في اجتماعات وعلى شاشة
مشاركة، وجواز موظف مالوش لازمة يبان هناك.

الاختبارات دي بتثبّت الاتنين: الاسم بيظهر، والحاجز مااتكسرش.
"""

import ast
from tests._server_src import server_src  # noqa: E402


def _app_src():
    return server_src()


def _fn(name, src=None):
    for node in ast.walk(ast.parse(src or _app_src())):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.unparse(node)
    return None


def test_owner_name_is_resolved():
    """الكرت لازم يعرف الملف بتاع مين، مش نوعه بس."""
    body = _fn('list_documents')
    assert body and '_owner_name' in body


def test_owner_lookup_runs_after_the_privacy_filters():
    """
    ⚠️ **أخطر حاجة في الملف ده.**

    لو الأسماء اتجابت **قبل** الفلاتر، كنا هنستعلم عن أصحاب ملفات
    المستخدم أصلاً مش مفروض يشوفها — والأسماء ممكن تتسرّب في الرد.
    """
    body = _fn('list_documents')
    assert body.index('_PERSONAL_DOC_CATS') < body.index('_owner_name('), \
        'جلب الأسماء بقى قبل فلاتر الخصوصية'


def test_personal_docs_still_hidden_from_the_general_archive():
    """
    الحاجز نفسه. لو الاختبار ده وقع، جوازات وهويات الفريق بقت
    بتظهر في صفحة بتتفتح على شاشة مشاركة.
    """
    body = _fn('list_documents')
    assert '_PERSONAL_DOC_CATS' in body
    assert "if not (eid and et in ('employee', 'lead')):" in body, \
        'شرط إخفاء المستندات الشخصية من القائمة العامة اتشال'


def test_owner_lookup_failure_does_not_break_the_page():
    """
    الاسم تحسين عرض، مش شرط للوصول للملف. لو استعلام الأسماء وقع،
    الملفات لازم ترجع من غير اسم بدل ما الصفحة كلها تقع.
    """
    body = _fn('_owner_name')
    assert body
    assert 'except Exception' in body and 'logger.warning' in body
    assert 'raise' not in body


def test_owner_is_the_subject_not_the_uploader():
    """
    ⚠️ `employees(full_name)` اللي في الـselect ده اسم **اللي رفع**
    الملف مش صاحبه. الأدمن بيرفع مستندات لموظفين — فالكرت كان
    هيقول اسم الأدمن على ملف بتاع حد تاني.
    """
    body = _fn('_owner_name')
    assert "'entity_id'" in body and "'entity_type'" in body
    assert 'uploaded_by' not in body, 'الاسم اتاخد من اللي رفع مش من صاحب الملف'


def test_search_filters_locally_not_per_keystroke(admin_ui_src):
    """
    البحث بينده الخادم مع كل حرف = طلب لكل ضغطة زرار على مكتبة
    ممكن توصل لآلاف الملفات.

    ⚠️ الفحص كان على نص السمة `oninput="renderArchive()"`. السمة بقت
    `data-h-input="N"` والنداء في جدول الدوال بعد تحويل المعالجات
    للـCSP. الضمانة الحقيقية مش شكل السمة — إن البحث بينده **رسم
    محلي** (`renderArchive`) مش طلب للخادم.
    """
    html = admin_ui_src()
    assert 'renderArchive()' in html, 'البحث مابقاش بينده الرسم المحلي'
    assert '_archiveDocs' in html, 'الكاش المحلي للمستندات اتشال'


def test_archive_links_to_the_protected_file(admin_ui_src):
    """
    الحاجز بيخفي المستندات الشخصية، فلازم يبقى فيه طريق واضح
    لملف الموظف الكامل — الإخفاء من غير طريق بديل بيبقى ضياع.

    ⚠️ النداء بقى في `handlers-generated.js` مش في الوسم: الـ٣١٤
    معالج `onclick` اتنقلوا لتفويض أحداث عشان الـCSP.
    """
    html = admin_ui_src()
    assert "openPR('employee'" in html


def test_employee_filter_label_is_honest():
    """
    كان مكتوب «صور موظفين» والفلتر بيجيب كل مستنداتهم مش الصور بس.
    """
    html = open('templates/admin.html', encoding='utf-8').read()
    assert '<option value="employee">ملفات الموظفين</option>' in html


def test_lead_pool_is_untouched(admin_ui_src):
    """
    «أرشيف الليدز» حاجة تانية خالص (بنك ليدز مشترك) وطُلب صراحةً
    إنها تفضل زي ما هي.
    """
    html = admin_ui_src()
    assert 'أرشيف الليدز' in html
    assert "{ v:'lead-pool'," in html
