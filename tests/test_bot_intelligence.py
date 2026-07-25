"""
اختبارات ذكاء البوت — تحمي إصلاحين حرجين:

1. ذاكرة المحادثة: كان مكتوب conversation_history[-20] بدل [-20:]
   فالبوت كان يرمي TypeError ويفقد كل تاريخ المحادثة ويكرر أسئلته.

2. مزوّد الـAI: generate_text كانت OpenAI-only، فلو المضبوط
   ANTHROPIC_API_KEY بس كانت بترجع '' والبوت يسقط على ردود جاهزة.
"""

import json

import pytest

import ai_client
import bot_agents


# ═══════════════════ (1) ذاكرة المحادثة ═══════════════════

def _history(n):
    return [{'role': 'user' if i % 2 == 0 else 'bot', 'content': f'رسالة {i}'}
            for i in range(n)]


@pytest.mark.parametrize('n', [0, 1, 5, 19, 20, 21, 50])
def test_history_never_crashes(monkeypatch, n):
    """أي طول للتاريخ لازم ما يرميش استثناء."""
    captured = {}

    def fake_generate(prompt, max_tokens=1200, system='', json_mode=False, temperature=0.7):
        captured['prompt'] = prompt
        return json.dumps({'reply': 'تمام', 'route': None})

    monkeypatch.setattr(bot_agents, 'generate_text', fake_generate)
    r = bot_agents.call_bot('khaled', 'عايز شقة',
                            conversation_history=_history(n))
    assert r.get('reply')
    assert 'prompt' in captured, 'الـAI مااستُدعيش أصلاً'


def test_history_is_included_in_prompt(monkeypatch):
    """التاريخ لازم يوصل للبرومبت — ده جوهر الإصلاح."""
    captured = {}

    def fake_generate(prompt, max_tokens=1200, system='', json_mode=False, temperature=0.7):
        captured['prompt'] = prompt
        return json.dumps({'reply': 'ok'})

    monkeypatch.setattr(bot_agents, 'generate_text', fake_generate)
    hist = [
        {'role': 'user', 'content': 'ميزانيتي 2 مليون'},
        {'role': 'bot', 'content': 'تمام، في أي منطقة؟'},
        {'role': 'user', 'content': 'مارينا'},
    ]
    bot_agents.call_bot('yusuf', 'في إيه متاح؟', conversation_history=hist)
    p = captured['prompt']
    assert 'ميزانيتي 2 مليون' in p, 'ذاكرة المحادثة مش بتوصل للبرومبت'
    assert 'مارينا' in p
    assert 'في أي منطقة؟' in p


def test_history_capped_at_20(monkeypatch):
    """ناخد آخر 20 بس — البرومبت ما يكبرش."""
    captured = {}

    def fake_generate(prompt, max_tokens=1200, system='', json_mode=False, temperature=0.7):
        captured['prompt'] = prompt
        return json.dumps({'reply': 'ok'})

    monkeypatch.setattr(bot_agents, 'generate_text', fake_generate)
    hist = [{'role': 'user', 'content': f'MSG{i}'} for i in range(40)]
    bot_agents.call_bot('khaled', 'test', conversation_history=hist)
    p = captured['prompt']
    assert 'MSG39' in p, 'آخر رسالة مش موجودة'
    assert 'MSG20' in p, 'الـ20 الأخيرة المفروض موجودة'
    assert 'MSG0' not in p, 'المفروض نقص القديم'


def test_malformed_history_entries_skipped(monkeypatch):
    """مدخلات غلط في التاريخ ما تكسرش البوت."""
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: json.dumps({'reply': 'ok'}))
    bad = [None, 'نص مش dict', {'role': 'user'}, {'content': 'بدون role'},
           {'role': 'user', 'content': 'صح'}]
    r = bot_agents.call_bot('khaled', 'test', conversation_history=bad)
    assert r.get('reply') == 'ok'


# ═══════════════════ (2) مزوّد الـAI ═══════════════════

def test_anthropic_used_when_only_anthropic_key(monkeypatch):
    """لو المضبوط Anthropic بس — لازم يستخدمه مايرجعش فاضي."""
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-ant-test')
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)

    calls = {}

    class _Blk:
        type = 'text'
        text = 'رد من كلود'

    class _Msgs:
        def create(self, **kw):
            calls.update(kw)
            return type('R', (), {'content': [_Blk()]})()

    class _Client:
        def __init__(self, **kw): self.messages = _Msgs()

    import sys
    import types
    mod = types.ModuleType('anthropic')
    mod.Anthropic = _Client
    monkeypatch.setitem(sys.modules, 'anthropic', mod)

    out = ai_client.generate_text('اختبار')
    assert out == 'رد من كلود'
    assert 'claude' in calls['model'].lower()


