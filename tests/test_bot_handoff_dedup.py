"""
العميل الواحد لمندوب واحد — والتحويل مايتكررش.

⚠️ العطل اللي بتحرسه الاختبارات دي
──────────────────────────────────
اتقاس على الإنتاج يوم ١٠ سبتمبر ٢٠٢٦، من بيانات حقيقية:

    عميل واحد اتحوّل **٢٦ مرة لـ٩ موظفين مختلفين**
    ٥ عملاء اتحوّلوا أكتر من مرة · ٤ منهم لموظفين مختلفين

السبب: بعد التحويل الحالة بتفضل `active` عن قصد (عشان البوت يفضل
شغّال)، فحارس `state == 'handed_off'` مابيشتغلش في مسار المبيعات.
وشبكة الأمان شرطها `_turns >= 4` — يعني بتتحقق على **كل رسالة**
بعد الرابعة، و`_pick_available_sales_agent` بيدوّر فبيطلع حد تاني.

النتيجة عند الفريق: ٩ ناس بياخدوا إشعار بنفس العميل، وكل واحد
فاكر إن التاني ماسكه — فمحدش بيتابعه.

⚠️ الميل مقصود: لو التاريخ مش مقروء، بنسمح بالتحويل. عميل اتحوّل
مرتين إزعاج، وعميل مااتحوّلش خالص **صفقة ضايعة**.
"""
from datetime import datetime, timedelta, timezone

import bot_agents


def _conv(agent='E1', hours_ago=1.0):
    when = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return {'handed_off_to': agent, 'handed_off_at': when.isoformat()}


def test_recent_handoff_is_cooling():
    """⚠️ جوهر الحكاية: عميل اتحوّل من ساعة مايتحوّلش تاني."""
    assert bot_agents._handoff_is_cooling(_conv(hours_ago=1)) is True


def test_old_handoff_is_not_cooling():
    """بعد المهلة، تحويل تاني مسموح — يمكن مندوبه ماردّش عليه."""
    hours = bot_agents._HANDOFF_COOLDOWN_HOURS + 1
    assert bot_agents._handoff_is_cooling(_conv(hours_ago=hours)) is False


def test_never_handed_off_is_not_cooling():
    assert bot_agents._handoff_is_cooling({}) is False
    assert bot_agents._handoff_is_cooling({'handed_off_to': None}) is False


def test_missing_timestamp_allows_handoff():
    """⚠️ من غير تاريخ، بنسمح — الميل ناحية إن العميل يوصل لحد."""
    assert bot_agents._handoff_is_cooling({'handed_off_to': 'E1'}) is False


def test_unreadable_timestamp_allows_handoff():
    """
    ⚠️ تاريخ بايظ **مايمنعش** التحويل.

    لو منعنا، عطل في التنسيق بيوقّف وصول العملاء للمناديب كلهم —
    وده أوحش بكتير من إشعار مكرر.
    """
    assert bot_agents._handoff_is_cooling(
        {'handed_off_to': 'E1', 'handed_off_at': 'مش تاريخ'}) is False


def test_handoff_reuses_the_same_agent():
    """
    ⚠️ اللزوجة مكتوبة في الكود: `_prev_agent or _pick_...`.

    من غيرها، كل تحويل بيرمي العميل لمندوب جديد — وده اللي عمل
    الـ٩ موظفين لعميل واحد.
    """
    with open('bot_agents.py', encoding='utf-8') as fh:
        src = fh.read()
    # ⚠️ الحد على مسار المبيعات تحديدًا. الملف فيه `handoff_to = None`
    # في أماكن تانية، وريجيكس فضفاض بيمسكها ويقع على كود سليم.
    assert 'handoff_to = _prev_agent or _pick_available_sales_agent' in src, \
        'التحويل مش بيثبّت على نفس المندوب — العميل هيتوزّع على الفريق كله'


# ═══════════════════════════════════════════════════════════════
#  الهوية: الاعتراف من أول مرة
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ الشكل القديم كان بيراوغ في أول سؤال ويعترف لو العميل لحّ.
#  اتجرّب على محادثة حقيقية (١٠ سبتمبر ٢٠٢٦): «انت بوت؟» ردّ
#  «أنا يوسف من فريق الصائب…» — رد بيوحي إنه بني آدم.
#
#  ده مش أسلوب مبيعات، ده مراوغة: مسؤولية قانونية في محادثة
#  تجارية بتتسجّل، وخسارة تجارية كمان — اللي بيشك وبيتراوغ عليه
#  بيبطّل يرد.

