"""
تسجيل نتيجة المكالمة.

الاختبارات دي بتحرس تلات حاجات اتصلّحت مع بعض:

  ١. **النتيجة مطلوبة ومن قايمة مقفولة.** كانت اختيارية وبتتقبل أي
     نص — والتطبيق كان بيبعت 'answered' مثبّتة في الكود على كل
     مكالمة. الجدول كان مليان نتايج مش حقيقية.

  ٢. **الفشل بيبان.** كان `except Exception: pass` وبعدها
     `return success` — المندوب يشوف «اتسجّلت» والمكالمة تروح.

  ٣. **القايمة بتتقري من السيرفر** عشان تفضل نسخة واحدة.
"""


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _call(client, **body):
    return client.post('/api/actions/call', json=body, headers=_auth())


def test_outcome_is_required(client, fake_supabase):
    assert _call(client, lead_id='L1').status_code == 400


def test_unknown_outcome_rejected(client, fake_supabase):
    """أي نص مش في القايمة بيترفض — مايتخزّنش وخلاص."""
    for bad in ('رد', 'ANSWERED', 'yes', 'answered ', ''):
        assert _call(client, lead_id='L1', outcome=bad).status_code == 400, bad


def test_valid_outcome_accepted(client, fake_supabase):
    res = _call(client, lead_id='L1', outcome='no_answer')
    assert res.status_code == 200
    assert res.get_json()['outcome'] == 'no_answer'


def test_outcome_label_stored(client, fake_supabase):
    """بيتخزّن معاه اسمه بالعربي — التقارير مش محتاجة تترجم."""
    _call(client, lead_id='L1', outcome='no_answer')
    inserts = [c['data'] for c in fake_supabase.calls()
               if c.get('op') == 'insert' and isinstance(c.get('data'), dict)]
    details = [d.get('details') for d in inserts
               if d.get('action') == 'call_made']
    assert details, 'لازم يتسجّل في actions_log'
    assert details[0]['outcome'] == 'no_answer'
    assert details[0]['outcome_label'] == 'مردّش'


def test_outcomes_endpoint_lists_them(client, fake_supabase):
    res = client.get('/api/actions/call/outcomes', headers=_auth())
    assert res.status_code == 200
    vals = {o['value'] for o in res.get_json()['data']['outcomes']}
    assert 'answered' in vals and 'no_answer' in vals
    # كل واحدة ليها اسم بالعربي
    assert all(o['label'] for o in res.get_json()['data']['outcomes'])
