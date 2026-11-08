"""
اختبارات الدورين الجداد (محاسب / تيلي سيلز) + التارجت الشهري.

الملف ده بيقفل ٣ حاجات ممكن تتكسر في صمت:

  ١. **تصعيد الصلاحية** — المسار بقى مفتوح للمدير كمان، فلازم
     يبقى فيه إثبات إن المدير مايقدرش يعمل نفسه أدمن.
  ٢. **قفل الصفقة** — الفرق الوحيد بين التيلي سيلز والمندوب.
     لو الاستثناء ده اتشال، مافيش حاجة تانية بتفرّق بينهم.
  ٣. **عدّ الميتنجز** — من سجل الأفعال مش من حالة الليد.
"""

import core
from tests._server_src import server_fn  # noqa: E402


# ═══════════════════════════════════════════════════════════════
#  مين يمنح مين
# ═══════════════════════════════════════════════════════════════

def test_manager_cannot_grant_admin_or_owner():
    """
    ⚠️ أهم اختبار في الملف.

    تعديل الموظف بقى مفتوح للمدير (حسين طلب إن المدير يتحكّم في
    الفريق). من غير `ROLE_GRANTS` أول نتيجة إن أي مدير يعمل نفسه
    أدمن — تصعيد صلاحية كامل بطلب واحد.
    """
    can = core.ROLE_GRANTS['manager']
    assert 'admin' not in can, 'المدير يقدر يعمل أدمن — تصعيد صلاحية'
    assert 'owner' not in can, 'المدير يقدر يعمل owner — تصعيد صلاحية'
    assert 'manager' not in can, 'المدير يقدر يعمل مديرين — توسّع أفقي'
    assert {'sales_agent', 'telesales', 'accountant'} <= can


def test_admin_cannot_grant_owner():
    """`owner` أعلى صلاحية — الأدمن مايوصّلش حد لها."""
    assert 'owner' not in core.ROLE_GRANTS['admin']
    assert 'owner' in core.ROLE_GRANTS['owner']


def test_every_grantable_role_is_a_valid_role():
    """
    لو دور اتشال من `VALID_ROLES` وفضل في `ROLE_GRANTS`، الحفظ
    بيرفضه بـ«دور غير صالح» والمستخدم يفضل يحاول من غير ما يفهم.
    """
    for granter, roles in core.ROLE_GRANTS.items():
        assert granter in core.VALID_ROLES, granter
        for r in roles:
            assert r in core.VALID_ROLES, f'{granter} بيمنح دور مش صالح: {r}'


# ═══════════════════════════════════════════════════════════════
#  التيلي سيلز
# ═══════════════════════════════════════════════════════════════

def test_telesales_inherits_sales_agent():
    """
    كلمة `sales_agent` مكتوبة في عشرات الفحوصات. الوراثة هي اللي
    بتخلّي التيلي سيلز يعدّي منها كلها من غير ما نعدّلها واحدة
    واحدة — وكل واحدة تتنسى بتبقى باب مقفول في وشه بلا سبب ظاهر.
    """
    assert 'sales_agent' in core.ROLE_ALIASES.get('telesales', set())


def test_telesales_is_counted_as_a_selling_role():
    """بيشتغل على الليدز — يعني بياخد توزيع وبيتحسب في التقارير."""
    assert 'telesales' in core.SELLING_ROLES
    assert 'sales_agent' in core.SELLING_ROLES
    assert 'accountant' not in core.SELLING_ROLES, (
        'المحاسب مش بيشتغل على الليدز رغم إنه بيشوفها')


def test_closing_a_deal_is_blocked_for_telesales_in_source():
    """
    المنع لازم يبقى عند **نقطة القفل نفسها** مش عند بوابة الشاشة،
    عشان أي طريق تاني يوصل لـ`closed_won` يعدّي منه برضه.
    """
    import inspect

    import app
    src = server_fn('update_lead_status')
    assert "'telesales'" in src and 'closed_won' in src, (
        'مفيش أي منع لقفل الصفقة في مسار تغيير الحالة')


# ═══════════════════════════════════════════════════════════════
#  التارجت
# ═══════════════════════════════════════════════════════════════

def test_the_four_metrics_hussein_asked_for_exist():
    """النصوص دي متفق عليها — أي تغيير فيها قرار مش أثر جانبي."""
    import app
    assert set(app.TARGET_METRICS) == {
        'meetings', 'deals', 'calls', 'commission'}