import pytest


@pytest.mark.parametrize('q', [
    'انت بوت؟',
    'انت انسان صح؟',
    'انت شخص حقيقي؟',
    'هو ده رد اوتوماتيك؟',
    'بتكلمني روبوت؟',
    'are you human?',
    'is this a bot?',
])
def test_identity_questions_are_detected(q):
    """⚠️ القايمة كانت ماسكة النفي وسايبة الإثبات — وده أشهر."""
    assert bot_agents._is_ai_challenge(q), \
        'سؤال هوية مباشر مش متمسك — هيروح للموديل ويرد بأي حاجة'


def test_first_identity_answer_is_honest():
    """الاعتراف مايستناش لحد ما العميل يعيد السؤال."""
    with open('bot_agents.py', encoding='utf-8') as fh:
        src = fh.read()
    assert 'denial = _honest_identity_reply(bot_name, lang)' in src, \
        'أول سؤال عن الهوية لسه بيتراوغ فيه'


def test_honest_reply_says_it_is_automated():
    r = bot_agents._honest_identity_reply('يوسف')
    assert 'آلي' in r, 'الرد مش بيعترف إنه مساعد آلي'
    assert 'يوسف' in r


# ═══════════════════════════════════════════════════════════════
#  الشكوى لازم يبقى لها صاحب
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ فرع الشكاوى كان بيرجّع `handoff_to: None` و`notify` من غير
#  `employee_id`. فالبوت بيقول للعميل الزعلان «كلّمت الإدارة
#  والمسؤولين حالاً» — ومحدش بيتبلّغ خالص.
#
#  ده مش عطل تقني بس: ده وعد بيتقال للعميل ومش بيتنفّذ.
#  اتقاس على الإنتاج: ٣ تحويلات بموظف فاضي من ٤٤.

def test_complaint_branch_assigns_someone():
    with open('bot_agents.py', encoding='utf-8') as fh:
        src = fh.read()
    assert "'handoff_to': _escalate_to" in src, \
        'الشكوى لسه بترجع من غير موظف — العميل هيستنى رد مش جاي'
    assert "'employee_id': _escalate_to" in src, \
        'الإشعار من غير موظف — مش هيوصل لحد'


def test_escalation_goes_up_not_down(fake_supabase):
    """
    ⚠️ الترتيب مقصود: مدير → أدمن → مالك.

    الشكوى مسؤولية إدارية. لو مفيش مدير بتطلع لفوق — مابتنزلش
    لمندوب مبيعات، لأن المندوب غالبًا هو سبب الشكوى.
    """
    import inspect
    src = inspect.getsource(bot_agents._pick_escalation_target)
    assert "('manager', 'admin', 'owner')" in src
    assert 'sales_agent' not in src


def test_no_target_is_logged_not_swallowed(fake_supabase, caplog):
    """لو مفيش حد ياخد الشكوى، ده لازم يتقال — مش يعدّي في صمت."""
    fake_supabase.set_table_default('employees', [])
    with caplog.at_level('ERROR'):
        assert bot_agents._pick_escalation_target(fake_supabase) is None
    assert any('الشكوى' in r.message for r in caplog.records), \
        'مفيش صاحب للشكوى ومحدش اتسجّل'


# ═══════════════════════════════════════════════════════════════
#  القفل بيوحّد المبيعات — مش بيلغي التوظيف
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ `BOT_SINGLE=yusuf` متظبط على الإنتاج، وكان بيخلّي التوجيه
#  يرجّع `None` دايمًا — يعني سارة مستحيل يتوصلها وفرع التوظيف
#  كله كود ميت.
#
#  المقاس يوم ١٠ سبتمبر ٢٠٢٦: **صفر طلب توظيف** في
#  `job_applications` من يوم ما اتعمل الجدول.
#
#  واللي كان بيحصل أوحش من «مش شغّال»: المتقدّم للوظيفة بيتعمله
#  **ليد** وبيتحوّل لمندوب مبيعات.

