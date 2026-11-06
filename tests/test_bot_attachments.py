"""المرفقات: يوسف لازم يقرا الصور والمستندات، مش يتجاهلها.

قبل كده الصور كانت بتتقرا لخالد وسارة بس وببرومبت الـCV، ويوسف هو
البوت الوحيد الشغّال — يعني كل صورة بيبعتها عميل كانت بتضيع، ولو
بعت صورة من غير كلام البوت ماكانش بيرد خالص.
"""

import ai_client
import bot_agents


def _conv(bot='yusuf'):
    return [{'id': 'c1', 'current_bot': bot, 'state': 'active',
             'customer_data': {}, 'whatsapp_number': '201000'}]


def _img(mtype='image'):
    return {'media_id': 'm1', 'type': mtype, 'mime_type': 'image/jpeg'}


# ── يوسف بيقرا المرفق بالغرض العقاري مش بغرض الـCV ──

def test_yusuf_reads_attachment_with_property_prompt(fake_supabase, monkeypatch):
    seen = {}

    def fake_read(media, kind='property'):
        seen['kind'] = kind
        return 'نوع المرفق: لقطة إعلان\nالتفاصيل: شقة غرفتين في مارينا بـ٢,٤٠٠,٠٠٠'

    fake_supabase.set_table_default('bot_conversations', _conv('yusuf'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, '_read_attachment', fake_read)
    prompts = {}

    def fake_gen(prompt, **k):
        prompts['p'] = prompt
        return '{"handoff":false,"collected":{},"reply":"شفت الإعلان، الوحدة دي في مارينا"}'

    monkeypatch.setattr(bot_agents, 'generate_text', fake_gen)
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', '', _img())

    assert seen['kind'] == 'property'          # مش 'cv'
    assert 'مارينا' in prompts['p']            # وصف المرفق وصل للموديل
    assert res['reply']


def test_archived_sara_still_reads_cv(fake_supabase, monkeypatch, multi_bot):
    seen = {}
    monkeypatch.setattr(bot_agents, '_read_attachment',
                        lambda media, kind='property': seen.setdefault('kind', kind) and '' or 'خبرة ٥ سنين')
    fake_supabase.set_table_default('bot_conversations', _conv('sara'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"qualified":null,"reply":"شكراً على الـCV"}')
    bot_agents.handle_incoming_message(fake_supabase, '201000', '', _img('document'))
    assert seen['kind'] == 'cv'


# ── صورة من غير كلام: ممنوع الصمت ──

def test_image_only_message_gets_a_reply(fake_supabase, monkeypatch):
    fake_supabase.set_table_default('bot_conversations', _conv('yusuf'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, '_read_attachment',
                        lambda media, kind='property': 'نوع المرفق: صورة عقار')
    monkeypatch.setattr(bot_agents, 'generate_text',
                        lambda *a, **k: '{"handoff":false,"collected":{},"reply":"الصورة حلوة، دي في أنهي منطقة؟"}')
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', '', _img())
    assert res['reply'].strip()


def test_unreadable_attachment_still_answers(fake_supabase, monkeypatch):
    """القراءة فشلت → البوت يشكر ويسأل، مش يسكت ولا يدّعي إنه شاف."""
    fake_supabase.set_table_default('bot_conversations', _conv('yusuf'))
    fake_supabase.set_table_default('bot_messages', [])
    monkeypatch.setattr(bot_agents, '_read_attachment', lambda media, kind='property': '')
    prompts = {}

    def fake_gen(prompt, **k):
        prompts['p'] = prompt
        return '{"handoff":false,"collected":{},"reply":"وصلتني، ممكن تقوللي فيها إيه؟"}'

    monkeypatch.setattr(bot_agents, 'generate_text', fake_gen)
    res = bot_agents.handle_incoming_message(fake_supabase, '201000', '', _img())
    assert res['reply'].strip()
    assert 'مقدرش يقراه' in prompts['p']       # الموديل اتقاله ما يخمّنش


# ── حارس الفلوس ماينفعش يمسح رقم العميل نفسه كتبه ──

def test_money_guard_allows_price_from_customer_message(monkeypatch):
    monkeypatch.setattr(
        bot_agents, 'generate_text',
        lambda *a, **k: '{"handoff":false,"collected":{},"reply":"تمام، ٢٤٠٠٠٠٠ ميزانية كويسة للمارينا"}')
    res = bot_agents.call_bot('yusuf', 'الإعلان بيقول 2400000 درهم')
    assert '2400000' in res['reply'] or '٢٤٠٠٠٠٠' in res['reply']


def test_money_guard_still_blocks_invented_price(monkeypatch):
    monkeypatch.setattr(
        bot_agents, 'generate_text',
        lambda *a, **k: '{"handoff":false,"collected":{},"reply":"عندي وحدة بـ1750000 درهم"}')
    res = bot_agents.call_bot('yusuf', 'عايز شقة في مارينا')
    assert '1750000' not in res['reply']


# ── read_media: كل نوع بيروح للمسار الصح ──

def test_read_media_empty_bytes():
    assert ai_client.read_media(b'', 'image/jpeg') == ''


def test_read_media_plain_text_uses_text_model(monkeypatch):
    got = {}

    def fake_gen(prompt, **k):
        got['p'] = prompt
        return 'ملخص'

    monkeypatch.setattr(ai_client, 'generate_text', fake_gen)
    out = ai_client.read_media('اسم العميل: أحمد · شقة في الريم بـ1200000'.encode(),
                               'text/plain', 'property')
    assert out == 'ملخص'
    assert 'الريم' in got['p']


def test_read_cv_image_is_a_wrapper(monkeypatch):
    got = {}
    monkeypatch.setattr(ai_client, 'read_media',
                        lambda d, m='image/jpeg', k='property': got.setdefault('kind', k) or 'نص')
    ai_client.read_cv_image(b'123', 'image/png')
    assert got['kind'] == 'cv'