def test_returns_empty_and_warns_without_any_key(monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    assert ai_client.generate_text('اختبار') == ''
    assert ai_client.ai_available() is False


def test_ai_provider_info(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'k')
    monkeypatch.delenv('AI_MODEL', raising=False)
    info = ai_client.ai_provider_info()
    assert info['provider'] == 'anthropic'
    assert info['configured'] is True
    assert 'claude' in info['model'].lower()

    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.setenv('OPENAI_API_KEY', 'k')
    info = ai_client.ai_provider_info()
    assert info['provider'] == 'openai'
    assert 'gpt' in info['model'].lower()


def test_openai_default_model_is_not_mini(monkeypatch):
    """الافتراضي كان gpt-4o-mini (ضعيف في العربي) — بقى gpt-4o."""
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.setenv('OPENAI_API_KEY', 'k')
    monkeypatch.delenv('AI_MODEL', raising=False)
    assert ai_client.ai_provider_info()['model'] == 'gpt-4o'


def _fake_openai(monkeypatch, capture):
    """يزرع مكتبة openai مزيفة ويسجّل الـkwargs."""
    class _Comp:
        def create(self, **kw):
            capture.update(kw)
            msg = type('M', (), {'content': '{"reply":"من ChatGPT"}'})()
            return type('R', (), {'choices': [type('C', (), {'message': msg})()]})()

    class _Chat:
        def __init__(self): self.completions = _Comp()

    class _Client:
        def __init__(self, **kw): self.chat = _Chat()

    import sys
    import types
    mod = types.ModuleType('openai')
    mod.OpenAI = _Client
    monkeypatch.setitem(sys.modules, 'openai', mod)


def test_openai_preferred_over_anthropic(monkeypatch):
    """المطلوب ChatGPT — لازم يتقدّم على Anthropic لو الاتنين موجودين."""
    monkeypatch.setenv('OPENAI_API_KEY', 'sk-test')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-ant')
    monkeypatch.delenv('AI_MODEL', raising=False)
    cap = {}
    _fake_openai(monkeypatch, cap)
    out = ai_client.generate_text('اختبار')
    assert out == '{"reply":"من ChatGPT"}'
    assert 'gpt' in cap['model'].lower()
    assert ai_client.ai_provider_info()['provider'] == 'openai'


def test_json_mode_is_requested(monkeypatch):
    """json_mode لازم يبعت response_format — ده اللي يمنع الردود الغبية."""
    monkeypatch.setenv('OPENAI_API_KEY', 'sk-test')
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    cap = {}
    _fake_openai(monkeypatch, cap)
    ai_client.generate_text('x', json_mode=True)
    assert cap.get('response_format') == {'type': 'json_object'}


def test_system_message_sent_separately(monkeypatch):
    """الشخصية لازم تروح كـ system message مش مكدّسة في رسالة المستخدم."""
    monkeypatch.setenv('OPENAI_API_KEY', 'sk-test')
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    cap = {}
    _fake_openai(monkeypatch, cap)
    ai_client.generate_text('رسالة', system='إنت خالد')
    roles = [m['role'] for m in cap['messages']]
    assert roles == ['system', 'user']
    assert cap['messages'][0]['content'] == 'إنت خالد'


def test_bot_uses_system_and_json_mode(monkeypatch):
    """call_bot لازم يمرّر الشخصية كـsystem ويطلب JSON."""
    cap = {}

    def fake(prompt, max_tokens=1200, system='', json_mode=False, temperature=0.7):
        cap.update(prompt=prompt, system=system, json_mode=json_mode)
        return json.dumps({'reply': 'ok'})

    monkeypatch.setattr(bot_agents, 'generate_text', fake)
    bot_agents.call_bot('khaled', 'أهلاً')
    assert cap['json_mode'] is True, 'json_mode مش مفعّل'
    assert cap['system'], 'الشخصية مش رايحة كـ system'
    assert 'خالد' in cap['system'] or 'AL SAEB' in cap['system']


def test_bot_falls_back_gracefully_without_ai(monkeypatch):
    """بدون AI لازم يرجّع رد معقول مش يقع."""
    monkeypatch.setattr(bot_agents, 'generate_text', lambda *a, **k: '')
    r = bot_agents.call_bot('khaled', 'عايز أشتري شقة')
    assert r.get('reply')
    # التوجيه بالكلمات المفتاحية لازم يشتغل كخطة بديلة
    r2 = bot_agents.call_bot('khaled', 'عايز اشتري عقار')
    assert r2.get('reply')
