"""الجلسة في Cookie محمية (HttpOnly) بدل localStorage — تقرير المراجعة ٥ أكتوبر ٢٠٢٦.

⚠️ المشكلة: واجهة /app كانت شايلة الـaccess token والـrefresh token في
localStorage، يعني أي جافاسكربت على نفس الدومين (لو حصل XSS في أي يوم)
يقدر يقراهم ويبعتهم برّه ويفضل داخل باسم الموظف لحد ما الـrefresh يموت.

دلوقتي السيرفر هو اللي بيكلّم Supabase Auth، والتوكنات بتتحط في Cookie:
  • HttpOnly  — الجافاسكربت مايقدرش يقراها خالص
  • Secure + __Host- — https بس، ومن نفس الدومين بالظبط
  • SameSite=Lax — مابتتبعتش مع طلبات مواقع تانية (POST)، وفوقها حارس
    الـCSRF في app.py بيطلب X-Requested-With لأي طلب كتابة من غير Authorization.

الـBearer لسه شغّال (الواجهة القديمة /admin والتطبيق والكرون) — ده مسار
إضافي مش بديل، فمحدش بيتقفل بره بسبب النقلة.

الكلام مع Supabase بـREST مباشر (مش عميل supabase-py المشترك) لأن العميل
المشترك بيحفظ «جلسة حالية» جوّاه — طلبين في نفس اللحظة من موظفين مختلفين
كانوا هيخبطوا في بعض.
"""
import os

import requests
from flask import Blueprint, jsonify, make_response, request

from core import _ip_rate_ok, error_response, logger, success_response

bp = Blueprint('auth_session', __name__)

AT = '__Host-sa_at'       # access token (ساعة)
RT = '__Host-sa_rt'       # refresh token
MFA = '__Host-sa_mfa'     # توكن مستوى كلمة السر بس، مستني كود 2FA (٥ دقايق)
FLAG = 'sa_li'            # مش سري: الواجهة بتعرف منه إن فيه جلسة (من غير ما تشوف التوكن)
_RT_AGE = 30 * 24 * 3600
_TIMEOUT = 15


def _gotrue(path, body=None, token=None, method='POST'):
    url = (os.getenv('SUPABASE_URL') or '').rstrip('/') + '/auth/v1' + path
    h = {'apikey': os.getenv('SUPABASE_ANON_KEY', ''), 'Content-Type': 'application/json'}
    if token:
        h['Authorization'] = f'Bearer {token}'
    r = requests.request(method, url, json=body, headers=h, timeout=_TIMEOUT)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {}


def _set_session(resp, s):
    """يحط توكنات جلسة Supabase في الكوكيز."""
    import core
    if core.BARQ_REQUIRE_MFA and core._jwt_aal(s.get('access_token') or '') != 'aal2':
        return error_response(core.MFA_REQUIRED_MSG, 401)
    exp = int(s.get('expires_in') or 3600)
    resp.set_cookie(AT, s['access_token'], max_age=exp, secure=True, httponly=True, samesite='Lax', path='/')
    resp.set_cookie(RT, s['refresh_token'], max_age=_RT_AGE, secure=True, httponly=True, samesite='Lax', path='/')
    resp.set_cookie(FLAG, '1', max_age=_RT_AGE, secure=True, httponly=False, samesite='Lax', path='/')
    resp.delete_cookie(MFA, path='/', secure=True, samesite='Lax')
    return resp


def _clear(resp):
    for c in (AT, RT, MFA, FLAG):
        resp.delete_cookie(c, path='/', secure=True, samesite='Lax')
    return resp


def _verified_factor(access_token):
    code, user = _gotrue('/user', token=access_token, method='GET')
    if code != 200:
        return None
    for f in user.get('factors') or []:
        if f.get('status') == 'verified' and f.get('factor_type') == 'totp':
            return f.get('id')
    return None


