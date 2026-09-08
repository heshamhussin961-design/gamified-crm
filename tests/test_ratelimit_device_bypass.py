"""
حد المعدّل مايتخطاش بهيدر من العميل.

المشكلة اللي بتحلها
───────────────────
`rate_limit` كان بيبني مفتاح الحصة كده:

    endpoint = '%s@%s' % (endpoint_key, request.device_id)

و`request.device_id` بيتقرا من هيدر `X-Device-Id` (شوف
`core._device_of`) — يعني **العميل** هو اللي بيحدده ومحدش بيتحقق منه.

فأي حد مسجّل دخول كان يبعت `X-Device-Id: 1` وبعدين `2` وبعدين `3`،
وكل قيمة تفتحله حصة نضيفة. مش تخفيف للحد — **إلغاء كامل** ليه، على
كل مسار محمي بيه: إضافة الليدز، كشف الأرقام، الرفع، الرسايل.

الاختبار بيقفل الباب من ناحيتين:
  ١. المفتاح مافيهوش الهيدر أصلاً.
  ٢. تدوير الهيدر مابيرجّعش الحصة (المنع بيفضل شغّال).
"""
import pytest

import app as app_mod
import core


@pytest.fixture(autouse=True)
def _clean_buckets():
    """كل اختبار يبدأ بنافذة فاضية."""
    with core._rate_cache_lock:
        core._rate_cache.clear()
    yield
    with core._rate_cache_lock:
        core._rate_cache.clear()


def _probe(monkeypatch, max_per_min):
    """دالة محمية بحد معدّل — بنناديها مباشرة من غير تسجيل مسار.

    `add_url_rule` مابينفعش هنا: فلاسك بيمنع تسجيل مسارات بعد أول
    طلب، والسويت كلها بتشترك في نفس الـapp.
    """
    monkeypatch.setattr(core, 'RATE_LIMIT_BACKEND', 'memory', raising=False)

    @core.rate_limit('probe_endpoint', max_per_min=max_per_min)
    def _inner():
        return app_mod.success_response({'ok': True})

    return _inner


def _call(fn, device):
    """نداء واحد جوّه سياق طلب فيه هيدر الجهاز ده."""
    with app_mod.app.test_request_context(
            '/__probe', headers={'Authorization': 'Bearer t',
                                 'X-Device-Id': device}):
        resp = fn()
        return resp[1] if isinstance(resp, tuple) else resp.status_code


# ═══════════ ١. الهيدر مش في المفتاح ═══════════

def test_rate_key_does_not_contain_the_device_header(monkeypatch, admin_supabase):
    """مفتاح الحصة لازم يبقى الحساب + المسار بس."""
    fn = _probe(monkeypatch, max_per_min=5)
    _call(fn, 'DEVICE-ABC')

    with core._rate_cache_lock:
        keys = list(core._rate_cache.keys())

    assert keys, 'المفتاح مااتسجّلش — الاختبار نفسه غلط'
    for _uid, endpoint in keys:
        assert 'DEVICE-ABC' not in endpoint, (
            'هيدر الجهاز رجع في مفتاح الحصة: %r' % (endpoint,))
        assert endpoint == 'probe_endpoint'


# ═══════════ ٢. التدوير مابيرجّعش الحصة ═══════════

def test_rotating_the_device_header_does_not_reset_the_quota(
        monkeypatch, admin_supabase):
    """
    ده الاستغلال الفعلي: هيدر جديد كل طلب.

    بحد ٣/دقيقة، ٦ طلبات بهيدرز مختلفة لازم توصل لـ429.
    قبل الإصلاح كانت الستة بترجع 200.
    """
    fn = _probe(monkeypatch, max_per_min=3)
    codes = [_call(fn, 'dev-%d' % i) for i in range(6)]

    assert 429 in codes, (
        'تدوير X-Device-Id خطّى حد المعدّل — الأكواد: %r' % (codes,))
    assert codes.count(200) <= 3, codes


# ═══════════ ٣. الحد الطبيعي لسه شغّال ═══════════

def test_same_device_still_throttled(monkeypatch, admin_supabase):
    """تأكيد إن الإصلاح مالغاش الحد أصلاً."""
    fn = _probe(monkeypatch, max_per_min=2)
    codes = [_call(fn, 'same') for _ in range(5)]
    assert 429 in codes, codes
