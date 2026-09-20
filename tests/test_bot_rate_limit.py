"""
سقف استهلاك لكل رقم واتساب — حماية الفاتورة.

⚠️ كل رسالة واردة بتكلّف ≈١٠–١٢ ألف توكن إدخال. من غير سقف، رقم
واحد يبعت ٥٠٠ رسالة = ٦ مليون توكن. ومش شرط يكون مهاجم — لوب في
نظام تاني بيعمل نفس الحاجة.

⚠️ الترتيب جزء من الاختبار مش تفصيلة: «متبعتليش» لازم تشتغل حتى
لو الرقم عدّى السقف. لو اتعكسوا، اللي بيبعت كتير مايقدرش ينسحب —
ومشكلة التكلفة تتحوّل لمشكلة امتثال.
"""

import bot_agents


def test_allows_when_under_limit(fake_supabase):
    fake_supabase.set_rpc_response('check_bot_rate_limit', True)
    assert bot_agents._rate_ok(fake_supabase, '971500000001') is True


def test_blocks_when_over_limit(fake_supabase):
    fake_supabase.set_rpc_response('check_bot_rate_limit', False)
    assert bot_agents._rate_ok(fake_supabase, '971500000002') is False


def test_passes_phone_and_limits_to_rpc(fake_supabase):
    fake_supabase.set_rpc_response('check_bot_rate_limit', True)
    bot_agents._rate_ok(fake_supabase, '971500000003')
    calls = [c for c in fake_supabase.rpc_calls()
             if c['name'] == 'check_bot_rate_limit']
    assert calls, 'الدالة مانادتش الـRPC'
    params = calls[-1]['args']
    assert params['p_phone'] == '971500000003'
    assert params['p_max_per_min'] > 0
    assert params['p_max_per_hour'] > params['p_max_per_min']


def test_no_phone_is_allowed(fake_supabase):
    """مفيش رقم نحاسب عليه — مانوقفش الرسالة."""
    assert bot_agents._rate_ok(fake_supabase, '') is True


def test_fails_open_when_db_errors(fake_supabase, monkeypatch):
    """عطل في الداتا مايسكتش البوت عن العملاء — بس يتسجّل."""
    def boom(*a, **k):
        raise RuntimeError('postgrest down')
    monkeypatch.setattr(fake_supabase, 'rpc', boom)
    assert bot_agents._rate_ok(fake_supabase, '971500000004') is True


def test_opt_out_is_checked_before_rate_limit():
    """الترتيب في الكود: الإيقاف فوق السقف.

    لو اتعكسوا، رقم عدّى السقف مايقدرش يقول «متبعتليش» — وده
    يحوّل مشكلة تكلفة لمشكلة امتثال تنظيمي.
    """
    import inspect
    src = inspect.getsource(bot_agents.handle_incoming_message)
    i_opt = src.find('_is_opt_out(effective_message)')
    i_rate = src.find('_rate_ok(')
    assert i_opt != -1, 'فحص الإيقاف مش موجود'
    assert i_rate != -1, 'فحص السقف مش موجود'
    assert i_opt < i_rate, 'السقف اتحط قبل الإيقاف — ترتيب غلط'