def test_meetings_are_counted_from_the_action_log(monkeypatch):
    """
    ⚠️ الميتنجز بتتعدّ من `actions_log` مش من حالة الليد.

    حالة الليد بتقول «فيه ميتنج **دلوقتي**». لو العميل اتحرّك
    لـ`negotiation`، الحالة بتتغيّر والميتنج بيختفي — يعني المندوب
    الشاطر اللي بيحرّك عملاءه يبان أقل من اللي واقف مكانه.
    """
    import app

    class _Q:
        def __init__(self, name):
            self.name = name

        def select(self, *_a, **_k):
            return self

        def in_(self, *_a, **_k):
            return self

        def eq(self, *_a, **_k):
            return self

        def gte(self, *_a, **_k):
            return self

        def lt(self, *_a, **_k):
            return self

        def limit(self, *_a, **_k):
            return self

        def execute(self):
            import types
            if self.name == 'actions_log':
                data = [
                    {'employee_id': 'e1', 'action': 'meeting_booked'},
                    {'employee_id': 'e1', 'action': 'meeting_booked'},
                    {'employee_id': 'e1', 'action': 'call_made'},
                    {'employee_id': 'e1', 'action': 'note_added'},
                ]
            else:
                data = []
            return types.SimpleNamespace(data=data, count=len(data))

    class _DB:
        def table(self, name):
            return _Q(name)

    monkeypatch.setattr(app, 'db', _DB())
    got = app._achieved_this_month(['e1'])['e1']
    assert got['meetings'] == 2, 'الميتنجز ماتعدّتش من سجل الأفعال'
    assert got['calls'] == 1
    assert got['deals'] == 0, 'مفيش صفقات — الملاحظة مش صفقة'


def test_deal_count_takes_the_larger_of_the_two_sources(monkeypatch):
    """
    `deal_closed` مش دايماً بيتكتب في `actions_log` (الاستيراد
    والتحويلات القديمة). بناخد الأكبر — عدّ ناقص في التارجت أسوأ
    من تكرار.
    """
    import app

    class _Q:
        def __init__(self, name):
            self.name = name

        def select(self, *_a, **_k):
            return self

        def in_(self, *_a, **_k):
            return self

        def eq(self, *_a, **_k):
            return self

        def gte(self, *_a, **_k):
            return self

        def lt(self, *_a, **_k):
            return self

        def limit(self, *_a, **_k):
            return self

        def execute(self):
            import types
            if self.name == 'actions_log':
                data = [{'employee_id': 'e1', 'action': 'deal_closed'}]
            elif self.name == 'leads':
                data = [{'assigned_to': 'e1'}] * 3
            else:
                data = []
            return types.SimpleNamespace(data=data, count=len(data))

    class _DB:
        def table(self, name):
            return _Q(name)

    monkeypatch.setattr(app, 'db', _DB())
    assert app._achieved_this_month(['e1'])['e1']['deals'] == 3


def test_month_bounds_wrap_december_correctly():
    """ديسمبر بيلف على يناير السنة اللي بعدها — مش الشهر ١٣."""
    from datetime import datetime

    import app
    start, nxt = app._month_bounds(datetime(2026, 12, 20, 15, 30))
    assert (start.year, start.month, start.day) == (2026, 12, 1)
    assert (nxt.year, nxt.month, nxt.day) == (2027, 1, 1)


def test_create_and_update_use_the_same_role_table():
    """
    ⚠️ القايمة كانت مكتوبة بالنص في `create_employee` ومنفصلة عن
    اللي في `update_employee`. أول ما اتزادوا دورين، التعديل قبلهم
    والإنشاء رفضهم — والفرق مابانش غير لما حد حاول ينشئ محاسب.

    قايمتين لنفس القاعدة معناها إن وحدة تتحدّث والتانية تفضل ورا.
    """
    import inspect

    import app
    assert 'create_employee_record' in inspect.getsource(app.create_employee)
    for fn in (app.create_employee_record, app.update_employee):
        src = inspect.getsource(fn)
        assert 'ROLE_GRANTS' in src, f'{fn.__name__} مش بيستخدم جدول المنح'
        assert 'VALID_ROLES' in src, f'{fn.__name__} مش بيستخدم قايمة الأدوار'


def test_every_role_has_a_default_title():
    """«موظف مبيعات» كمسمى لمحاسب غلط وبيظهر في كارت الفريق."""
    import inspect

    import app
    src = server_fn('create_employee_record')
    for role in core.VALID_ROLES:
        assert f"'{role}'" in src, f'مفيش مسمى افتراضي للدور {role}'


def test_action_query_filters_by_type_not_in_python():
    """
    ⚠️ الاستعلام كان بيسحب **كل** أفعال الشهر ويرمي أغلبها.

    السيستم معمول لـ١٠٠–١٠٠٠ ليد في اليوم؛ فريق شغّال بيعدّي
    ٢٠,٠٠٠ فعل في الشهر بسهولة (ملاحظات + تغيير حالة + بصمات).
    ولو عدّى السقف، الصفوف الزيادة بتتقص **في صمت** والتارجت
    يقول «٣ ميتنجز» والحقيقة ١٢.
    """
    import inspect

    import app
    src = server_fn('_achieved_this_month')
    assert "in_('action'" in src, (
        'الفلترة على نوع الفعل مش في الاستعلام — بيسحب الكل ويرمي')
    assert 'ACT_LIMIT' in src and 'وصل السقف' in src, (
        'مفيش إنذار لو الصفوف اتقصّت — الرقم هيكدب في صمت')
