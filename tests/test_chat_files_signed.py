"""
ملفات الشات بقت محميّة بتوقيع، مش بصعوبة تخمين الاسم.

المشكلة اللي بتحلها
───────────────────
الرسايل الصوتية والملفات اللي الموظفين بيبعتوها لبعض كانت متقدّمة
من `/files/chat_voice/…` و`/files/chat_files/…` **من غير أي فحص**.
الحماية الوحيدة كانت إن اسم الملف فيه ١٢ حرف hex عشوائي.

٤٨ بت كفاية ضد التخمين العشوائي، بس مش حماية: أي رابط يتسرّب —
سجل بروكسي، سكرين شوت في جروب، تاريخ متصفح على جهاز مشترك —
بيفضل شغّال **للأبد ولأي حد**، حتى بعد ما الرسالة تتمسح.

ومحتوى الشات بين الموظفين شخصي زي المستندات بالظبط، واللي كانت
محميّة بتوقيع من زمان.

⚠️ الجزء اللي بيتكسر بسهولة: التوقيع لازم يتحط في **كل** مكان
بيرجّع رابط شات. لو مكان واحد فات، المستخدم يشوف رسالة صوتية
مابتشتغلش ومفيش أي خطأ يوضّح ليه. الأماكن التلاتة:
  • قراءة المحادثة
  • رد رفع الصوت
  • رد رفع الملف
"""
import re
import time

import pytest

import app as app_mod
from tests._server_src import server_src  # noqa: E402


@pytest.fixture
def c():
    app_mod.app.config['TESTING'] = True
    return app_mod.app.test_client()


@pytest.fixture
def src():
    return server_src()


# ═══════════ الفئة بقت محميّة ═══════════

@pytest.mark.parametrize('prefix', ['chat_voice', 'chat_files'])
def test_category_requires_a_signature(c, prefix):
    """من غير توقيع = ٤٠٣، زي المستندات بالظبط."""
    res = c.get('/files/%s/abc123_note.webm' % prefix)
    assert res.status_code == 403


@pytest.mark.parametrize('prefix', ['chat_voice', 'chat_files'])
def test_a_valid_signature_is_accepted(c, prefix):
    """التوقيع الصح مايترفضش — وإلا الرسايل الصوتية كلها تقف."""
    rel = '%s/abc123_note.webm' % prefix
    exp = int(time.time()) + 600
    sig = app_mod._file_sig(rel, exp, '')
    res = c.get('/files/%s?exp=%d&sig=%s' % (rel, exp, sig))
    # مش ٤٠٣ — الملف نفسه مش موجود على القرص فبيرجع ٤٠٤، وده كفاية:
    # المهم إن الحارس عدّاه.
    assert res.status_code != 403


@pytest.mark.parametrize('prefix', ['chat_voice', 'chat_files'])
def test_expired_signature_is_refused(c, prefix):
    rel = '%s/abc123_note.webm' % prefix
    past = int(time.time()) - 10
    sig = app_mod._file_sig(rel, past, '')
    res = c.get('/files/%s?exp=%d&sig=%s' % (rel, past, sig))
    assert res.status_code == 403


def test_signature_is_bound_to_the_path(c):
    """توقيع ملف مايشتغلش على ملف تاني."""
    exp = int(time.time()) + 600
    sig = app_mod._file_sig('chat_voice/aaa.webm', exp, '')
    res = c.get('/files/chat_voice/bbb.webm?exp=%d&sig=%s' % (exp, sig))
    assert res.status_code == 403


# ═══════════ كل مكان بيرجّع رابط بيوقّعه ═══════════

def test_reading_a_conversation_signs_both_url_fields(src):
    m = re.search(r'def chat_messages_get\(other_id\):(.*?)\n@(?:app|bp)\.route',
                  src, re.S)
    assert m, 'مالقيناش chat_messages_get'
    body = m.group(1)
    assert 'sign_file_url' in body, 'قراءة الشات مش بتوقّع الروابط'
    assert 'voice_url' in body and 'file_url' in body


def test_voice_upload_signs_its_response(src):
    m = re.search(r'def chat_voice\(\):(.*?)\n@(?:app|bp)\.route', src, re.S)
    assert m
    assert 'sign_file_url' in m.group(1), \
        'رد رفع الصوت بيرجّع رابط غير موقّع — الرسالة مش هتشتغل عند المرسِل'


def test_file_upload_signs_its_response(src):
    m = re.search(r"@(?:app|bp)\.route\('/api/chat/file'.*?\ndef (\w+)\(\):(.*?)\n@(?:app|bp)\.route",
                  src, re.S)
    assert m, 'مالقيناش مسار رفع ملف الشات'
    assert 'sign_file_url' in m.group(2), \
        'رد رفع الملف بيرجّع رابط غير موقّع'


# ═══════════ ماكسرناش المستندات ═══════════

def test_documents_are_still_signed(c):
    assert c.get('/files/documents/x_passport.pdf').status_code == 403


def test_public_categories_stay_public(c):
    """
    الصور والبروشورات بتتعرض في `<img>` من غير توثيق — لو اتوقّعت
    بالغلط الصفحات هتبقى فاضية.
    """
    for rel in ('avatars/a.png', 'listings/b.jpg', 'brochures/c.pdf'):
        assert c.get('/files/' + rel).status_code != 403, rel
