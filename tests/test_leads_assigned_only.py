"""
شاشة الليدز للأدمن: المسحوب بس.

**المشكلة:** ٩,٦٣٣ ليد، منهم ٨,٩٣٣ لسه في الأرشيف ملهمش صاحب.
القايمة كانت بتعرض الاتنين مع بعض، فشغل الفريق الفعلي (٦٥٠ ليد)
كان بيغرق في كومة محدش شغّال عليها.

الليدز مش بتتشال — مكانها تبويب «المخزن» وصفحة أرشيف الليدز،
والعدد ظاهر هناك بالخط العريض.
"""

import ast
from tests._server_src import server_src  # noqa: E402


def _get_leads():
    src = server_src()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef) and node.name == 'get_leads':
            return ast.unparse(node)
    return None


def _code_only(body):
    """بدون التعليقات — التعليق بيشرح الإصلاح وبيذكر نفس الأسماء."""
    return '\n'.join(ln for ln in body.splitlines() if not ln.lstrip().startswith('#'))


def test_admin_sees_assigned_only_by_default():
    body = _code_only(_get_leads())
    assert "not_.is_('assigned_to', 'null')" in body, \
        'الأدمن لسه بيشوف اللي في الأرشيف في القايمة'


def test_the_filter_is_not_stuck_inside_the_tab_chain():
    """
    ⚠️ لو الفلتر اتحط كـ`elif` في سلسلة التبويبات، تبويبات «نشط»
    و«صفقات» بتفضل بتعرض غير المسحوب — وهما أكتر تبويبين بيتفتحوا.
    الفلتر لازم يكون `if` مستقل.
    """
    # ⚠️ الفحص بالـAST مش بالنص. جرّبت الاتنين بالنص وفشلوا لسببين
    # مختلفين (`ast.unparse` بتشيل الأقواس، وسطر `elif group == 'pool'
    # and is_admin` فيه نفس الكلمات) — والمقارنة النصّية بتقيس تنسيق
    # مش سلوك.
    #
    # في شجرة بايثون، `elif` بيتخزّن كـ`If` **جوه `orelse`** بتاع
    # اللي قبله. فلو الشرط لقيناه بند مستقل في جسم الدالة، يبقى `if`
    # حقيقي — وده بالظبط اللي عايزين نتأكد منه.
    tree = ast.parse(server_src())
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == 'get_leads')

    def _standalone(stmts):
        for st in stmts:
            if isinstance(st, ast.If) and "not_.is_('assigned_to', 'null')" in ast.unparse(st.body):
                return True
            if isinstance(st, (ast.Try, ast.If, ast.For, ast.While)) and _standalone(st.body):
                return True
        return False

    assert _standalone(fn.body), \
        'الفلتر مش شرط مستقل — لو جوه سلسلة elif، تبويبات نشط وصفقات مش هتتفلتر'


def test_search_still_reaches_the_archive():
    """
    ⚠️ العميل بيتصل، الأدمن بيدوّر على رقمه، والليد في الأرشيف.

    `leads.phone_clean` **مالهوش قيد UNIQUE** و`create_lead` مافيهوش
    فحص تكرار — فبحث بيقول «مفيش» معناه إن اللي بيدوّر بيضيف الرقم
    تاني، ويبقى في نسختين لنفس العميل كل واحدة عند مندوب مختلف.

    الفرق بين «مفيش» و«مش شايف» هنا بيتحوّل لبيانات مكسورة.
    """
    body = _code_only(_get_leads())
    i = body.index("not_.is_('assigned_to', 'null')")
    guard = body[max(0, i - 400):i]
    assert 'search' in guard, 'البحث بقى بيتفلتر — العميل الموجود هيتقال عنه مش موجود'
    assert "'phone'" in guard and "'name'" in guard, \
        'البحث بالتليفون أو بالاسم لسه بيتفلتر'


def test_the_pool_tab_still_shows_the_archive():
    """التبويب ده هو مكان الـ٨,٩٣٣ — لو اتفلتر كمان، بقوا مش موصولين."""
    body = _code_only(_get_leads())
    assert "group == 'pool'" in body and "is_('assigned_to', 'null')" in body


def test_employees_are_untouched():
    """
    الموظف شايف بتوعه بس من قبل التغيير ده — والفلتر الجديد لازم
    مايلمسش المسار بتاعه، وإلا بيتفلتر مرتين من غير داعي.
    """
    body = _code_only(_get_leads())
    assert "if not is_admin:\n        query = query.eq('assigned_to', request.user_id)" in body \
        or "query.eq('assigned_to', request.user_id)" in body
