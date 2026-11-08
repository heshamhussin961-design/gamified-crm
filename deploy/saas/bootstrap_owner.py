#!/usr/bin/env python3
"""برق — إنشاء أول حساب «مالك» لنسخة شركة جديدة.

بيشتغل جوه كونتينر الشركة (عنده supabase + db من بيئته).
بيعمل مستخدم Supabase Auth + صف في employees بدور owner.
Existing identities are rejected; bootstrap never resets or adopts an account.

الاستخدام (جوه الكونتينر):
    python /app/bootstrap_owner.py <email> --password-stdin "<الاسم الكامل>"
"""
import logging
import sys

import db_client
db_client.init_clients()        # لازم الأول — بيهيّئ supabase + db (app.py بيعمله عند الإقلاع)
from core import db, supabase   # noqa: E402  نفس عملاء التطبيق

log = logging.getLogger('bootstrap_owner')


def main():
    if len(sys.argv) < 4:
        print("Usage: bootstrap_owner.py <email> --password-stdin '<name>'", file=sys.stderr)
        sys.exit(2)
    if sys.argv[2] != '--password-stdin':
        print('Password must be supplied through stdin, not command arguments', file=sys.stderr)
        sys.exit(2)
    email, password, full_name = sys.argv[1].strip().lower(), sys.stdin.readline().rstrip('\r\n'), sys.argv[3]
    if not email or len(password) < 12 or not full_name.strip():
        print('Invalid new-owner fields', file=sys.stderr)
        sys.exit(2)

    # ── 1) حساب الدخول في Supabase (مع التعامل مع إيميل موجود) ──
    user_id = None
    try:
        res = supabase.auth.admin.create_user({
            'email': email, 'password': password, 'email_confirm': True,
            'user_metadata': {'full_name': full_name, 'role': 'owner'},
        })
        user_id = res.user.id
    except Exception as ce:
        log.warning('Owner Auth creation rejected (%s)',type(ce).__name__)
        print('Owner creation rejected; existing accounts were not changed ('+type(ce).__name__+')', file=sys.stderr)
        sys.exit(1)

    # ── 2) صف الموظف (مالك) ──
    emp = {
        'id': user_id, 'email': email, 'full_name': full_name, 'role': 'owner',
        'title': 'مالك النظام', 'level': 1, 'total_xp': 0, 'current_xp': 0,
        'syb_coins': 0, 'total_deals': 0, 'total_leads': 0, 'avatar_color': '#2563EB',
        'stamina': 100, 'max_stamina': 100, 'status': 'working',
    }
    try:
        db.table('employees').insert(emp).execute()
    except Exception as e:
        log.warning('Full owner insert failed (%s); trying required fields', type(e).__name__)
        try:
            db.table('employees').insert({
                'id': user_id, 'email': email, 'full_name': full_name, 'role': 'owner',
            }).execute()
        except Exception:
            log.warning('Required owner fields rejected; confirming persistence before compensation')
            try:
                persisted=db.table('employees').select('id').eq('id',user_id).maybe_single().execute().data
            except Exception:
                log.error('Owner persistence outcome unavailable; preserving identity')
                print('Owner persistence is uncertain; new identity preserved for review',file=sys.stderr)
                sys.exit(1)
            if persisted and str(persisted.get('id'))==str(user_id):
                print(f'OWNER_OK {email}')
                return
            # Only the identity created above, never an existing identity.
            try:supabase.auth.admin.delete_user(user_id)
            except Exception:
                log.error('Cleanup of newly created owner identity failed')
                print('New owner Auth identity requires cleanup; no existing account was changed',file=sys.stderr)
                sys.exit(1)
            print('Owner employee write failed; freshly created Auth identity removed',file=sys.stderr)
            sys.exit(1)

    print(f"OWNER_OK {email}")


if __name__ == '__main__':
    main()
