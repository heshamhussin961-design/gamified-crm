"""
مجموعة الأسئلة الذهبية — «الوكيل بيفهم السؤال ولا لأ؟»

المشكلة اللي بتحلها
───────────────────
فيه ٢٢٥ اختبار للوكيل والبوت، وكلهم بيختبروا **الدوال**: الأداة
بترجّع إيه، والصلاحية بتتفحص إزاي، والخطأ بيتصاغ إزاي.

ومفيش **ولا اختبار واحد** بيسأل: الموديل بيختار الأداة الصح
للسؤال ده؟

يعني لو غيّرت البرومبت بكرة، أو الموديل، أو وصف أداة — مفيش حاجة
تقولك بقى أحسن ولا أوحش. والوكيل بيتحسّن بالتخمين.

⚠️ ده **مش** اختبار للموديل نفسه. الاختبارات هنا بتقيس الحاجات
اللي تحت إيدنا وبتتكسر بصمت:

  • كل سؤال حقيقي من شغل الفريق ليه أداة مناسبة **موجودة**
  • أوصاف الأدوات بتفرّق بينها (مش نسخ ولصق)
  • كل أداة اسمها بيوصفها
  • فحص الصلاحية بيتفرض عند **التنفيذ** مش عند السكيما بس

الجزء اللي محتاج نداء حقيقي للموديل (هل اختار صح؟) بيتشغّل
لوحده — مش في كل تشغيلة اختبارات، عشان مايكلّفش فلوس ومايبقاش
متذبذب. شوف `AGENT_GOLDEN_LIVE=1` تحت.
"""
import os
import re

import pytest

import agent_tools

# ══════════════════════════════════════════════════════════════
#  الأسئلة الحقيقية — من شغل الفريق، مش مخترعة
# ══════════════════════════════════════════════════════════════
#
#  كل سطر: (السؤال، الأدوات اللي **أي واحدة** فيها إجابة مقبولة)
#
#  ⚠️ الأدوات المقبولة أكتر من واحدة عن قصد. «الليدز الراكدة» ممكن
#  تتجاب من `stale_leads` أو `my_stale_leads` حسب الدور — وإجبار
#  الموديل على واحدة بالذات بيخلي الاختبار هش من غير فايدة.

GOLDEN_ADMIN = [
    ('عندنا كام ليد دلوقتي؟',               {'leads_overview'}),
    ('مين الموظف الأحسن الشهر ده؟',          {'team_performance'}),
    ('فيه ليدز راكدة من كام يوم؟',           {'stale_leads', 'leads_overview'}),
    ('إيه اللي عندنا في المخزون؟',           {'inventory_overview'}),
    ('دوّرلي على شقة في التجمع',             {'search_inventory'}),
    ('مين مسجّلش حضور النهاردة؟',            {'attendance_today'}),
    ('فيه عملاء محدش ردّ عليهم؟',            {'unanswered_customers'}),
    ('إيرادات الشهر كام؟',                   {'revenue_summary'}),
    ('النظام صحته إيه؟',                     {'system_health'}),
    ('صرفنا كام على الإعلانات؟',             {'marketing_inputs'}),
    ('وزّع الليدز على المناديب',             {'propose_distribute_leads'}),
]

GOLDEN_AGENT = [
    ('ليدزي كام؟',                           {'my_leads'}),
    ('أدائي عامل إيه؟',                      {'my_performance'}),
    ('فيه ليدز بتاعتي راكدة؟',               {'my_stale_leads'}),
    ('دوّرلي على فيلا في الشيخ زايد',        {'search_inventory'}),
    ('إيه مشاريع الأوف بلان المتاحة؟',       {'offplan_projects'}),
]


def _names(role):
    return {s['function']['name'] for s in agent_tools.schemas_for(role)}


# ══════════════════════════════════════════════════════════════
#  ١. كل سؤال حقيقي ليه أداة تجاوبه
# ══════════════════════════════════════════════════════════════

@pytest.mark.parametrize('question,expected', GOLDEN_ADMIN)
def test_admin_question_has_a_tool(question, expected):
    """
    ⚠️ لو أداة اتشالت أو اتسمّت من جديد، السؤال ده يبقى مالوش
    إجابة — والوكيل هيهلوس أو يعتذر. الاختبار ده بيمسك ده قبل
    ما المستخدم يشوفه.
    """
    available = _names('admin')
    assert expected & available, (
        'السؤال «%s» مالوش أداة. المتوقع واحدة من %s' % (question, expected))


@pytest.mark.parametrize('question,expected', GOLDEN_AGENT)
def test_agent_question_has_a_tool(question, expected):
    available = _names('sales_agent')
    assert expected & available, (
        'سؤال المندوب «%s» مالوش أداة متاحة له' % question)


# ══════════════════════════════════════════════════════════════
#  ٢. الأوصاف بتفرّق بين الأدوات
# ══════════════════════════════════════════════════════════════

def test_every_tool_has_a_meaningful_description():
    """
    وصف فاضي أو قصير = الموديل بيختار بالاسم بس. ده أكتر سبب
    لاختيار أداة غلط، وأرخص حاجة تتصلّح.
    """
    thin = []
    for s in agent_tools._SCHEMAS:
        f = s['function']
        d = (f.get('description') or '').strip()
        if len(d) < 15:
            thin.append('%s → %r' % (f['name'], d))
    assert not thin, 'أدوات وصفها ضعيف:\n  ' + '\n  '.join(thin)