def test_job_request_is_not_treated_as_a_property_lead():
    """
    ⚠️ القفل **مايتفتحش** — القرار ده متحرس في
    `tests/test_single_bot.py` وله سبب: كل تحويل بين شخصية وشخصية
    نقطة ممكن يقع فيها الكلام.

    اللي اتصلّح هو النتيجة الجانبية: طلب الوظيفة كان بيكمل في
    مسار المبيعات، فالمتقدّم بيتعملّه **ليد** وبيتحوّل لمندوب.
    دلوقتي بيتسجّل في `job_applications` وبيروح للإدارة، ويوسف
    يفضل هو الصوت.
    """
    with open('bot_agents.py', encoding='utf-8') as fh:
        src = fh.read()
    assert '_create_job_application(supabase, whatsapp_number,' in src
    assert '_locked_bot() and (_job_msg or _is_hr_convo)' in src, \
        'طلب الوظيفة لسه بيكمل في مسار المبيعات'
    # ⚠️ الوسم لازم يبقى على **المحادثة** مش على الرسالة. أول إصلاح
    # وسم الرسالة بس، فالرسالة التالتة («عندي ٣ سنين خبرة») مافيهاش
    # كلمة توظيف — رجعت لمسار المبيعات وشبكة الأمان حوّلت المتقدّم
    # لمندوب. القياس هو اللي مسك ده، مش القراءة.
    assert "customer_data['_hr'] = True" in src, \
        'الوسم على الرسالة مش على المحادثة — هيرجع لمسار المبيعات'
    assert "if customer_data.get('_hr'):" in src, \
        'تحويل المبيعات مش ممنوع في محادثة توظيف'


def test_the_lock_itself_is_untouched():
    """حارس: مفيش حد فتح القفل وهو بيصلّح التوظيف."""
    with open('bot_agents.py', encoding='utf-8') as fh:
        src = fh.read()
    i = src.index('def _keyword_route')
    body = src[i:i + 400]
    assert '_locked_bot()' in body and 'return None' in body, \
        'القفل اتفتح — ده قرار مالوش علاقة بإصلاح التوظيف'


# ═══════════════════════════════════════════════════════════════
#  البوت لازم يشوف المخزون قبل ما يرد
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ عطلين مع بعض خلّوا البوت **عمره ما يعرض مشروع أوف بلان**:
#
#  ١. الاستعلام كان `.eq('status','active')` — ومفيش حتة في النظام
#     بتكتب الحالة دي. المسار والمستوردات كلهم `upcoming`. يعني
#     الاستعلام بيرجّع صفر دايمًا.
#
#  ٢. السياق كان بيتحقن **بس لو** العميل قال منطقة أو ميزانية أو
#     نوع عقار. واللي بيسأل «عندكم مشاريع إيه؟» لسه ماقالش أي
#     حاجة — فأول سؤال بيسأله أي عميل جديد هو بالظبط السؤال اللي
#     البوت بيرد عليه وهو أعمى.
#
#  النتيجة كانت: ٦ مشاريع حقيقية في القاعدة، الوكيل الداخلي شايفهم،
#  والبوت بيقول «إحنا شغالين في دبي وأبوظبي…».

def test_offplan_query_is_not_filtered_to_a_dead_status():
    with open('bot_agents.py', encoding='utf-8') as fh:
        src = fh.read()
    # ⚠️ التعليقات بتتشال قبل الفحص. التعليق اللي بيشرح الفلتر
    # القديم بيحتوي نصّه، فالفحص على الملف كله كان بيقع على كود سليم.
    code = '\n'.join(ln for ln in src.split('\n')
                     if not ln.lstrip().startswith('#'))
    assert ".eq('status', 'active')" not in code, \
        "الفلتر الميت رجع — مفيش مشروع بالحالة دي في النظام"
    assert "not_.in_('status'" in src, \
        'المفروض نستبعد اللي مش بيتباع بدل ما نطلب حالة بعينها'


def test_inventory_question_pulls_the_inventory():
    """⚠️ «عندكم إيه؟» أول سؤال بيسأله أي عميل — لازم يشوف المخزون."""
    assert bot_agents._INVENTORY_Q, 'مفيش كلمات بتكشف سؤال المخزون'
    for q in ('عندكم مشاريع ايه؟', 'فيه ايه متاح؟', 'what do you have'):
        assert any(k in q.lower() for k in bot_agents._INVENTORY_Q), \
            'سؤال مخزون واضح مش متمسك: %s' % q
    with open('bot_agents.py', encoding='utf-8') as fh:
        src = fh.read()
    assert '_asking_inventory or cd.get(' in src, \
        'السياق لسه مربوط بوجود تفضيلات — العميل الجديد هيتردّ عليه أعمى'
