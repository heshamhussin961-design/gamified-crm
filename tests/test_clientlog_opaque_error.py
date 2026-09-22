"""
«Script error.» العمياء — بتتسجّل ومابتنبّهش.

⚠️ لما سكربت من أصل تاني يرمي استثناء، المتصفح **بيخفي التفاصيل**
لأسباب أمنية وبيبعت `"Script error."` بس، بـ`source` فاضي و`line: 0`
و`stack` فاضي. ده سلوك الويب المعياري مش عطل في المبلّغ.

البلاغ ده **مستحيل يتصرف فيه**: مفيش ملف ولا سطر ولا أثر. وصل
واحد منه في ٢٢ سبتمبر ٢٠٢٦ من WebView سامسونج (SM-S928B)، والجهاز
كمّل شغل عادي بعده على طول.

⚠️ وليه الكتم مش تهاون: القناة دي **أهم إشارة في النظام** (عطل
٨ سبتمبر: ٣١٧ زرار ميت بصفر أثر في السيرفر). إنذار مايتصرفش فيه
بيستهلك نفس الانتباه اللي المفروض يروح للعطل الحقيقي — والنتيجة
إن الناس تكتم القناة، وساعتها العطل الحقيقي مايوصلش.

**الكتم على الإنذار بس. السطر بيتكتب في `clienterr.log` زي ما هو**،
فلو اتكرر بكثافة نقدر نشوفه.
"""

import json

import modules.files as files_mod


def _is_opaque(payload):
    """نفس منطق المسار — مستخرج للاختبار."""
    return files_mod._is_opaque_script_error(payload)


# ── بتتكتم: عمياء بالكامل ──

def test_classic_opaque_script_error_is_muted():
    assert _is_opaque({
        'kind': 'error', 'message': 'Script error.',
        'source': '', 'line': 0, 'col': 0, 'stack': '',
    })


def test_opaque_with_missing_fields_is_muted():
    assert _is_opaque({'kind': 'error', 'message': 'Script error.'})


def test_opaque_variant_without_period():
    assert _is_opaque({'kind': 'error', 'message': 'Script error',
                       'source': '', 'line': 0, 'stack': ''})


# ── ماتتكتمش: فيها معلومة يتصرف بيها ──

def test_script_error_with_a_source_still_alerts():
    """لو المتصفح ادّانا ملف، يبقى فيه حاجة نفحصها."""
    assert not _is_opaque({
        'kind': 'error', 'message': 'Script error.',
        'source': 'https://al-saeb-crm.online/static/js/app/03-x.js',
        'line': 0, 'stack': '',
    })


def test_script_error_with_a_line_still_alerts():
    assert not _is_opaque({
        'kind': 'error', 'message': 'Script error.',
        'source': '', 'line': 412, 'stack': '',
    })


def test_script_error_with_a_stack_still_alerts():
    assert not _is_opaque({
        'kind': 'error', 'message': 'Script error.',
        'source': '', 'line': 0, 'stack': 'at renderLeads (03-x.js:88)',
    })


def test_a_real_named_error_is_never_muted():
    """الحارس لازم يفضل يقدر يفشل."""
    assert not _is_opaque({
        'kind': 'error', 'message': "TypeError: x is not a function",
        'source': '', 'line': 0, 'stack': '',
    })


def test_page_dead_is_never_muted():
    """أخطر بلاغ في النظام — ماينفعش يتكتم مهما كان شكله."""
    assert not _is_opaque({
        'kind': 'page-dead', 'message': 'Script error.',
        'source': '', 'line': 0, 'stack': '',
    })


# ── المسار نفسه لسه بيسجّل ──

def test_route_still_logs_the_muted_error(client, monkeypatch, tmp_path):
    """الكتم على الإنذار بس — السطر لازم يتكتب."""
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path))
    # ⚠️ `alerting` بيتستورد **جوه** الدالة، فالتصحيح لازم يبقى
    # على الموديول الأصلي مش على `modules.files`.
    import alerting
    sent = []
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: sent.append(a))
    payload = {'kind': 'error', 'message': 'Script error.', 'source': '',
               'line': 0, 'col': 0, 'stack': '', 'page': '/admin'}
    r = client.post('/api/_clientlog', data=json.dumps(payload),
                    content_type='application/json')
    assert r.status_code in (200, 204)
    log = tmp_path / 'clienterr.log'
    assert log.exists(), 'البلاغ مااتسجّلش'
    assert 'Script error.' in log.read_text(encoding='utf-8')
    assert not sent, 'اتبعت إنذار رغم إن البلاغ أعمى'