@bp.route('/api/auth/login', methods=['POST'])
def auth_login():
    """إيميل + باسورد → كوكيز. لو الحساب عليه 2FA: {mfa_required} والكود في /api/auth/mfa."""
    if not _ip_rate_ok('auth_login', max_per_min=10):
        return error_response('محاولات كتير — استنى دقيقة وجرّب تاني', 429)
    b = request.get_json() or {}
    email, pw = (b.get('email') or '').strip().lower(), b.get('password') or ''
    if not email or not pw:
        return error_response('اكتب الإيميل والباسورد', 400)
    code, s = _gotrue('/token?grant_type=password', {'email': email, 'password': pw})
    if code != 200 or not s.get('access_token'):
        logger.info('دخول فاشل: %s', email[:3] + '***')
        return error_response('الإيميل أو الباسورد غلط', 401)
    fid = _verified_factor(s['access_token'])
    if fid:
        resp = make_response(jsonify({'status': 'success', 'data': {'mfa_required': True}}))
        resp.set_cookie(MFA, s['access_token'], max_age=300, secure=True, httponly=True, samesite='Lax', path='/')
        return resp
    return _set_session(make_response(jsonify({'status': 'success', 'data': {'ok': True}})), s)


@bp.route('/api/auth/mfa', methods=['POST'])
def auth_mfa():
    """كود الـ2FA (٦ أرقام) بعد الدخول بالباسورد."""
    if not _ip_rate_ok('auth_mfa', max_per_min=10):
        return error_response('محاولات كتير — استنى دقيقة', 429)
    pending = request.cookies.get(MFA)
    code_in = ''.join(ch for ch in str((request.get_json() or {}).get('code') or '') if ch.isdigit())
    if not pending:
        return error_response('الجلسة خلصت — ادخل بالباسورد تاني', 401)
    fid = _verified_factor(pending)
    if not fid or len(code_in) != 6:
        return error_response('الكود غلط', 400)
    c1, ch = _gotrue(f'/factors/{fid}/challenge', {}, token=pending)
    if c1 != 200:
        return error_response('ماقدرتش أتحقق دلوقتي — جرّب تاني', 502)
    c2, s = _gotrue(f'/factors/{fid}/verify', {'challenge_id': ch.get('id'), 'code': code_in}, token=pending)
    if c2 != 200 or not s.get('access_token'):
        return error_response('الكود غلط', 400)
    return _set_session(make_response(jsonify({'status': 'success', 'data': {'ok': True}})), s)


@bp.route('/api/auth/refresh', methods=['POST'])
def auth_refresh():
    """الـaccess خلص (ساعة) → واحد جديد من الـrefresh اللي في الكوكي."""
    rt = request.cookies.get(RT)
    if not rt:
        return _clear(make_response(error_response('سجّل دخول الأول', 401)))
    code, s = _gotrue('/token?grant_type=refresh_token', {'refresh_token': rt})
    if code != 200 or not s.get('access_token'):
        return _clear(make_response(error_response('الجلسة خلصت — سجّل دخول تاني', 401)))
    return _set_session(make_response(jsonify({'status': 'success', 'data': {'ok': True}})), s)


@bp.route('/api/auth/adopt', methods=['POST'])
def auth_adopt():
    """نقلة مرة واحدة: جلسة قديمة كانت في localStorage → كوكيز، عشان محدش يتطلب منه يدخل تاني.

    بياخد الـrefresh token بس ويبدّله بواحد جديد (Supabase بيلغي القديم بعد الاستخدام)،
    فالنسخة اللي كانت في localStorage بتبقى من غير قيمة.
    """
    if not _ip_rate_ok('auth_adopt', max_per_min=10):
        return error_response('محاولات كتير', 429)
    rt = str((request.get_json() or {}).get('refresh_token') or '')
    if not rt:
        return error_response('مفيش جلسة', 400)
    code, s = _gotrue('/token?grant_type=refresh_token', {'refresh_token': rt})
    if code != 200 or not s.get('access_token'):
        return error_response('الجلسة القديمة خلصت — سجّل دخول', 401)
    return _set_session(make_response(jsonify({'status': 'success', 'data': {'ok': True}})), s)


@bp.route('/api/auth/logout', methods=['POST'])
def auth_logout():
    """خروج: Supabase بيلغي الجلسة من عنده (مش بس بنمسح الكوكي)."""
    at = request.cookies.get(AT)
    if at:
        try:
            _gotrue('/logout?scope=local', {}, token=at)
        except requests.RequestException:
            logger.warning('إلغاء الجلسة عند Supabase فشل — الكوكيز اتمسحت برضه', exc_info=True)
    return _clear(make_response(success_response(None, 'خرجت')))
