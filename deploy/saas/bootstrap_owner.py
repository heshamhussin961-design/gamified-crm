#!/usr/bin/env python3
"""برق — إنشاء أول حساب «مالك» لنسخة شركة جديدة.

بيشتغل جوه كونتينر الشركة (عنده supabase + db من بيئته).
بيعمل مستخدم Supabase Auth + صف في employees بدور owner.
idempotent: لو الإيميل موجود بيحدّث الباسورد ويكمّل.

الاستخدام (جوه الكونتينر):
    python /app/bootstrap_owner.py <email> <password> "<الاسم الكامل>"
"""
import logging
import sys

import db_client
db_client.init_clients()        # لازم الأول — بيهيّئ supabase + db (app.py بيعمله عند الإقلاع)
from core import db, supabase   # noqa: E402  نفس عملاء التطبيق

log = logging.getLogger('bootstrap_owner')


def main():
    if len(sys.argv) < 4:
        print("الاستخدام: bootstrap_owner.py <email> <password> '<الاسم>'", file=sys.stderr)
        sys.exit(2)
    email, password, full_name = sys.argv[1].strip().lower(), sys.argv[2], sys.argv[3]

    # ── 1) حساب الدخول في Supabase (مع التعامل مع إيميل موجود) ──
    user_id = None
    try:
        res = supabase.auth.admin.create_user({
            'email': email, 'password': password, 'email_confirm': True,
            'user_metadata': {'full_name': full_name, 'role': 'owner'},
        })
        user_id = res.user.id
    except Exception as ce:
        m = str(ce).lower()
        if any(k in m for k in ('already', 'exists', 'registered')):
            lst = supabase.auth.admin.list_users()
            users = lst if isinstance(lst, list) else (getattr(lst, 'users', None) or [])
            for u in users:
                if (getattr(u, 'email', '') or '').lower() == email:
                    user_id = u.id
                    break
            if user_id:
                supabase.auth.admin.update_user_by_id(user_id, {'password': password})
        if not user_id:
            print(f"فشل إنشاء حساب الدخول: {ce}", file=sys.stderr)
            sys.exit(1)

    # ── 2) صف الموظف (مالك) ──
    emp = {
        'id': user_id, 'email': email, 'full_name': full_name, 'role': 'owner',
        'title': 'مالك النظام', 'level': 1, 'total_xp': 0, 'current_xp': 0,
        'syb_coins': 0, 'total_deals': 0, 'total_leads': 0, 'avatar_color': '#2563EB',
        'stamina': 100, 'max_stamina': 100, 'status': 'working',
    }
    try:
        db.table('employees').upsert(emp).execute()
    except Exception as e:
        log.warning('upsert الموظف الكامل فشل (%s) — بنجرّب الحد الأدنى', e)
        db.table('employees').upsert({
            'id': user_id, 'email': email, 'full_name': full_name, 'role': 'owner',
        }).execute()

    print(f"OWNER_OK {email}")


if __name__ == '__main__':
    main()
