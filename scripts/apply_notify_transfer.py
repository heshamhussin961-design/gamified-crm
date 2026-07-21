#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
تعديلان على الإنتاج:
  1) إشعار للأدمن عند أي أكشن يعمله أي موظف (جرس داخل اللوحة + push، مع كتم بسيط للـ push).
  2) أي موظف يقدر يحوّل الليدز بتاعته لموظف تاني (endpoint آمن يتأكد إن الليد بتاعه).
آمن: نسخ احتياطية + تحقق من المراسي + idempotent. شغّله من جذر المشروع.
"""
import os, sys, time, shutil

APP='app.py'; ADMIN='templates/admin.html'
APP_BLOCK = '# ==================== [إضافة] تحويل الليدز + إشعارات نشاط الموظفين للأدمن ====================\n# (اتضافت في آخر الملف — بتتسجّل تحت gunicorn زي _client_error_log)\n\n@app.route(\'/api/leads/<lead_id>/transfer\', methods=[\'POST\'])\n@require_auth\ndef transfer_lead_secure(lead_id):\n    """تحويل ليد لموظف آخر. الموظف يحوّل ليدزه فقط؛ الأدمن/المانيجر أي ليد."""\n    try:\n        body = request.get_json() or {}\n        to_agent = str(body.get(\'employee_id\') or body.get(\'to_agent_id\') or body.get(\'assigned_to\') or \'\').strip()\n        if not to_agent:\n            return error_response(\'اختر الموظف المستلم\', 400)\n        cur = db.table(\'leads\').select(\'assigned_to, name, phone\').eq(\'id\', lead_id).single().execute()\n        if not cur.data:\n            return error_response(\'الليد غير موجود\', 404)\n        role = (db.table(\'employees\').select(\'role\').eq(\'id\', request.user_id).single().execute().data or {}).get(\'role\')\n        if role not in (\'admin\', \'manager\') and cur.data.get(\'assigned_to\') != request.user_id:\n            return error_response(\'مش مسموح — الليد ده مش مسند ليك\', 403)\n        tgt = db.table(\'employees\').select(\'id, full_name\').eq(\'id\', to_agent).single().execute()\n        if not tgt.data:\n            return error_response(\'الموظف المستلم غير موجود\', 404)\n        db.table(\'leads\').update({\'assigned_to\': to_agent}).eq(\'id\', lead_id).execute()\n        with contextlib.suppress(Exception):\n            _me = db.table(\'employees\').select(\'full_name\').eq(\'id\', request.user_id).single().execute()\n            _frm = (_me.data or {}).get(\'full_name\') or \'موظف\'\n            db.table(\'actions_log\').insert({\n                \'employee_id\': request.user_id, \'lead_id\': lead_id, \'action\': \'lead_transferred\',\n                \'xp_earned\': 0, \'coins_earned\': 0,\n                \'details\': {\'to\': tgt.data.get(\'full_name\'), \'to_id\': to_agent,\n                            \'summary\': \'↪️ {} حوّل الليد لـ {}\'.format(_frm, tgt.data.get(\'full_name\'))},\n                \'ref_type\': \'lead_transfer\',\n            }).execute()\n        with contextlib.suppress(Exception):\n            notify_lead_assigned(to_agent, cur.data.get(\'name\'), cur.data.get(\'phone\'), lead_id)\n        return success_response({\'lead_id\': lead_id, \'assigned_to\': to_agent}, \'تم تحويل الليد ✅\')\n    except Exception as e:\n        return error_response(\'خطأ في التحويل: \' + str(e), 500)\n\n\n# ---- إشعارات: أي أكشن يعمله موظف (مش أدمن) يوصل لكل الأدمنز ----\nimport threading as _th_notify\nimport time as _time_notify\n\n_admin_ids_cache = {\'ids\': [], \'exp\': 0.0}\n_admin_ids_lock = _th_notify.Lock()\n\ndef _notify_admin_ids():\n    now = _time_notify.time()\n    with _admin_ids_lock:\n        if _admin_ids_cache[\'exp\'] > now:\n            return _admin_ids_cache[\'ids\']\n    try:\n        r = db.table(\'employees\').select(\'id\').eq(\'role\', \'admin\').eq(\'is_active\', True).execute()\n        ids = [x[\'id\'] for x in (r.data or [])]\n    except Exception:\n        ids = []\n    with _admin_ids_lock:\n        _admin_ids_cache[\'ids\'] = ids\n        _admin_ids_cache[\'exp\'] = now + 300\n    return ids\n\n_act_role_cache = {}\n\ndef _notify_actor(uid):\n    now = _time_notify.time()\n    e = _act_role_cache.get(uid)\n    if e and e[1] > now:\n        return e[0]\n    try:\n        r = db.table(\'employees\').select(\'role, full_name\').eq(\'id\', uid).single().execute()\n        role = (r.data or {}).get(\'role\')\n        nm = (r.data or {}).get(\'full_name\') or \'موظف\'\n    except Exception:\n        role, nm = None, \'موظف\'\n    _act_role_cache[uid] = ((role, nm), now + 120)\n    return (role, nm)\n\n_ACT_LABELS = [\n    (re.compile(r\'/api/leads/[^/]+/transfer\'), \'حوّل ليد لموظف\'),\n    (re.compile(r\'/api/leads/[^/]+/status\'), \'غيّر حالة ليد\'),\n    (re.compile(r\'/api/leads/[^/]+/note\'), \'أضاف ملاحظة على ليد\'),\n    (re.compile(r\'/api/leads/[^/]+/assign\'), \'أعاد تعيين ليد\'),\n    (re.compile(r\'/api/leads/[^/]+/call\'), \'سجّل مكالمة\'),\n    (re.compile(r\'/api/leads/[^/]+/whatsapp\'), \'بعت واتساب\'),\n    (re.compile(r\'/api/leads/[^/]+/message\'), \'بعت رسالة\'),\n    (re.compile(r\'/api/leads/[^/]+/followup\'), \'حدّد متابعة لليد\'),\n    (re.compile(r\'/api/leads/[^/]+$\'), \'عدّل بيانات ليد\'),\n    (re.compile(r\'/api/leads$\'), \'أضاف ليد جديد\'),\n    (re.compile(r\'/api/deals\'), \'سجّل صفقة\'),\n    (re.compile(r\'/api/owners\'), \'عدّل بيانات مالك\'),\n    (re.compile(r\'/api/listings\'), \'عدّل عقار\'),\n    (re.compile(r\'/api/transactions\'), \'عدّل معاملة\'),\n    (re.compile(r\'/api/tasks\'), \'حدّث مهمة\'),\n    (re.compile(r\'/api/documents\'), \'رفع مستند\'),\n]\n\ndef _notify_label(path, method):\n    for rx, lbl in _ACT_LABELS:\n        if rx.search(path):\n            return lbl\n    verb = {\'POST\': \'أضاف\', \'PATCH\': \'عدّل\', \'PUT\': \'عدّل\', \'DELETE\': \'حذف\'}.get(method, \'نفّذ إجراء\')\n    return verb + \' (\' + path.replace(\'/api/\', \'\') + \')\'\n\n_ACT_DENY = re.compile(r\'/(lock|unlock|position|presence|heartbeat|keepalive|notifications|high[-_]?five|stamina|typing|ping|seen|read|_clientlog)\\b\')\n_admin_push_throttle = {}\n_ADMIN_PUSH_MIN_GAP = 10\n\ndef _notify_admins_action(uid, actor, method, path):\n    try:\n        admins = [a for a in _notify_admin_ids() if a != uid]\n        if not admins:\n            return\n        msg = actor + \': \' + _notify_label(path, method)\n        rows = [{\'employee_id\': a, \'event_type\': \'employee_action\', \'title\': \'نشاط موظف\',\n                 \'message\': msg, \'icon\': \'🔔\', \'is_public\': False,\n                 \'metadata\': {\'path\': path, \'method\': method, \'actor_id\': uid}} for a in admins]\n        with contextlib.suppress(Exception):\n            db.table(\'activity_feed\').insert(rows).execute()\n        now = _time_notify.time()\n        for a in admins:\n            if now - _admin_push_throttle.get(a, 0) >= _ADMIN_PUSH_MIN_GAP:\n                _admin_push_throttle[a] = now\n                with contextlib.suppress(Exception):\n                    send_push_to_employee(a, \'🔔 نشاط موظف\', msg, \'/admin\')\n    except Exception:\n        pass\n\n@app.after_request\ndef _admin_action_notify(response):\n    try:\n        if request.method in (\'GET\', \'HEAD\', \'OPTIONS\'):\n            return response\n        uid = getattr(request, \'user_id\', None)\n        if not uid or response.status_code >= 400:\n            return response\n        path = request.path\n        if not path.startswith(\'/api/\') or _ACT_DENY.search(path):\n            return response\n        role, actor = _notify_actor(uid)\n        if role == \'admin\':\n            return response\n        _th_notify.Thread(target=_notify_admins_action, args=(uid, actor, request.method, path), daemon=True).start()\n    except Exception:\n        pass\n    return response\n'
def die(m): print("❌ "+m); sys.exit(1)
if not os.path.exists(APP): die("شغّل السكريبت من جذر المشروع (/root/gamified-crm).")

# ============ 1) app.py: append backend block ============
a=open(APP,encoding='utf-8').read()
if '_admin_action_notify' in a and 'transfer_lead_secure' in a:
    print("ℹ️ app.py: التعديلات متطبّقة قبل كده — تخطّي.")
else:
    for anchor in ["def notify_lead_assigned","def send_push_to_employee","def require_auth","def success_response"]:
        if anchor not in a: die(f"app.py: مرساة {anchor} مش موجودة — نسخة مختلفة عن الإنتاج.")
    shutil.copy(APP, APP+'.bak.'+time.strftime('%Y%m%d-%H%M%S'))
    a=a.rstrip()+"\n\n"+APP_BLOCK+"\n"
    open(APP,'w',encoding='utf-8').write(a)
    # فحص إنه بيتكومبايل
    import py_compile
    try:
        py_compile.compile(APP, doraise=True)
    except Exception as e:
        die("app.py مابيكومبايلش بعد التعديل: "+str(e))
    print("✅ app.py: اتضاف endpoint التحويل + إشعارات الأدمن (نسخة احتياطية .bak).")

# ============ 2) admin.html: reuse reassign modal, point to secure transfer ============
if not os.path.exists(ADMIN): die("مش لاقي templates/admin.html")
h=open(ADMIN,encoding='utf-8').read()
if '/api/leads/${reassignLeadId}/transfer' in h:
    print("ℹ️ admin.html: متطبّق قبل كده — تخطّي.")
else:
    edits=[
      ("    const data = await api('/api/manager/dashboard');\n    const members = data.members || [];",
       "    const data = await api('/api/employees/names');\n    const members = data.employees || [];"),
      ("await api(`/api/leads/${reassignLeadId}/assign`, { method: 'POST', body: { employee_id } });",
       "await api(`/api/leads/${reassignLeadId}/transfer`, { method: 'POST', body: { employee_id } });"),
      ('<button onclick="openReassign(ldCurrentId)" class="btn btn-secondary w-full" style="justify-content: flex-start;"><span>🔄</span><span>إعادة تعيين</span></button>',
       '<button onclick="openReassign(ldCurrentId)" class="btn btn-secondary w-full" style="justify-content: flex-start;"><span>↪️</span><span>تحويل لموظف</span></button>'),
      ('<button onclick="openReassign(\'${l.id}\')" class="btn btn-ghost btn-sm" title="إعادة تعيين">🔄</button>',
       '<button onclick="openReassign(\'${l.id}\')" class="btn btn-ghost btn-sm" title="تحويل لموظف">↪️</button>'),
    ]
    for old,new in edits:
        if old not in h: die("admin.html: مرساة مش موجودة:\n"+old[:80])
    shutil.copy(ADMIN, ADMIN+'.bak.'+time.strftime('%Y%m%d-%H%M%S'))
    for old,new in edits:
        h=h.replace(old,new,1)
    open(ADMIN,'w',encoding='utf-8').write(h)
    print("✅ admin.html: زرار التحويل بقى آمن ويشتغل للموظفين (نسخة احتياطية .bak).")

print("\nتم. اعمل ريستارت:  systemctl restart alsaeb-crm")
