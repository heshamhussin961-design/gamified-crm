"""
قفل النظام على بوت واحد (`BOT_SINGLE=yusuf`).

**المشكلة اللي بيحلها:**
تلات شخصيات بتتبادل التحويل بينها على واتساب الشركة. كل تحويل نقطة
ممكن يقع فيها الكلام — العميل بيتقاله «هوصّلك لزميلي» وبعدين تفضل
المحادثة مكانها. بوت واحد بيلغي النقطة دي خالص.

الاختبارات دي بتتأكد إن القفل **فعلاً بيقفل**: مش شرط في مكان واحد
والتوجيه شغّال من تلات مكانات تانية.
"""

import importlib
import os

import pytest


@pytest.fixture
def locked(monkeypatch):
    monkeypatch.setenv('BOT_SINGLE', 'yusuf')
    import bot_agents
    importlib.reload(bot_agents)
    yield bot_agents
    monkeypatch.delenv('BOT_SINGLE', raising=False)
    importlib.reload(bot_agents)


@pytest.fixture
def unlocked(monkeypatch):
    monkeypatch.delenv('BOT_SINGLE', raising=False)
    import bot_agents
    importlib.reload(bot_agents)
    monkeypatch.setattr(bot_agents, 'BOT_SINGLE', '')
    return bot_agents


def test_locked_bot_reported(locked):
    assert locked._locked_bot() == 'yusuf'


def test_keyword_routing_is_off_when_locked(locked):
    """
    التوجيه بالكلمات هو الطريق الاحتياطي لما الموديل مش متاح.
    لو اتنسي مفتوح، القفل بيتخطّى في أول مرة الموديل يقع.
    """
    assert locked._keyword_route('عايز أقدّم على وظيفة') is None


def test_text_inferred_routing_is_off_when_locked(locked):
    """
    ودي أخطر واحدة: التوجيه من **نص رد البوت** نفسه. البوت لو كتب
    «هوصّلك لسارة» النظام كان بيحوّل فعلاً. مع القفل، الكلام مايحوّلش.
    """
    assert locked._route_from_reply_text(
        'تمام، هوصّلك لزميلتي سارة في الموارد البشرية', 'yusuf') is None


def test_routing_still_works_when_unlocked(unlocked):
    """
    ⚠️ الفحص ده بيمنع «نجاح كاذب»: لو التوجيه اتكسر خالص، كل
    الاختبارات فوق هتعدّي وهي بتقيس حاجة تانية.
    """
    assert unlocked._keyword_route('عايز أقدّم على وظيفة') == 'sara'
    assert unlocked._route_from_reply_text(
        'تمام، هوصّلك لزميلتي سارة في الموارد البشرية', 'yusuf') == 'sara'


def test_yusuf_only_by_default_after_retirement(monkeypatch):
    """
    من غير الإعداد، النظام بيفضل زي ما هو بالضبط.

    ⚠️ كان بيقول `assert not os.getenv('BOT_SINGLE')` — يعني بيفحص
    إعداد السيرفر مش سلوك الكود. حسين شغّل `BOT_SINGLE=yusuf` على
    الإنتاج بقصد، فالاختبار بقى بيفشل على قرار صح. اللي المفروض
    يتفحص هو: **لو** الإعداد مش موجود، مفيش بوت بيتقفل.
    """
    monkeypatch.delenv('BOT_SINGLE', raising=False)
    import bot_agents
    importlib.reload(bot_agents)
    assert bot_agents._locked_bot() == 'yusuf'
    assert set(bot_agents.BOT_PROFILES) == {'yusuf'}


def test_invalid_legacy_setting_cannot_restore_retired_agents(monkeypatch):
    """
    `BOT_SINGLE=ahmed` (اسم مش موجود) لازم يتعامل كأنه مقفول —
    **مش** يقفل النظام على بوت مش موجود ويسكّت الواتساب كله.
    """
    monkeypatch.setenv('BOT_SINGLE', 'ahmed')
    import bot_agents
    importlib.reload(bot_agents)
    assert bot_agents._locked_bot() == 'yusuf'
    monkeypatch.delenv('BOT_SINGLE', raising=False)
    importlib.reload(bot_agents)


def test_complaint_escalation_survives_the_lock(locked):
    """
    تصعيد الشكوى **مش** تحويل لشخصية — ده تنبيه لبني آدم. لو القفل
    بلعه، شكوى عميل غاضب تفضل عند البوت لوحدها.
    """
    assert locked._is_complaint('انتوا نصابين هرفع قضية')
