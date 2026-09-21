"""
هوية المُرسِل بتتحدد من **المحادثة** مش من رسالة واحدة.

⚠️ الحالة اللي كشفت ده (real-08-01 في bot_eval): إعلان عقار في
البرازيل بالبرتغالي بيوصل أول رسالة، وبعده الراجل يكتب كلمتين
«Vista mar». الكلمتين دول مفيهمش أي إشارة بيّاع، فالفحص على
الرسالة الحالية لوحدها بيفوّت الحالة كلها — والبوت رد على
معلن برازيلي وعرض عليه عقارات في الإمارات.

⚠️ والفحص مشروط بإن المحادثة **لسه ماثبتتش إنها عميل**: عميل
حقيقي ممكن يعيد توجيه إعلان ويسأل عليه، وده مش بيّاع.
"""

import bot_agents


def test_portuguese_sale_ad_is_vendor():
    ad = ('VENDE-SE últimas unidades com entrega para dezembro 2026, '
          'no balneário de pizzarias sc, disponível para visita')
    assert bot_agents._looks_like_vendor(ad)


def test_short_followup_alone_is_not_vendor():
    """«Vista mar» لوحدها مفيهاش أي إشارة — ده المتوقّع."""
    assert not bot_agents._looks_like_vendor('Vista mar')


def test_history_lookup_catches_ad_from_earlier_turn(fake_supabase):
    fake_supabase.set_table_default('bot_messages', [
        {'role': 'user', 'content': 'VENDE-SE últimas unidades, disponível para visita'},
        {'role': 'user', 'content': 'Vista mar'},
    ])
    assert bot_agents._vendor_in_history(fake_supabase, 'conv-1') is True


def test_history_lookup_clean_conversation(fake_supabase):
    fake_supabase.set_table_default('bot_messages', [
        {'role': 'user', 'content': 'السلام عليكم، بدور على شقة في مارينا'},
        {'role': 'bot', 'content': 'أهلاً بيك'},
    ])
    assert bot_agents._vendor_in_history(fake_supabase, 'conv-2') is False


def test_history_lookup_ignores_bot_messages(fake_supabase):
    """رد البوت نفسه ماينفعش يتحسب إشارة بيّاع."""
    fake_supabase.set_table_default('bot_messages', [
        {'role': 'bot', 'content': 'VENDE-SE últimas unidades'},
    ])
    assert bot_agents._vendor_in_history(fake_supabase, 'conv-3') is False


def test_history_lookup_fails_open_on_db_error(fake_supabase, monkeypatch):
    """عطل في الداتا مايسكتش البوت عن عميل حقيقي."""
    def boom(*a, **k):
        raise RuntimeError('postgrest down')
    monkeypatch.setattr(fake_supabase, 'table', boom)
    assert bot_agents._vendor_in_history(fake_supabase, 'conv-4') is False


def test_established_customer_is_not_rechecked():
    """
    الفحص التاريخي مشروط في الكود بإن المحادثة لسه ماجمعتش بيانات
    عميل. لو اتعكس، عميل بعت إعلان مشروع وسأل عليه هيتسكّت.
    """
    import inspect
    src = inspect.getsource(bot_agents.handle_incoming_message)
    i = src.find('_vendor_in_history(')
    assert i != -1, 'الفحص التاريخي مش مربوط في المسار'
    window = src[max(0, i - 400):i]
    assert '_collected_customer' in window or 'customer_data' in window, \
        'الفحص التاريخي اتنده من غير شرط «لسه مش عميل»'