def test_descriptions_are_not_duplicated():
    """
    ⚠️ وصفين متطابقين معناهم إن الموديل **مايقدرش** يفرّق بين
    الأداتين — وهيختار عشوائي. النسخ واللصق في الأوصاف عطل صامت.
    """
    seen = {}
    dupes = []
    for s in agent_tools._SCHEMAS:
        f = s['function']
        d = (f.get('description') or '').strip()
        if d and d in seen:
            dupes.append('%s == %s' % (seen[d], f['name']))
        seen[d] = f['name']
    assert not dupes, 'أوصاف متطابقة:\n  ' + '\n  '.join(dupes)


def test_tool_names_are_snake_case_and_descriptive():
    bad = [s['function']['name'] for s in agent_tools._SCHEMAS
           if not re.fullmatch(r'[a-z][a-z0-9_]{3,}', s['function']['name'])]
    assert not bad, 'أسماء أدوات مش واضحة: %s' % bad


# ══════════════════════════════════════════════════════════════
#  ٣. الصلاحية بتتفرض عند التنفيذ مش عند السكيما
# ══════════════════════════════════════════════════════════════

def test_agent_cannot_run_a_management_tool_even_if_it_names_it():
    """
    ⚠️ ده أهم اختبار أمني في الملف.

    الموديل بيشوف سكيمات محدودة حسب الدور — بس ممكن **يهلوس** اسم
    أداة مش في قايمته، أو المستخدم يحاول يقنعه بيها في السؤال.
    الحارس لازم يبقى عند التنفيذ، مش عند العرض.
    """
    import json
    out = json.loads(agent_tools.run('team_performance', {}, 'sales_agent', 'u1'))
    assert 'error' in out, 'المندوب نفّذ أداة إدارية!'


def test_unknown_tool_returns_an_error_not_a_crash():
    """الموديل بيهلوس أسماء أدوات — لازم ترجع خطأ مش استثناء."""
    import json
    out = json.loads(agent_tools.run('this_tool_does_not_exist', {}, 'admin', 'u1'))
    assert 'error' in out


def test_self_tools_ignore_the_model_supplied_identity():
    """
    ⚠️ لو الموديل بعت `_uid` بتاع حد تاني، لازم يتجاهل. الهوية من
    التوكن دايمًا — وإلا سؤال واحد بصيغة ذكية بيقرا بيانات زميل.
    """
    src = open('agent_tools.py', encoding='utf-8').read()
    m = re.search(r"if name in _SELF_NAMES:(.*?)\n\s{8}return", src, re.S)
    assert m, 'مالقيناش حقن الهوية'
    assert "kwargs['_uid'] = user_id" in m.group(1)


def test_tool_errors_never_leak_internals_to_the_model(monkeypatch):
    """
    نتيجة الأداة بتدخل سياق المحادثة والموديل بيصيغ منها رد
    للمستخدم. نص خطأ PostgREST فيه أسماء جداول وأعمدة — يعني
    تسريب بنية القاعدة لأي حد بيكلّم الوكيل.
    """
    import json

    def boom(**_):
        raise RuntimeError('relation "employees" column "salary" does not exist')

    monkeypatch.setitem(agent_tools.ALL_TOOLS, 'leads_overview', boom)
    out = json.loads(agent_tools.run('leads_overview', {}, 'admin', 'u1'))
    assert 'employees' not in json.dumps(out, ensure_ascii=False)
    assert 'salary' not in json.dumps(out, ensure_ascii=False)


# ══════════════════════════════════════════════════════════════
#  ٤. الاختيار الحقيقي — بنداء فعلي للموديل
# ══════════════════════════════════════════════════════════════
#
#  ⚠️ **مش بيشتغل افتراضيًا.** بيكلّف فلوس وبيتذبذب (الموديل
#  احتمالي)، فمايصحّش يبقى في كل تشغيلة اختبارات.
#
#  شغّله لما تغيّر البرومبت أو الموديل أو وصف أداة:
#      AGENT_GOLDEN_LIVE=1 pytest tests/test_agent_golden_set.py -k live
#
#  المعيار **مش** ١٠٠٪. مهارة `agent-evaluation` بتقول إن أحسن
#  الوكلاء بيجيبوا أقل من ٥٠٪ في المعايير الحقيقية. الرقم هنا خط
#  أساس تقارن بيه بعد أي تغيير — مش شهادة نجاح.

LIVE = os.getenv('AGENT_GOLDEN_LIVE') == '1'


@pytest.mark.skipif(not LIVE, reason='محتاج AGENT_GOLDEN_LIVE=1 (بينده الموديل)')
def test_live_tool_selection_baseline():
    import ai_client

    schemas = agent_tools.schemas_for('admin')
    hits, misses = 0, []
    for question, expected in GOLDEN_ADMIN:
        out = ai_client.call_with_tools(
            [{'role': 'user', 'content': question}], schemas,
            system='إنت مساعد لنظام CRM. استخدم الأدوات للإجابة.')
        chosen = {c['name'] for c in (out.get('tool_calls') or [])}
        if chosen & expected:
            hits += 1
        else:
            misses.append('%s → اختار %s والمتوقع %s'
                          % (question, chosen or '(ولا حاجة)', expected))

    rate = hits / len(GOLDEN_ADMIN) * 100
    print('\nخط الأساس: %d/%d = %.0f%%' % (hits, len(GOLDEN_ADMIN), rate))
    for m in misses:
        print('  ✗ ' + m)

    # الحد الأدنى متحفّظ عن قصد — الغرض إنه يمسك **الانهيار**
    # (برومبت اتكسر، أدوات اتشالت)، مش إنه يقيس الجودة.
    assert rate >= 50, 'اختيار الأدوات نزل تحت ٥٠٪ — فيه حاجة اتكسرت'
