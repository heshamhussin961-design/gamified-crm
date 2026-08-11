"""
`core._client_ip` — العنوان الحقيقي مش اللي العميل بيدّعيه.

⚠️ الباج: الدالة كانت بتاخد **أول** قيمة في `X-Forwarded-For`.

    return request.headers.get('X-Forwarded-For').split(',')[0]

الهيدر ده بيكتبه العميل، وnginx **بيضيف** عليه مابيستبدلوش
(`$proxy_add_x_forwarded_for`). يعني اللي بيبعت `X-Forwarded-For:
9.9.9.9` بيوصل للتطبيق كـ `9.9.9.9, <عنوانه الحقيقي>` — وأول قيمة
هي اللي هو كتبها.

فكل الحدود المبنية على الـIP كانت بلا قيمة: بتغيير الهيدر كل طلب
بياخد دلو جديد في كل مرة.

  pwreset (٥/دقيقة)       → قصف إيميلات إعادة تعيين بلا حد
  webhook_lead (٦٠/دقيقة) → تخمين مفتاح الويبهوك بلا حد
  feeds (١٢/دقيقة)        → سحب المخزون كامل
  clientlog (٢٠/دقيقة)    → ملء القرص

الصح: العد من **الشمال**. آخر قيمة كتبها أقرب بروكسي ليك، وهي
الوحيدة اللي العميل مايقدرش يزوّرها.
"""

import importlib

import pytest


def _client_ip_with(monkeypatch, trusted, headers, remote='10.0.0.9'):
    """
    يشغّل `_client_ip` جوه سياق طلب، بعدد بروكسيات محدد.

    `_TRUSTED_PROXIES` بيتقرا وقت الاستيراد، فبنعدّله على الموديول
    مباشرةً — `setenv` مايأثرش على ثابت اتقرا خلاص.
    """
    import core
    monkeypatch.setattr(core, '_TRUSTED_PROXIES', trusted)
    import app as app_mod
    with app_mod.app.test_request_context(
            '/', headers=headers, environ_base={'REMOTE_ADDR': remote}):
        return core._client_ip()


# ─── السلوك خلف بروكسي واحد (nginx — الإعداد الافتراضي) ──────────

def test_spoofed_header_is_ignored(client, fake_supabase, monkeypatch):
    """
    ⚠️ الاختبار الجوهري.

    العميل بيدّعي `9.9.9.9`، وnginx بيضيف عنوانه الحقيقي وراها.
    اللي المفروض يترجّع هو الحقيقي.
    """
    ip = _client_ip_with(
        monkeypatch, 1,
        {'X-Forwarded-For': '9.9.9.9, 203.0.113.7'})
    assert ip == '203.0.113.7', (
        f'رجّع {ip!r} — ده اللي العميل كتبه، يعني تخطي الحد لسه شغال.'
    )


def test_long_spoofed_chain_is_ignored(client, fake_supabase, monkeypatch):
    """مهما طوّل السلسلة، آخر واحدة هي بتاعة البروكسي."""
    ip = _client_ip_with(
        monkeypatch, 1,
        {'X-Forwarded-For': 'a, b, c, d, e, 203.0.113.7'})
    assert ip == '203.0.113.7'


def test_honest_client_still_resolves(client, fake_supabase, monkeypatch):
    """عميل مش بيزوّر: nginx بيحط عنوانه لوحده."""
    ip = _client_ip_with(monkeypatch, 1, {'X-Forwarded-For': '203.0.113.7'})
    assert ip == '203.0.113.7'


def test_falls_back_to_remote_addr_without_header(client, fake_supabase,
                                                  monkeypatch):
    ip = _client_ip_with(monkeypatch, 1, {}, remote='198.51.100.4')
    assert ip == '198.51.100.4'


# ─── إعدادات تانية ───────────────────────────────────────────────

def test_zero_trusted_proxies_ignores_the_header_entirely(
        client, fake_supabase, monkeypatch):
    """مفيش بروكسي = الهيدر كله من العميل ومالوش أي قيمة."""
    ip = _client_ip_with(
        monkeypatch, 0,
        {'X-Forwarded-For': '9.9.9.9, 1.1.1.1'}, remote='198.51.100.4')
    assert ip == '198.51.100.4'


def test_two_trusted_proxies_counts_from_the_right(client, fake_supabase,
                                                   monkeypatch):
    """مع بروكسيين (كلاودفلير + nginx مثلاً) — اللي قبل الأخيرة."""
    ip = _client_ip_with(
        monkeypatch, 2,
        {'X-Forwarded-For': '9.9.9.9, 203.0.113.7, 172.16.0.1'})
    assert ip == '203.0.113.7'


def test_short_chain_does_not_crash(client, fake_supabase, monkeypatch):
    """سلسلة أقصر من العدد المعلَن — إعداد غلط، بس مايوقعش السيرفر."""
    ip = _client_ip_with(monkeypatch, 3, {'X-Forwarded-For': '203.0.113.7'})
    assert ip == '203.0.113.7'


def test_whitespace_and_empty_entries_are_dropped(client, fake_supabase,
                                                  monkeypatch):
    ip = _client_ip_with(
        monkeypatch, 1, {'X-Forwarded-For': ' , 9.9.9.9 ,  , 203.0.113.7 '})
    assert ip == '203.0.113.7'


# ─── حارس ضد الرجوع ──────────────────────────────────────────────

def test_no_raw_header_reads_remain():
    """
    مفيش أي كود بيقرا `X-Forwarded-For` مباشرةً.

    كان فيه ٣ مواضع بيسجّلوا الهيدر الخام في جداول تدقيق
    (`admin_audit_log`, `wa_access_log`, `system_error_logs`) —
    وسجل بيخزّن عنوان كتبه المُدقَّق عليه بنفسه مالوش قيمة كدليل.
    """
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    offenders = []
    for path in [root / 'app.py', root / 'core.py',
                 *sorted((root / 'modules').glob('*.py'))]:
        for num, line in enumerate(
                path.read_text(encoding='utf-8').splitlines(), 1):
            if line.strip().startswith('#'):
                continue
            if 'X-Forwarded-For' not in line:
                continue
            if 'def _client_ip' in line or path.name == 'core.py':
                continue          # التعريف نفسه هو المكان الوحيد المسموح
            offenders.append(f'{path.name}:{num}: {line.strip()[:80]}')

    assert not offenders, (
        'فيه قراءة مباشرة لـ`X-Forwarded-For` — استخدم `_client_ip()`:\n  '
        + '\n  '.join(offenders)
    )


@pytest.mark.parametrize('rate_key', [
    'pwreset', 'webhook_lead', 'feeds', 'clientlog',
])
def test_ip_rate_limits_still_wired(rate_key):
    """الحدود اللي كانت بتتخطى لسه موجودة ومربوطة بالدالة."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    blob = '\n'.join(
        p.read_text(encoding='utf-8')
        for p in [root / 'app.py', *sorted((root / 'modules').glob('*.py'))]
    )
    assert f"_ip_rate_ok('{rate_key}'" in blob, (
        f'الحد {rate_key} اختفى — كان من الأربعة اللي التزوير بيتخطاهم.'
    )
