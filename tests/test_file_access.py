"""
المستندات محمية بروابط موقّعة.

المشكلة اللي بتحلها: /api/documents كان بيفلتر المستندات الشخصية
صح (الجواز والهوية والراتب لصاحبها وللأدمن بس) — لكن **الملف
نفسه** كان مفتوح على /files/. أي حد يعرف أو يخمّن المسار كان
بيتخطى الفلتر كله.

ليه توقيع مش هيدر توثيق؟ المتصفح مابيبعتش Authorization مع
<img src> ولا مع فتح رابط في تاب جديد.
"""
import time

import pytest

import app as app_mod


@pytest.fixture
def c():
    app_mod.app.config['TESTING'] = True
    return app_mod.app.test_client()


DOC = '/files/documents/abc123_passport.pdf'


# ═══════════ الرفض ═══════════

def test_document_without_signature_is_refused(c):
    assert c.get(DOC).status_code == 403


def test_document_with_wrong_signature_is_refused(c):
    exp = int(time.time()) + 600
    assert c.get(f'{DOC}?exp={exp}&sig=deadbeef').status_code == 403


def test_expired_signature_is_refused(c):
    past = int(time.time()) - 10
    sig = app_mod._file_sig('documents/abc123_passport.pdf', past)
    assert c.get(f'{DOC}?exp={past}&sig={sig}').status_code == 403


def test_signature_is_bound_to_the_exact_path(c):
    """توقيع ملف مايفتحش ملف تاني."""
    exp = int(time.time()) + 600
    sig = app_mod._file_sig('documents/other.pdf', exp)
    assert c.get(f'{DOC}?exp={exp}&sig={sig}').status_code == 403


def test_expiry_cannot_be_extended(c):
    """تمديد exp بيكسر التوقيع."""
    exp = int(time.time()) + 600
    sig = app_mod._file_sig('documents/abc123_passport.pdf', exp)
    assert c.get(f'{DOC}?exp={exp + 99999}&sig={sig}').status_code == 403


# ═══════════ القبول ═══════════

def test_valid_signature_passes_the_guard(c):
    """
    التوقيع الصح بيعدّي بوابة الصلاحية. الملف نفسه مش موجود على
    القرص في الاختبار، فالمتوقع 404 مش 403 — والفرق ده هو المهم.
    """
    exp = int(time.time()) + 600
    sig = app_mod._file_sig('documents/abc123_passport.pdf', exp)
    assert c.get(f'{DOC}?exp={exp}&sig={sig}').status_code != 403


def test_public_categories_stay_open(c):
    """الصور والبروشورات بتتعرض في <img> — لو اتقفلت هتختفي."""
    for p in ('/files/avatars/x.png', '/files/listings/y.jpg',
              '/files/brochures/z.pdf'):
        assert c.get(p).status_code != 403, p


# ═══════════ التوقيع ═══════════

def test_sign_file_url_only_signs_protected_categories():
    signed = app_mod.sign_file_url('/files/documents/a.pdf')
    assert 'sig=' in signed and 'exp=' in signed

    for p in ('/files/avatars/a.png', '/files/listings/b.jpg'):
        assert app_mod.sign_file_url(p) == p, p


def test_sign_file_url_is_safe_on_empty_input():
    assert app_mod.sign_file_url('') == ''
    assert app_mod.sign_file_url(None) is None
