# -*- coding: utf-8 -*-
"""
لغة الموظف: الحفظ من الواجهة، وترجمة الإشعار على السيرفر.

الواجهة بتترجم في المتصفح، فالإشعار — اللي بيروح من السيرفر لتليفون
الموظف على طول — كان بيفضل عربي حتى للموظف الشغّال إنجليزي.
"""
import push_i18n

AUTH = {'Authorization': 'Bearer fake-token'}


def test_language_endpoint_accepts_ar_and_en(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'id': 'test-user-id', 'role': 'sales_agent'})
    for lang in ('ar', 'en'):
        res = client.post('/api/me/language', json={'lang': lang}, headers=AUTH)
        assert res.status_code == 200, res.get_json()
        assert res.get_json()['data']['lang'] == lang


def test_language_endpoint_rejects_anything_else(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'id': 'test-user-id', 'role': 'sales_agent'})
    for bad in ('fr', '', 'EN; DROP', None):
        res = client.post('/api/me/language', json={'lang': bad}, headers=AUTH)
        assert res.status_code == 400


def test_push_dictionary_and_rules():
    """القوالب بتتترجم، والأرقام والأسماء بتفضل زي ما هي."""
    t = push_i18n.translate_push
    assert t('📋 ليد جديد', 'en') == '📋 New lead'
    assert t('اتعين ليك: أحمد محمود', 'en') == 'Assigned to you: أحمد محمود'
    out = t('اترجع منك 7 ليد (إجمالي مرات الإرجاع: 12)', 'en')
    assert '7' in out and '12' in out and 'taken back' in out


def test_push_leaves_user_content_alone():
    """معاينة رسالة الشات نص المستخدم — مايتلمسش."""
    msg = 'السلام عليكم، ممكن نتكلم بكرة؟'
    assert push_i18n.translate_push(msg, 'en') == msg


def test_push_untouched_for_arabic_users():
    assert push_i18n.translate_push('📋 ليد جديد', 'ar') == '📋 ليد جديد'
