"""
الحضور والانصراف

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import hmac
import math
import os
from datetime import datetime, timedelta

from flask import (
    Blueprint,  # noqa: F401
    request,
)

from core import (
    _env_num,
    check_role,
    db,
    error_response,
    fire_webhooks,
    get_power_hour_multiplier,
    logger,
    quiet,
    rate_limit,
    success_response,
)

bp = Blueprint('attendance', __name__)

# ⚠️ إعدادات الموقع و`haversine_m` اتنقلوا من `app.py` مع القسم:
# الحضور هو المستهلك الوحيد ليهم في النظام كله.
# ==================== GPS / Geofence Config ====================
OFFICE_LAT = _env_num('OFFICE_LAT', 0.0, float)
OFFICE_LNG = _env_num('OFFICE_LNG', 0.0, float)
OFFICE_RADIUS_M = _env_num('OFFICE_RADIUS_METERS', 200, int)
REQUIRE_GPS_CHECKIN = os.getenv('REQUIRE_GPS_CHECKIN', 'false').split('#', 1)[0].strip().lower() == 'true'
# أقصى دقة (نصف قطر الخطأ بالمتر) نقبلها؛ القراءة الأسوأ من كده تُعتبر غير موثوقة
GPS_MAX_ACCURACY_M = _env_num('GPS_MAX_ACCURACY_METERS', 150, int)


# ─── Haversine distance (metres) between two lat/lng points ───
def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    R = 6_371_000  # Earth radius in metres
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

@bp.route('/api/attendance/checkin', methods=['POST'])
@rate_limit('attendance', max_per_min=5)
def attendance_checkin():
    """تسجيل حضور الموظف — مرة واحدة في اليوم (مع GPS اختياري)"""
    try:
        user_id = request.user_id
        today = datetime.utcnow().strftime('%Y-%m-%d')
        body = request.json or {}

        # ── GPS verification (privacy-first: نتحقق من داخل/خارج المكتب فقط، بدون تخزين الإحداثيات) ──
        lat = body.get('latitude')
        lng = body.get('longitude')
        accuracy = body.get('accuracy')          # دقة القراءة بالمتر (من المتصفح)
        gps_verified = False
        gps_distance_m = None
        gps_accuracy_m = None
        # location_status: in_office | outside_office | no_gps | gps_weak
        location_status = 'no_gps'

        try:
            gps_accuracy_m = round(float(accuracy), 1) if accuracy is not None else None
        except (TypeError, ValueError):
            gps_accuracy_m = None

        has_fix = lat is not None and lng is not None
        office_set = bool(OFFICE_LAT and OFFICE_LNG)

        if has_fix and office_set:
            # نرفض القراءة لو دقتها أسوأ من الحد المسموح (عشان ما نتهم حد غلط إنه برّه)
            if gps_accuracy_m is not None and gps_accuracy_m > GPS_MAX_ACCURACY_M:
                location_status = 'gps_weak'
            else:
                gps_distance_m = round(haversine_m(float(lat), float(lng), OFFICE_LAT, OFFICE_LNG), 1)
                # نسامح بهامش الدقة: المسافة الفعلية ممكن تقل بمقدار دقة القراءة
                effective_distance = gps_distance_m - (gps_accuracy_m or 0)
                gps_verified = effective_distance <= OFFICE_RADIUS_M
                location_status = 'in_office' if gps_verified else 'outside_office'

        # لو الـ GPS إجباري — لازم يكون جوه المكتب فعلاً
        if REQUIRE_GPS_CHECKIN:
            if location_status == 'outside_office':
                return error_response(
                    f'🚫 إنت مش في المكتب! المسافة {int(gps_distance_m)} متر والمسموح {OFFICE_RADIUS_M} متر — تعالى المكتب وسجّل من هناك', 403
                )
            if not has_fix:
                return error_response(
                    '📍 لازم تفعّل الموقع (GPS) عشان تسجّل حضور — التسجيل من المكتب بس', 403
                )
            if location_status == 'gps_weak':
                return error_response(
                    '📍 إشارة الموقع ضعيفة — اطلع لمكان مكشوف وحاول تاني', 403
                )
            if not office_set:
                return error_response(
                    '⚙️ إحداثيات المكتب مش متظبطة — كلّم الأدمن', 500
                )

        # تحقق إن ما سجلش حضور النهاردة
        existing = db.table('attendance').select('id') \
            .eq('employee_id', user_id).eq('date', today).execute()
        if existing.data:
            return error_response('أنت سجلت حضور النهاردة بالفعل', 409)

        # سجل الحضور (مع احتساب التأخير بتوقيت المكتب المحلي)
        _now_att = datetime.utcnow()
        _tz_off = _env_num('WORK_TZ_OFFSET', 4, float)
        _st_h = _env_num('WORK_START_HOUR', 9, int)
        _st_m = _env_num('WORK_START_MIN', 0, int)
        _grace = _env_num('WORK_LATE_GRACE_MIN', 30, int)
        _local_att = _now_att + timedelta(hours=_tz_off)
        _late_limit = _st_h * 60 + _st_m + _grace
        _att_status = 'late' if (_local_att.hour * 60 + _local_att.minute) > _late_limit else 'present'
        row = {
            'employee_id': user_id,
            'date': today,
            'check_in': _now_att.isoformat(),
            'status': _att_status,
        }
        # GPS fields — نخزّن النتيجة فقط (داخل/خارج + المسافة + الدقة)، مش الإحداثيات نفسها
        gps_fields = {
            'gps_verified': gps_verified,
            'location_status': location_status,
        }
        if gps_distance_m is not None:
            gps_fields['gps_distance_m'] = gps_distance_m
        if gps_accuracy_m is not None:
            gps_fields['gps_accuracy_m'] = gps_accuracy_m

        record = None
        # نحاول بكل الأعمدة، وننزل تدريجياً لو بعض الأعمدة مش موجودة في الـ schema
        for fields in (gps_fields,
                       {'gps_verified': gps_verified, 'gps_distance_m': gps_distance_m},
                       {}):
            try:
                record = db.table('attendance').insert({**row, **{k: v for k, v in fields.items() if v is not None}}).execute()
                break
            except Exception:
                record = None
                continue
        if record is None:
            record = db.table('attendance').insert(row).execute()

        # 🎮 أدي XP للحضور
        ph_mult = get_power_hour_multiplier()
        xp = int(20 * ph_mult)
        coins = int(5 * ph_mult)
        with quiet():
            db.rpc('award_xp_and_coins', {
                'p_employee_id': user_id,
                'p_xp': xp,
                'p_coins': coins,
                'p_reason': 'تسجيل حضور',
                'p_ref_type': 'action',
            }).execute()

        # سجل الأكشن
        with quiet():
            db.table('actions_log').insert({
                'employee_id': user_id,
                'action': 'check_in',
                'xp_earned': xp,
                'coins_earned': coins,
                'details': {'date': today}
            }).execute()

        with quiet():
            fire_webhooks('employee_checkin', {
                'employee_id': user_id, 'date': today,
                'gps_verified': gps_verified, 'location_status': location_status,
                'gps_distance_m': gps_distance_m,
            })

        # 🚨 إنذار «خارج المكتب» — يُطلق فقط لو الموظف سجّل وهو مش متأكد إنه بالمكتب.
        #     ملاحظة خصوصية: الإنذار بيحمل النتيجة (خارج/بدون GPS) + المسافة التقريبية فقط،
        #     ومش بيحمل إحداثيات الموظف الفعلية إطلاقاً.
        if location_status != 'in_office':
            emp_name = None
            with quiet():
                emp_row = db.table('employees').select('full_name').eq('id', user_id).limit(1).execute()
                if emp_row.data:
                    emp_name = emp_row.data[0].get('full_name')
            reason = {
                'outside_office': 'سجّل حضور وهو خارج نطاق المكتب',
                'no_gps': 'سجّل حضور بدون تفعيل تحديد الموقع',
                'gps_weak': 'سجّل حضور وإشارة الموقع ضعيفة/غير موثوقة',
            }.get(location_status, 'حضور بموقع غير مؤكَّد')
            with quiet():
                fire_webhooks('employee_outside_office', {
                    'employee_id': user_id,
                    'employee_name': emp_name,
                    'date': today,
                    'location_status': location_status,
                    'reason': reason,
                    # مسافة تقريبية فقط لو متاحة — بدون أي إحداثيات
                    'approx_distance_m': int(gps_distance_m) if gps_distance_m is not None else None,
                    'gps_accuracy_m': gps_accuracy_m,
                })

        return success_response({
            'attendance': record.data[0] if record.data else None,
            'xp_earned': xp,
            'coins_earned': coins,
            'gps_verified': gps_verified,
            'location_status': location_status,
            'gps_distance_m': gps_distance_m,
        }, 'تم تسجيل الحضور بنجاح ✅')
    except Exception as e:
        if 'attendance' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return error_response('جدول الحضور لسه ما اتعمل — شغّل schema_complete.sql في Supabase', 503)
        return error_response(f'خطأ في تسجيل الحضور: {str(e)}', 500)


@bp.route('/api/attendance/auto-checkout', methods=['POST'])
def attendance_auto_checkout():
    """خروج تلقائي لأي حد نسي يسجّل انصراف — بيتنده من الكرون بعد نهاية الدوام.
    محمي بـ CRON_SECRET (X-Cron-Secret)."""
    secret = os.getenv('CRON_SECRET', '')
    if not secret:
        return error_response('CRON_SECRET غير مضبوط', 400)
    if request.headers.get('X-Cron-Secret', '') != secret:
        return error_response('forbidden', 403)
    try:
        _tz_off = _env_num('WORK_TZ_OFFSET', 4, float)
        _end_h = _env_num('WORK_END_HOUR', 18, int)
        _end_m = _env_num('WORK_END_MIN', 0, int)

        now_utc = datetime.utcnow()
        local_now = now_utc + timedelta(hours=_tz_off)
        today = local_now.date().isoformat()

        # وقت نهاية الدوام بالـ UTC (عشان نحسب الساعات صح)
        end_local = local_now.replace(hour=_end_h, minute=_end_m, second=0, microsecond=0)
        end_utc = end_local - timedelta(hours=_tz_off)

        rows = db.table('attendance').select('id, employee_id, check_in') \
            .eq('date', today).is_('check_out', 'null').execute()

        closed = 0
        for rec in (rows.data or []):
            try:
                ci = rec.get('check_in')
                if not ci:
                    continue
                ci_dt = datetime.fromisoformat(str(ci).replace('Z', '+00:00')).replace(tzinfo=None)
                hours = round(max((end_utc - ci_dt).total_seconds() / 3600, 0), 2)
                db.table('attendance').update({
                    'check_out': end_utc.isoformat(),
                    'hours_worked': hours,
                    'notes': 'خروج تلقائي — الموظف مسجّلش انصراف',
                }).eq('id', rec['id']).execute()
                closed += 1
            except Exception:
                logger.debug('عطل مكتوم في app.py:7318', exc_info=True)
                continue

        return success_response({'closed': closed, 'date': today})
    except Exception as e:
        return error_response(f'خطأ في الخروج التلقائي: {str(e)}', 500)


@bp.route('/api/attendance/checkout', methods=['POST'])
@rate_limit('attendance', max_per_min=5)
def attendance_checkout():
    """تسجيل انصراف الموظف"""
    try:
        user_id = request.user_id
        today = datetime.utcnow().strftime('%Y-%m-%d')

        # لازم يكون سجل حضور الأول
        existing = db.table('attendance').select('*') \
            .eq('employee_id', user_id).eq('date', today).execute()
        if not existing.data:
            return error_response('لازم تسجل حضور الأول', 400)

        record = existing.data[0]
        if record.get('check_out'):
            return error_response('أنت سجلت انصراف النهاردة بالفعل', 409)

        # حساب ساعات العمل
        ci_str = record['check_in'].replace('Z', '').replace('+00:00', '')
        check_in_time = datetime.strptime(ci_str[:19], '%Y-%m-%dT%H:%M:%S')
        now = datetime.utcnow()
        hours_worked = round((now - check_in_time).total_seconds() / 3600, 2)

        # سجل الانصراف
        updated = db.table('attendance').update({
            'check_out': now.isoformat(),
            'hours_worked': hours_worked
        }).eq('id', record['id']).execute()

        # 🎮 XP إضافي لو اشتغل أكتر من 6 ساعات
        bonus_xp = 0
        bonus_coins = 0
        if hours_worked >= 6:
            ph_mult = get_power_hour_multiplier()
            bonus_xp = int(30 * ph_mult)
            bonus_coins = int(10 * ph_mult)
            with quiet():
                db.rpc('award_xp_and_coins', {
                    'p_employee_id': user_id,
                    'p_xp': bonus_xp,
                    'p_coins': bonus_coins,
                    'p_reason': f'يوم عمل كامل ({hours_worked:.1f} ساعة)',
                    'p_ref_type': 'action',
                }).execute()

        with quiet():
            db.table('actions_log').insert({
                'employee_id': user_id,
                'action': 'check_out',
                'xp_earned': bonus_xp,
                'coins_earned': bonus_coins,
                'details': {'date': today, 'hours_worked': hours_worked}
            }).execute()

        return success_response({
            'attendance': updated.data[0] if updated.data else None,
            'hours_worked': hours_worked,
            'bonus_xp': bonus_xp,
            'bonus_coins': bonus_coins
        }, f'تم تسجيل الانصراف — اشتغلت {hours_worked:.1f} ساعة 👋')
    except Exception as e:
        if 'attendance' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return error_response('جدول الحضور لسه ما اتعمل — شغّل schema_complete.sql في Supabase', 503)
        return error_response(f'خطأ في تسجيل الانصراف: {str(e)}', 500)


@bp.route('/api/attendance/status', methods=['GET'])
@rate_limit('attendance_status', max_per_min=30)
def attendance_status():
    """حالة حضور الموظف النهاردة"""
    try:
        user_id = request.user_id
        today = datetime.utcnow().strftime('%Y-%m-%d')

        record = db.table('attendance').select('*') \
            .eq('employee_id', user_id).eq('date', today).execute()

        if not record.data:
            return success_response({'status': 'not_checked_in', 'record': None})

        rec = record.data[0]
        if rec.get('check_out'):
            return success_response({'status': 'checked_out', 'record': rec})
        return success_response({'status': 'checked_in', 'record': rec})
    except Exception:
        return success_response({'status': 'not_checked_in', 'record': None})


@bp.route('/api/attendance/history', methods=['GET'])
@rate_limit('attendance_history', max_per_min=15)
def attendance_history():
    """سجل حضور الموظف آخر 30 يوم"""
    try:
        user_id = request.user_id
        limit = min(int(request.args.get('limit', 30)), 90)

        records = db.table('attendance').select('*') \
            .eq('employee_id', user_id) \
            .order('date', desc=True) \
            .limit(limit).execute()

        return success_response({'history': records.data})
    except Exception:
        return success_response({'history': []})


@bp.route('/api/admin/attendance', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_attendance():
    """سجل حضور كل الموظفين (للأدمن)"""
    try:
        date = request.args.get('date', datetime.utcnow().strftime('%Y-%m-%d'))

        records = db.table('attendance').select(
            '*, employees(full_name, email, role, avatar_color)'
        ).eq('date', date).order('check_in', desc=True).execute()

        return success_response({'date': date, 'records': records.data})
    except Exception:
        return success_response({'date': request.args.get('date', ''), 'records': []})


@bp.route('/api/admin/attendance/employee/<emp_id>', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_employee_attendance(emp_id):
    """سجل حضور موظف معيّن بالتواريخ (للأدمن)"""
    try:
        limit = min(int(request.args.get('limit', 60)), 180)
        records = db.table('attendance').select(
            '*, employees(full_name, email, role, avatar_color)'
        ).eq('employee_id', emp_id).order('date', desc=True).limit(limit).execute()
        return success_response({'employee_id': emp_id, 'history': records.data})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/admin/attendance/office', methods=['GET', 'POST'])
@check_role(['admin'])
def attendance_office():
    """إعدادات الـ GPS للمكتب — GET يجيب الإحداثيات، POST يحفظها"""
    global OFFICE_LAT, OFFICE_LNG, OFFICE_RADIUS_M, REQUIRE_GPS_CHECKIN
    if request.method == 'GET':
        return success_response({
            'lat': OFFICE_LAT,
            'lng': OFFICE_LNG,
            'radius_m': OFFICE_RADIUS_M,
            'require_gps': REQUIRE_GPS_CHECKIN,
            'configured': bool(OFFICE_LAT and OFFICE_LNG),
        })
    # POST — إعادة إعداد (بيحدّث .env الـ runtime فقط — للحفظ الدائم عدّل .env يدوياً)
    data = request.json or {}
    if 'lat' in data:
        OFFICE_LAT = float(data['lat'])
        os.environ['OFFICE_LAT'] = str(OFFICE_LAT)
    if 'lng' in data:
        OFFICE_LNG = float(data['lng'])
        os.environ['OFFICE_LNG'] = str(OFFICE_LNG)
    if 'radius_m' in data:
        OFFICE_RADIUS_M = int(data['radius_m'])
        os.environ['OFFICE_RADIUS_METERS'] = str(OFFICE_RADIUS_M)
    if 'require_gps' in data:
        REQUIRE_GPS_CHECKIN = bool(data['require_gps'])
        os.environ['REQUIRE_GPS_CHECKIN'] = 'true' if REQUIRE_GPS_CHECKIN else 'false'
    return success_response({
        'lat': OFFICE_LAT, 'lng': OFFICE_LNG,
        'radius_m': OFFICE_RADIUS_M, 'require_gps': REQUIRE_GPS_CHECKIN,
    }, 'تم حفظ إعدادات GPS ✅')


@bp.route('/api/admin/attendance/monthly', methods=['GET'])
@check_role(['admin', 'manager'])
def attendance_monthly():
    """تقرير الحضور الشهري لكل موظف"""
    try:
        year = int(request.args.get('year', datetime.utcnow().year))
        month = int(request.args.get('month', datetime.utcnow().month))
        from_date = f'{year}-{month:02d}-01'
        # آخر يوم في الشهر
        to_date = f'{year + 1}-01-01' if month == 12 else f'{year}-{month + 1:02d}-01'

        records = db.table('attendance').select(
            '*, employees(full_name, email, role, avatar_color)'
        ).gte('date', from_date).lt('date', to_date).execute()

        # تجميع per employee
        emp_map: dict = {}
        for r in (records.data or []):
            eid = r['employee_id']
            if eid not in emp_map:
                emp_map[eid] = {
                    'employee_id': eid,
                    'full_name': (r.get('employees') or {}).get('full_name', ''),
                    'email': (r.get('employees') or {}).get('email', ''),
                    'role': (r.get('employees') or {}).get('role', ''),
                    'avatar_color': (r.get('employees') or {}).get('avatar_color', '#00e5ff'),
                    'days_present': 0, 'days_late': 0, 'days_absent': 0,
                    'total_hours': 0.0, 'avg_checkin': [], 'avg_checkout': [],
                    'days_checked_out': 0,
                    'gps_verified_count': 0,
                }
            e = emp_map[eid]
            status = r.get('status', 'present')
            if status in ('present', 'remote'):
                e['days_present'] += 1
            elif status == 'late':
                e['days_late'] += 1
            elif status == 'absent':
                e['days_absent'] += 1
            e['total_hours'] = round(e['total_hours'] + float(r.get('hours_worked') or 0), 2)
            if r.get('gps_verified'):
                e['gps_verified_count'] += 1
            if r.get('check_in'):
                with quiet():
                    t = datetime.fromisoformat(r['check_in'].replace('Z', ''))
                    e['avg_checkin'].append(t.hour * 60 + t.minute)
            if r.get('check_out'):
                e['days_checked_out'] += 1
                with quiet():
                    to = datetime.fromisoformat(r['check_out'].replace('Z', ''))
                    e['avg_checkout'].append(to.hour * 60 + to.minute)

        # حساب متوسط وقت الحضور
        summary = []
        for e in emp_map.values():
            if e['avg_checkin']:
                avg_min = int(sum(e['avg_checkin']) / len(e['avg_checkin']))
                e['avg_checkin_time'] = f'{avg_min // 60:02d}:{avg_min % 60:02d}'
            else:
                e['avg_checkin_time'] = '—'
            del e['avg_checkin']
            if e['avg_checkout']:
                ao = int(sum(e['avg_checkout']) / len(e['avg_checkout']))
                e['avg_checkout_time'] = f'{ao // 60:02d}:{ao % 60:02d}'
            else:
                e['avg_checkout_time'] = '—'
            del e['avg_checkout']
            summary.append(e)

        summary.sort(key=lambda x: x['days_present'], reverse=True)
        return success_response({
            'year': year, 'month': month,
            'from_date': from_date, 'to_date': to_date,
            'summary': summary,
        })
    except Exception as e:
        return success_response({
            'year': int(request.args.get('year', datetime.utcnow().year)),
            'month': int(request.args.get('month', datetime.utcnow().month)),
            'from_date': '', 'to_date': '',
            'summary': [],
        })


@bp.route('/api/internal/checkout-reminder', methods=['POST'])
def internal_checkout_reminder():
    """Auto checkout reminder for employees who checked in but not out today."""
    import fcm
    # ⚠️ كان `open('/root/gamified-crm/.internal_token')` — مسار
    # مطلق مكتوب في الكود، بيتقرا من القرص **في كل طلب** على مسار
    # مفتوح على النت. تلات مشاكل:
    #   • بيربط الكود بمكان نشر واحد (بيفشل في دوكر وفي التطوير)
    #   • قراية قرص لكل طلب غير موثّق = ناقل ضغط رخيص
    #   • المقارنة بـ`!=` مش ثابتة الزمن
    #
    # `INTERNAL_TOKEN` من البيئة هو الأصل، والملف باقي كاحتياطي
    # للنشر الحالي. المسار بقى قابل للضبط بدل ما يكون مثبّت.
    _secret = os.getenv('INTERNAL_TOKEN', '').strip()
    if not _secret:
        _token_file = os.getenv('INTERNAL_TOKEN_FILE',
                                '/root/gamified-crm/.internal_token')
        with quiet('قراءة ملف التوكن الداخلي', level='debug'), \
                open(_token_file) as _f:
            _secret = _f.read().strip()
    if not _secret:
        logger.error('INTERNAL_TOKEN مش متظبط — المسار %s مقفول',
                     request.path)
        return error_response('forbidden', 403)
    if not hmac.compare_digest(
            request.headers.get('X-Internal-Token', ''), _secret):
        return error_response('forbidden', 403)
    dry = request.args.get('dry') == '1'
    today = request.args.get('date') or datetime.utcnow().strftime('%Y-%m-%d')
    reminded = 0
    names = []
    try:
        rows = db.table('attendance').select('employee_id, check_in, check_out, employees(full_name)').eq('date', today).execute()
        for r in (rows.data or []):
            if not r.get('check_in') or r.get('check_out'):
                continue
            eid = r.get('employee_id')
            if not eid:
                continue
            names.append(((r.get('employees') or {}).get('full_name')) or eid)
            reminded += 1
            if dry:
                continue
            with quiet():
                db.table('activity_feed').insert({
                    'employee_id': eid,
                    'event_type': 'checkout_reminder',
                    'title': '⏰ متنساش تسجّل انصرافك',
                    'message': 'سجّلت حضور النهاردة ولسه ماسجّلتش انصراف، افتح التطبيق وسجّل انصرافك.',
                    'icon': '⏰',
                    'is_public': False,
                    'metadata': {'kind': 'checkout_reminder', 'date': today},
                }).execute()
            with quiet():
                _tks = db.table('device_tokens').select('token').eq('employee_id', eid).execute()
                _tl = [t['token'] for t in (_tks.data or []) if t.get('token')]
                if _tl:
                    fcm.send_fcm(_tl, '⏰ تذكير انصراف', 'متنساش تسجّل انصرافك النهاردة قبل ما تمشي.', {'type': 'checkout_reminder'})
        return success_response({'reminded': reminded, 'dry': dry, 'names': names, 'date': today})
    except Exception as e:
        return error_response('error: ' + str(e), 500)
