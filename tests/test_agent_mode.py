"""
وضع صائب — نشط / مراقبة.

الاختبارات دي بتحرس على وعد واحد: **في وضع المراقبة مفيش ولا ليد
بيتحرّك من غير ما إنسان يدوس**. اللي بيقف هو التنفيذ التلقائي بس —
القراءة والتحليل والاقتراحات بتفضل شغّالة، وده جزء من الوعد كمان
(الوكيل بيتفرّج ويتعلّم، مش بيتقفل).

⚠️ الوضع بيتحقن في كاش الإعدادات مش في الفيك — نفس طريقة
`conftest._seed_agent_mode`. السبب إن `get_setting` بتقرا من
`app_settings`، والفيك مابيعرفش الجدول ده، فقراءة فاشلة كانت
هترجّع الافتراضي وتخلّي الاختبار يعدّي لأسباب غلط.
"""

import contextlib
import json
import time

ME = 'test-user-id'


# ⚠️ نسخة محلية من `conftest._seed_agent_mode` — مش استيراد.
# `conftest` مش موديول يتستورد باسمه لما pytest بيجري من جوّه
# الكونتينر (rootdir مختلف)، فالاستيراد كان بيوقّع تجميع الملف كله.
def _seed_agent_mode(mode):
    with contextlib.suppress(Exception):
        import core
        with core._settings_lock:
            core._settings_cache['agent_mode'] = ({'mode': mode}, time.time() + 3600)


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _observe():
    _seed_agent_mode('observe')


# ══════════════════════════════════════════════════════════════
#  التوزيع الجماعي
# ══════════════════════════════════════════════════════════════

def test_bulk_assign_blocked_in_observe_mode(client, admin_supabase):
    """وضع المراقبة بيمنع التوزيع — و**مابيندهش الـRPC خالص**."""
    _observe()
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    admin_supabase.set_table_default('leads', [])
    admin_supabase.set_rpc_response('distribute_leads_to_agents',
                                    {'success': True, 'leads_assigned': 40})
    res = client.post('/api/leads/bulk-assign',
                      json={'limit': 50, 'override_cap': True}, headers=_auth())
    assert res.status_code == 409
    # الفحص ده أهم من كود الحالة: لو الـRPC اتنده، الليدز اتوزّعت
    # فعلاً والرسالة بس هي اللي بتقول لأ.
    assert not [c for c in admin_supabase.rpc_calls()
                if c['name'] == 'distribute_leads_to_agents']


def test_agent_act_distribute_blocked_in_observe_mode(client, admin_supabase):
    _observe()
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    res = client.post('/api/agent/act', json={'key': 'distribute_batch'},
                      headers=_auth())
    assert res.status_code == 409
    assert not [c for c in admin_supabase.rpc_calls()
                if c['name'] == 'distribute_leads_to_agents']


def test_agent_act_reclaim_blocked_in_observe_mode(client, admin_supabase):
    _observe()
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    res = client.post('/api/agent/act', json={'key': 'reclaim_leads'},
                      headers=_auth())
    assert res.status_code == 409


# ══════════════════════════════════════════════════════════════
#  السحب نفسه — الحارس
# ══════════════════════════════════════════════════════════════

def test_watchdog_reclaim_does_not_write_in_observe_mode(admin_supabase, monkeypatch):
    """
    الحارس بيحسب الضحايا زي ما هو، بس **مايكتبش**.

    الفحص على الكتابة مش على القيمة المرجّعة: لو رجّعنا ليست فاضية
    والكتابة اتعملت، الاختبار كان هيعدّي والليدز اتسحبت.
    """
    import core
    import lead_watchdog

    _observe()
    monkeypatch.setattr(core, 'db', admin_supabase, raising=False)

    old = '2000-01-01T00:00:00'
    admin_supabase.set_table_default('leads', [{
        'id': 'L1', 'name': 'x', 'assigned_to': 'E1',
        'assigned_at': old, 'last_contact_at': None,
        'last_status_change': None, 'created_at': old,
    }])
    out = lead_watchdog.reclaim_untouched_leads(admin_supabase)
    assert out, 'المفروض يشوف الليد الخامل — المراقبة مش عمى'
    # الفيك بيسجّل `op` مش اسم الجدول — والمسار ده مابيعملش أي
    # `update` غير السحب نفسه، فغياب أي update = مافيش سحب.
    updates = [c for c in admin_supabase.calls() if c.get('op') == 'update']
    assert not updates, 'وضع المراقبة كتب في جدول الليدز'


# ══════════════════════════════════════════════════════════════
#  المفتاح نفسه
# ══════════════════════════════════════════════════════════════

def test_mode_endpoint_rejects_unknown_mode(client, admin_supabase):
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    res = client.post('/api/agent/mode', json={'mode': 'whatever'}, headers=_auth())
    assert res.status_code == 400


def test_mode_endpoint_reports_current_mode(client, admin_supabase):
    _observe()
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    res = client.get('/api/agent/mode', headers=_auth())
    assert res.status_code == 200
    body = json.loads(res.data)['data']
    assert body['mode'] == 'observe'
    assert body['observing'] is True
