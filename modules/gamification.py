"""
modules/gamification.py — اتفصلت من app.py.

الأقسام المنقولة:
  • QUESTS ENDPOINTS
  • LEADERBOARD
  • STAMINA
  • POSITIONS (Game)
  • WORLD MINIGAMES & NPC CHAT
  • BADGES (Server-side)
  • STORE
  • COMPETITIONS
  • ADMIN: QUESTS GENERATION
  • POWER HOURS (Manager Events)
  • DAILY HIGHLIGHTS
  • BREAK ROOM
  • STORY MODE
  • CEO VISITS
  • SQUADS
  • MAP REWARDS (AL SAEB Tower)

مفيش أي تغيير في السلوك — نفس المسارات ونفس الردود.
"""

from datetime import datetime
from datetime import timedelta
import io

import csv

import ai_client

from flask import Blueprint, Response, jsonify, request

from core import (
    require_data_owner,
    get_power_hour_multiplier,
    invalidate_user_cache,
    send_push_to_employee,
    db,
    deny_private_assign,
    success_response,
    error_response,
    require_auth,
    check_role,
    audit_log,
    rate_limit,
    cached_response,
    quiet,
    logger,
    pgrst_lit,
)

bp = Blueprint('gamification', __name__)

# ==================== QUESTS ENDPOINTS ====================

@bp.route('/api/quests', methods=['GET'])
@require_auth
def get_quests():
    """جيب المهمات الحالية"""
    status = request.args.get('status', 'pending')
    try:
        result = db.table('quests').select(
            '*, leads(name, phone, projects(name))'
        ).eq('employee_id', request.user_id).eq('status', status).order(
            'priority', desc=True
        ).order('due_at').execute()
        return jsonify({'quests': result.data})
    except Exception:
        try:
            result = db.table('quests').select('*').eq('employee_id', request.user_id).execute()
            return jsonify({'quests': result.data or []})
        except Exception:
            return jsonify({'quests': []})


@bp.route('/api/quests', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_quest():
    """إضافة مهمة يدوية للموظف الحالي."""
    try:
        body = request.get_json() or {}
        title = (body.get('title') or '').strip()
        if not title:
            return error_response('عنوان المهمة مطلوب', 400)
        row = {
            'employee_id': request.user_id,
            'title': title[:200],
            'description': (body.get('description') or '').strip() or None,
            'status': 'pending',
            'quest_type': 'custom',
            'lead_id': body.get('lead_id'),
            'due_at': body.get('due_at'),
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('quests').insert(row).execute()
        return success_response({'quest': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/quests/<quest_id>', methods=['DELETE'])
@require_auth
def delete_quest(quest_id):
    """حذف مهمة — الموظف يحذف مهامه هو بس."""
    try:
        db.table('quests').delete().eq('id', quest_id).eq('employee_id', request.user_id).execute()
        return success_response({}, 'تم حذف المهمة')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/quests/<quest_id>/complete', methods=['POST'])
@require_auth
def complete_quest(quest_id):
    """إكمال مهمة"""
    try:
        quest = db.table('quests').select('*').eq(
            'id', quest_id
        ).eq('employee_id', request.user_id).single().execute()
    except Exception:
        return error_response('المهمة غير موجودة', 404)

    if not quest.data:
        return jsonify({'error': 'Quest not found'}), 404

    if quest.data['status'] == 'completed':
        return jsonify({'error': 'Quest already completed'}), 400

    # حدّث المهمة
    db.table('quests').update({
        'status': 'completed',
        'completed_at': datetime.utcnow().isoformat()
    }).eq('id', quest_id).execute()

    # 🎮 أدي المكافأة
    xp = quest.data['xp_reward']
    coins = quest.data['coin_reward']
    multiplier = float(quest.data.get('bonus_multiplier', 1.0))

    final_xp = int(xp * multiplier)
    final_coins = int(coins * multiplier)

    db.rpc('award_xp_and_coins', {
        'p_employee_id': request.user_id,
        'p_xp': final_xp,
        'p_coins': final_coins,
        'p_reason': f'إكمال مهمة: {quest.data["title"]}',
        'p_ref_type': 'quest',
        'p_ref_id': quest_id,
    }).execute()

    return jsonify({
        'success': True,
        'xp_earned': final_xp,
        'coins_earned': final_coins
    })


# ==================== LEADERBOARD ====================

@bp.route('/api/leaderboard', methods=['GET'])
@require_auth
@cached_response(ttl=30)
def get_leaderboard():
    """لوحة الشرف (مخزن مؤقتاً 30 ثانية)"""
    period = request.args.get('period', 'weekly')

    try:
        result = db.table('leaderboard').select(
            '*, employees(full_name, avatar_url, level, team)'
        ).order('rank').limit(20).execute()
        board = result.data or []
    except Exception:
        # Fallback: build leaderboard from employees table
        emps = db.table('employees').select(
            'id, full_name, avatar_url, level, team, total_xp'
        ).eq('is_active', True).order('total_xp', desc=True).limit(20).execute()
        board = []
        for i, e in enumerate(emps.data or [], 1):
            board.append({
                'rank': i,
                'employee_id': e['id'],
                'score': e.get('total_xp', 0),
                'total_xp': e.get('total_xp', 0),
                'deals_closed': e.get('total_deals', 0),
                'employees': {
                    'full_name': e['full_name'],
                    'avatar_url': e.get('avatar_url'),
                    'level': e.get('level', 1),
                    'team': e.get('team')
                }
            })

    return jsonify({'leaderboard': board, 'period': period})


# ==================== STAMINA ====================

@bp.route('/api/stamina', methods=['GET'])
@require_auth
def get_stamina():
    """Get current stamina for the logged-in user."""
    try:
        res = db.table('employees').select('stamina, max_stamina').eq('id', request.user_id).single().execute()
        return success_response({'stamina': res.data.get('stamina', 100), 'max_stamina': res.data.get('max_stamina', 100)})
    except Exception:
        return success_response({'stamina': 100, 'max_stamina': 100})


@bp.route('/api/stamina/drain', methods=['POST'])
@require_auth
def drain_stamina():
    """Drain stamina when performing CRM actions."""
    data = request.get_json(silent=True) or {}
    amount = int(data.get('amount', 5))
    try:
        res = db.rpc('drain_stamina', {'p_employee_id': request.user_id, 'p_amount': amount}).execute()
        result = res.data
        if isinstance(result, list):
            result = result[0] if result else {}
        if not result.get('ok'):
            return error_response(result.get('error', 'stamina drain failed'), 400)
        return success_response(result)
    except Exception:
        # RPC not available — track client-side only
        return success_response({'ok': True, 'stamina': max(0, 100 - amount), 'drained': amount})


@bp.route('/api/stamina/regen', methods=['POST'])
@require_auth
def regen_stamina():
    """Regenerate stamina (e.g. in break room)."""
    data = request.get_json(silent=True) or {}
    amount = int(data.get('amount', 10))
    try:
        res = db.rpc('regen_stamina', {'p_employee_id': request.user_id, 'p_amount': amount}).execute()
        result = res.data
        if isinstance(result, list):
            result = result[0] if result else {}
        return success_response(result)
    except Exception:
        return success_response({'ok': True, 'stamina': 100, 'regen': amount})


# ==================== POSITIONS (Game) ====================

@bp.route('/api/positions', methods=['GET'])
@require_auth
def get_positions():
    """Get all online player positions for multiplayer."""
    try:
        from datetime import datetime, timedelta
        cutoff = (datetime.utcnow() - timedelta(minutes=5)).isoformat()
        res = db.table('positions').select(
            'user_id, x, y, direction, scene, updated_at'
        ).gte('updated_at', cutoff).execute()
        rows = res.data or []

        # ⚠️ كان استعلام `employees` **منفصل لكل لاعب** جوه الحلقة.
        #
        # المسار ده بيتنده من محرك اللعبة كل ثانية تقريباً، لكل لاعب
        # متصل. يعني مع ١٠ لاعبين: ١٠ طلبات/ثانية × ١٠ استعلامات =
        # **١٠٠ استعلام في الثانية** على جدول الموظفين — والتكلفة
        # بتزيد بمربع عدد اللاعبين، فكل لاعب جديد أغلى من اللي قبله.
        #
        # استعلام واحد بـ`in_` بيجيب نفس البيانات. التكلفة بقت
        # طلب واحد لكل نداء بدل N.
        ids = [p['user_id'] for p in rows if p.get('user_id')]
        emp_by_id = {}
        if ids:
            with quiet('قراءة بيانات اللاعبين'):
                emps = db.table('employees').select(
                    'id, full_name, level, title, avatar_color, status'
                ).in_('id', list(set(ids))).execute().data or []
                emp_by_id = {e['id']: e for e in emps}

        players = []
        for p in rows:
            # `{}` للّي مالوش سجل موظف — نفس سلوك الـ except القديم
            p['employee'] = emp_by_id.get(p.get('user_id')) or {}
            players.append(p)
        return success_response({'players': players})
    except Exception:
        # Table doesn't exist yet — return empty
        return success_response({'players': []})


@bp.route('/api/positions/update', methods=['POST'])
@require_auth
def update_position():
    """Update player position in the game world."""
    data = request.get_json(silent=True) or {}
    # ⚠️ `int()` كان **بره** الـtry. أي قيمة مش رقمية (`{"x":"abc"}`)
    # كانت بتطلّع ValueError غير ملتقط = 500 مع تراكباك في اللوج،
    # على مسار بيتنده كل ثانية. الإحداثي الغلط يتجاهل ويتاخد
    # الافتراضي — مش يوقّع الطلب.
    def _coord(key, default):
        try:
            return int(float(data.get(key, default)))
        except (TypeError, ValueError):
            return default

    x = _coord('x', 640)
    y = _coord('y', 860)
    direction = data.get('direction', 'down')
    try:
        db.rpc('update_position', {'p_user_id': request.user_id, 'p_x': x, 'p_y': y, 'p_direction': direction}).execute()
        return success_response({'ok': True})
    except Exception:
        # RPC/table not available — silently succeed
        return success_response({'ok': True})


# ==================== WORLD MINIGAMES & NPC CHAT ====================

@bp.route('/api/game/minigame', methods=['POST'])
@rate_limit('world_minigame', max_per_min=20)
def world_minigame_reward():
    """مكافأة XP حقيقية للألعاب المصغّرة في العالم (سلة/دارتس).
    score = نقاط اللعبة (تُقصّ لمنع الغش)، XP عبر award_xp_and_coins."""
    data = request.get_json(silent=True) or {}
    game = str(data.get('game', 'minigame'))[:32]
    score = int(data.get('score', 0))
    score = max(0, min(score, 60))                 # cap to stop client tampering
    xp = min(40, score * 2)                          # 2 XP per point, max 40
    coins = xp // 4
    try:
        mult = get_power_hour_multiplier()
        xp = int(xp * mult)
        coins = int(coins * mult)
        if xp > 0:
            db.rpc('award_xp_and_coins', {
                'p_employee_id': request.user_id,
                'p_xp': xp,
                'p_coins': coins,
                'p_reason': f'لعبة مصغّرة - {game}',
                'p_ref_type': 'action',
            }).execute()
            db.table('actions_log').insert({
                'employee_id': request.user_id,
                'action': 'minigame',
                'xp_earned': xp,
                'coins_earned': coins,
                'details': {'game': game, 'score': score},
            }).execute()
    except Exception:
        logger.debug('عطل مكتوم في modules/gamification.py:316', exc_info=True)
    return success_response({'xp': xp, 'coins': coins, 'score': score}, f'+{xp} XP')


# Sales-coach personas for the in-world NPC colleagues.
_NPC_PERSONAS = {
    'يوسف':  'أنت يوسف، مندوب مبيعات نجم في شركة الصاعب العقارية. أسلوبك حماسي وعملي وبتدّي نصايح بيع سريعة.',
    'سارة':  'أنتِ سارة، مدرّبة المبيعات في شركة الصاعب. أسلوبك داعم وبتركّزي على تطوير مهارات المندوب الجديد.',
    'خالد':  'أنت خالد، مسؤول أتمتة المحادثات والواتساب في شركة الصاعب. بتدّي نصايح تقنية عن متابعة الليدز.',
}


@bp.route('/api/game/npc-chat', methods=['POST'])
@rate_limit('npc_chat', max_per_min=20)
def world_npc_chat():
    """ردّ ذكاء اصطناعي حقيقي من زميل داخل العالم (بشخصية مبيعات).
    يسقط تلقائياً لردّ ثابت لو مفيش مفتاح AI."""
    data = request.get_json(silent=True) or {}
    npc = str(data.get('npc', 'يوسف'))[:32]
    message = str(data.get('message', ''))[:500].strip()
    persona = _NPC_PERSONAS.get(npc, _NPC_PERSONAS['يوسف'])

    if not message:
        return success_response({'reply': 'قول لي إزاي أقدر أساعدك في المبيعات النهاردة؟'})

    prompt = (
        f"{persona}\n\n"
        "إنت بتتكلم مع مندوب مبيعات جوّه لعبة CRM. ردّ بالعامية المصرية، "
        "بإيجاز (جملة أو جملتين)، ومحفّز وعملي. ماتكتبش مقدمات.\n\n"
        f"رسالة المندوب: {message}\n\nردّك:"
    )
    try:
        reply = ai_client.generate_text(prompt, max_tokens=160)
        reply = (reply or '').strip()
    except Exception:
        reply = ''

    if not reply:
        # fallback ثابت متنوّع
        import random
        fallback = [
            'ركّز على متابعة ليدز الواتساب أولاً بأول، السرعة بتقفل صفقات.',
            'كل مكالمة فرصة — حضّر سؤالك الأول كويس وهتلاقي الباقي بيمشي.',
            'بلاش تستنى العميل يرجعلك، إنت ابدأ المتابعة وخلي المبادرة في إيدك.',
            'سجّل كل تفاعل في الـ CRM، البيانات دي هي اللي بتكسبك الصفقة الجاية.',
        ]
        reply = random.choice(fallback)

    return success_response({'reply': reply, 'npc': npc})


# ==================== BADGES (Server-side) ====================

@bp.route('/api/badges', methods=['GET'])
@require_auth
def get_badges():
    """Get all badges with user's earned status."""
    try:
        all_badges = db.table('badges').select('*').execute()
        earned = db.table('user_badges').select('badge_id, earned_at').eq('user_id', request.user_id).execute()
        earned_map = {b['badge_id']: b['earned_at'] for b in (earned.data or [])}
        badges = []
        for b in (all_badges.data or []):
            b['earned'] = b['id'] in earned_map
            b['earned_at'] = earned_map.get(b['id'])
            badges.append(b)
        return success_response({'badges': badges})
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/badges/check', methods=['POST'])
@require_auth
def check_badges():
    """Check and award any newly earned badges for the user."""
    try:
        # Get user stats
        emp = db.table('employees').select('*').eq('id', request.user_id).single().execute()
        emp_data = emp.data or {}

        # Get today's activities
        from datetime import datetime
        today = datetime.utcnow().strftime('%Y-%m-%d')
        activities = db.table('actions_log').select('*').eq('employee_id', request.user_id).gte('created_at', today).execute()
        acts = activities.data or []

        # Get already earned
        earned = db.table('user_badges').select('badge_id').eq('user_id', request.user_id).execute()
        earned_ids = {b['badge_id'] for b in (earned.data or [])}

        # Get all badges
        all_badges = db.table('badges').select('*').execute()
        newly_earned = []

        for badge in (all_badges.data or []):
            if badge['id'] in earned_ids:
                continue
            criteria = badge.get('criteria', {})
            btype = criteria.get('type', '')

            awarded = False
            if btype == 'deals_closed' and (emp_data.get('total_deals', 0) >= criteria.get('count', 1)):
                awarded = True
            elif btype == 'daily_calls':
                call_count = sum(1 for a in acts if a.get('action') in ('call_made',))
                if call_count >= criteria.get('count', 100):
                    awarded = True
            elif btype == 'streak':
                awarded = False  # Client-tracked
            elif btype == 'early_login':
                hour = datetime.utcnow().hour
                if hour < criteria.get('hour', 7):
                    awarded = True
            elif btype == 'late_work':
                hour = datetime.utcnow().hour
                if hour >= criteria.get('hour', 22):
                    awarded = True

            if awarded:
                with quiet():
                    db.rpc('award_badge', {'p_user_id': request.user_id, 'p_badge_name': badge['name']}).execute()
                newly_earned.append(badge)

        return success_response({'newly_earned': newly_earned, 'count': len(newly_earned)})
    except Exception:
        # badges/user_badges tables may not exist yet
        return success_response({'newly_earned': [], 'count': 0})


# ==================== STORE ====================

@bp.route('/api/store', methods=['GET'])
@require_auth
def get_store():
    """عرض منتجات المتجر"""
    try:
        emp = db.table('employees').select('level, syb_coins').eq(
            'id', request.user_id
        ).single().execute()
        coins = emp.data.get('syb_coins', 0)
        level = emp.data.get('level', 1)
    except Exception:
        coins, level = 0, 1

    try:
        items = db.table('store_items').select('*').eq(
            'is_available', True
        ).execute()
        for item in (items.data or []):
            item['can_afford'] = coins >= item.get('coin_price', 0)
            item['level_met'] = level >= item.get('level_required', 0)
            item['can_buy'] = item['can_afford'] and item['level_met']
        return jsonify({'items': items.data or [], 'my_coins': coins, 'my_level': level})
    except Exception:
        return jsonify({'items': [], 'my_coins': coins, 'my_level': level})


@bp.route('/api/store/buy', methods=['POST'])
@require_auth
def buy_item():
    """شراء منتج من المتجر"""
    data = request.json or {}
    item_id = data.get('item_id')
    try:
        result = db.rpc('purchase_store_item', {
            'p_employee_id': request.user_id,
            'p_item_id': item_id
        }).execute()

        if result.data and result.data.get('error'):
            return jsonify({'error': result.data['error']}), 400

        return jsonify(result.data)
    except Exception as e:
        return error_response(f'خطأ في الشراء: {str(e)}', 500)


# ==================== COMPETITIONS ====================

@bp.route('/api/competitions', methods=['GET'])
@require_auth
def list_competitions():
    """كل المسابقات مع ترتيب المشاركين."""
    try:
        status = request.args.get('status', 'active')
        comps = db.table('competitions').select('*').eq(
            'status', status
        ).order('starts_at', desc=True).execute()
        return success_response({'competitions': comps.data})
    except Exception as e:
        return error_response(f"Competitions Error: {str(e)}", 500)


@bp.route('/api/competitions', methods=['POST'])
@check_role(['admin'])
@audit_log('competition_create', target_type='competition')
def create_competition():
    """إنشاء مسابقة جديدة."""
    data = request.json or {}
    required = {'title', 'starts_at', 'ends_at'}
    if not required.issubset(data.keys()):
        return error_response(f'Missing fields: {required - set(data.keys())}')

    try:
        result = db.table('competitions').insert({
            'title':            data['title'],
            'description':      data.get('description'),
            'competition_type': data.get('competition_type', 'team_vs_team'),
            'metric':           data.get('metric', 'total_xp'),
            'starts_at':        data['starts_at'],
            'ends_at':          data['ends_at'],
            'prize_xp':         data.get('prize_xp', 0),
            'prize_coins':      data.get('prize_coins', 0),
        }).execute()
        return success_response(result.data[0], 'Competition created', 201)
    except Exception as e:
        return error_response(f"Create Competition Error: {str(e)}", 500)


@bp.route('/api/competitions/<comp_id>/join', methods=['POST'])
@require_auth
def join_competition(comp_id):
    """اشترك في مسابقة كفرد أو كفريق."""
    data = request.json or {}
    team_id = data.get('team_id')

    try:
        exists = db.table('competition_participants').select('id').eq(
            'competition_id', comp_id
        ).or_(
            # `team_id` جاي من بودي الطلب مباشرة — كان بيتشابك خام في
            # تعبير `or=`، يعني قيمة زي `x,employee_id.not.is.null`
            # كانت بتضيف شرط للاستعلام. `request.user_id` جاي من
            # التوكن (UUID موثوق) بس بنغلّفه برضه — مفيش استثناءات.
            f'employee_id.eq.{pgrst_lit(request.user_id)}' +
            (f',team_id.eq.{pgrst_lit(team_id)}' if team_id else '')
        ).execute()
        if exists.data:
            return error_response('Already joined', 409)

        result = db.table('competition_participants').insert({
            'competition_id': comp_id,
            'employee_id':    None if team_id else request.user_id,
            'team_id':        team_id,
        }).execute()
        return success_response(result.data[0], 'Joined')
    except Exception as e:
        return error_response(f"Join Error: {str(e)}", 500)


@bp.route('/api/competitions/<comp_id>/leaderboard', methods=['GET'])
@require_auth
def competition_leaderboard(comp_id):
    """ترتيب مسابقة — بيحدّث السكور قبل الرد."""
    try:
        db.rpc('refresh_competition_scores', {
            'p_comp_id': comp_id,
        }).execute()

        result = db.table('competition_participants').select(
            '*, employees(full_name, avatar_url, level), teams(name, color)'
        ).eq('competition_id', comp_id).order('rank').execute()

        return success_response({'standings': result.data})
    except Exception as e:
        return error_response(f"Competition Leaderboard Error: {str(e)}", 500)


@bp.route('/api/competitions/<comp_id>/finalize', methods=['POST'])
@check_role(['admin'])
@audit_log('competition_finalize', target_type='competition')
def finalize_comp(comp_id):
    """اقفل المسابقة ووزع الجوايز."""
    try:
        result = db.rpc('finalize_competition', {
            'p_comp_id': comp_id,
        }).execute()
        payload = result.data or {}
        if payload.get('error'):
            # رسالة عربية مفهومة بدل JSON خام
            _ar = {'new': 'جديد', 'contacted': 'اتواصل', 'interested': 'مهتم',
                   'meeting_set': 'ميتنج', 'negotiation': 'تفاوض',
                   'closed_won': 'فاز', 'closed_lost': 'خسارة'}
            if payload.get('error') == 'invalid_transition':
                msg = 'لا يمكن تحويل الحالة من "{}" إلى "{}"'.format(
                    _ar.get(payload.get('from'), payload.get('from')),
                    _ar.get(payload.get('to'), payload.get('to')))
                return error_response(msg, 400)
            return error_response(str(payload.get('error')), 400)
        return success_response(payload, 'Competition finalized')
    except Exception as e:
        return error_response(f"Finalize Error: {str(e)}", 500)


# ==================== ADMIN: QUESTS GENERATION ====================

@bp.route('/api/admin/quests/generate-daily', methods=['POST'])
@check_role(['admin'])
@audit_log('quests_generate_daily')
def trigger_daily_quests():
    """شغّل generate_daily_quests يدوياً (أو من cron)."""
    try:
        from datetime import datetime as _dt, timedelta as _td
        _t0 = (_dt.utcnow() - _td(seconds=3)).isoformat()
        result = db.rpc('generate_daily_quests').execute()
        with quiet():
            _nq = db.table('quests').select('employee_id').gte('created_at', _t0).eq('status', 'pending').execute()
            _cnt = {}
            for _r in (_nq.data or []):
                _e = _r.get('employee_id')
                if _e: _cnt[_e] = _cnt.get(_e, 0) + 1
            for _eid, _n in _cnt.items():
                _ttl = f'🎯 عندك {_n} مهمة جديدة اليوم' if _n > 1 else '🎯 عندك مهمة جديدة اليوم'
                with quiet():
                    db.table('activity_feed').insert({'employee_id': _eid, 'event_type': 'quest_assigned', 'title': _ttl, 'message': 'افتح «مهامي» وابدأ', 'icon': '🎯', 'is_public': False, 'metadata': {}}).execute()
                with quiet():
                    send_push_to_employee(_eid, '🎯 مهام جديدة', _ttl)
                with quiet():
                    _tks = db.table('device_tokens').select('token').eq('employee_id', _eid).execute()
                    _tl = [_x['token'] for _x in (_tks.data or [])]
                    if _tl:
                        import fcm
                        fcm.send_fcm(_tl, '🎯 مهام جديدة', _ttl, {'type': 'quest'})
        return success_response({'created': result.data}, 'Daily quests generated')
    except Exception as e:
        return error_response(f"Quest Generation Error: {str(e)}", 500)


@bp.route('/api/admin/audit-log', methods=['GET'])
@check_role(['admin'])
def get_audit_log():
    """آخر أكشنز الأدمن (audit trail)."""
    try:
        limit = min(int(request.args.get('limit', 100)), 500)
        action = request.args.get('action')
        query = db.table('admin_audit_log').select(
            '*, admin:employees!admin_audit_log_admin_id_fkey(full_name, email)'
        ).order('created_at', desc=True).limit(limit)
        if action:
            query = query.eq('action', action)
        result = query.execute()
        return success_response({'entries': result.data})
    except Exception as e:
        return error_response(f"Audit Log Error: {str(e)}", 500)


@bp.route('/api/leads/<lead_id>/assign', methods=['POST'])
@check_role(['admin'])
@audit_log('lead_reassign', target_type='lead')
def assign_single_lead(lead_id):
    """تعيين ليد لموظف معين (يدوي)."""
    data = request.json or {}
    employee_id = data.get('employee_id')
    if not employee_id:
        return error_response('employee_id required')
    denied = deny_private_assign(request.user_id, employee_id)
    if denied:
        return denied
    try:
        result = db.rpc('assign_lead_to', {
            'p_lead_id':     lead_id,
            'p_employee_id': employee_id,
            'p_admin_id':    request.user_id,
        }).execute()
        payload = result.data or {}
        if payload.get('error'):
            return error_response(payload, 404)
        # 🔔 رنّ على الموظف الجديد
        with quiet():
            ld = db.table('leads').select('name, phone').eq('id', lead_id).single().execute()
            from modules.leads import notify_lead_assigned  # استيراد متأخر: منطق الليدز
            notify_lead_assigned(employee_id, (ld.data or {}).get('name'),
                                 (ld.data or {}).get('phone'), lead_id)
        return success_response(payload, 'Lead reassigned')
    except Exception as e:
        return error_response(f"Assign Error: {str(e)}", 500)


@bp.route('/api/admin/leads/export', methods=['GET'])
@require_data_owner
@audit_log('leads_export', target_type='lead')
def export_leads_csv():
    """تصدير الليدز إلى CSV مع الفلاتر الحالية."""
    try:
        status = request.args.get('status')
        project_id = request.args.get('project_id')
        assigned_to = request.args.get('assigned_to')
        source = request.args.get('source')
        quality = request.args.get('quality')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')

        # A PostgREST row cap may be smaller than the requested page.
        # Keep the existing owner-only 10,000-row export limit and every filter.
        def read_page(start):
            query = db.table('leads').select(
                'id, name, phone, status, quality, source, contact_count,'
                ' last_contact_at, created_at, assigned_to,'
                ' projects(name)', count='exact'
            ).eq('is_active', True)
            if status:
                query = query.eq('status', status)
            if project_id:
                query = query.eq('project_id', project_id)
            if assigned_to:
                query = query.eq('assigned_to', assigned_to)
            if source:
                query = query.eq('source', source)
            if quality:
                query = query.eq('quality', quality)
            if date_from:
                query = query.gte('created_at', date_from)
            if date_to:
                query = query.lte('created_at', date_to + 'T23:59:59')
            return (query.order('created_at', desc=True).order('id', desc=True)
                    .range(start, min(start + 499, 9999)).execute())

        rows = []
        seen = set()
        total = None
        pages = []
        while len(rows) < 10000:
            start = len(rows)
            result = read_page(start)
            pages.append((start, result.data or []))
            count = getattr(result, 'count', None)
            if isinstance(count, int):
                if total is not None and total != count:
                    return error_response('تغيّرت سجلات التصدير. أعد المحاولة.', 409)
                total = count
            batch = result.data or []
            if not batch:
                if total is not None and start < min(total, 10000):
                    return error_response('لم تكتمل قراءة سجلات التصدير. أعد المحاولة.', 409)
                break
            for item in batch[:10000 - start]:
                key = item.get('id')
                if key is None or key in seen:
                    return error_response('تغيّرت سجلات التصدير. أعد المحاولة.', 409)
                seen.add(key)
                rows.append(item)
            if total is not None and len(rows) >= total:
                break

        # A replacement can preserve both the total and uniqueness across offsets.
        # Reject observable drift before emitting a multi-page CSV.
        if len(pages) > 1:
            for offset, original in pages:
                current = read_page(offset)
                count = getattr(current, 'count', None)
                if ((current.data or []) != original
                        or (isinstance(count, int) and total is not None and count != total)):
                    return error_response('تغيّرت سجلات التصدير. أعد المحاولة.', 409)

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            'id', 'name', 'phone', 'status', 'quality',
            'project', 'contact_count', 'last_contact_at',
            'created_at', 'assigned_to',
        ])
        for r in rows:
            writer.writerow([
                r.get('id', ''),
                r.get('name') or '',
                r.get('phone') or '',
                r.get('status') or '',
                r.get('quality') or '',
                (r.get('projects') or {}).get('name', ''),
                r.get('contact_count') or 0,
                r.get('last_contact_at') or '',
                r.get('created_at') or '',
                r.get('assigned_to') or '',
            ])

        csv_data = buf.getvalue()
        buf.close()
        filename = f"leads_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.csv"
        return Response(
            '\ufeff' + csv_data,  # BOM for Excel Arabic support
            mimetype='text/csv; charset=utf-8',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'},
        )
    except Exception as e:
        return error_response(f"Export Error: {str(e)}", 500)


@bp.route('/api/admin/leaderboard/refresh', methods=['POST'])
@check_role(['admin'])
@audit_log('leaderboard_refresh')
def refresh_leaderboard_period():
    """حدّث الـ leaderboard لفترة معينة (daily/weekly/monthly/all_time)."""
    period = (request.json or {}).get('period', 'weekly')
    if period not in {'daily', 'weekly', 'monthly', 'all_time'}:
        return error_response('Invalid period')
    try:
        result = db.rpc('refresh_leaderboard', {
            'p_period': period,
        }).execute()
        return success_response({
            'period': period,
            'rows':   result.data,
        }, 'Leaderboard refreshed')
    except Exception as e:
        return error_response(f"Leaderboard Refresh Error: {str(e)}", 500)


# ==================== POWER HOURS (Manager Events) ====================

@bp.route('/api/power-hours/activate', methods=['POST'])
@check_role(['admin', 'manager'])
def activate_power_hour():
    """Manager activates a Power Hour event (happy_hour, lightning_round, sniper_mode)."""
    data = request.json or {}
    ph_type = data.get('type', 'happy_hour')
    duration = data.get('duration', 60)  # minutes

    if ph_type not in ('happy_hour', 'lightning_round', 'sniper_mode'):
        return error_response('Invalid type. Use: happy_hour, lightning_round, sniper_mode', 400)

    multiplier = {'happy_hour': 2, 'lightning_round': 1.5, 'sniper_mode': 1}.get(ph_type, 2)
    ends_at = (datetime.utcnow() + timedelta(minutes=duration)).isoformat()

    try:
        # Deactivate any existing active power hour
        with quiet():
            db.table('power_hours').update({'is_active': False}).eq('is_active', True).execute()

        row = db.table('power_hours').insert({
            'type': ph_type,
            'multiplier': multiplier,
            'duration': duration,
            'started_by': request.user_id,
            'ends_at': ends_at,
            'is_active': True,
        }).execute()
        return success_response({'power_hour': row.data, 'ends_at': ends_at, 'type': ph_type})
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/power-hours/active', methods=['GET'])
@require_auth
def get_active_power_hour():
    """Get currently active Power Hour (if any)."""
    try:
        now = datetime.utcnow().isoformat()
        res = db.table('power_hours').select('*') \
            .eq('is_active', True) \
            .gte('ends_at', now) \
            .order('started_at', desc=True) \
            .limit(1).execute()
        active = (res.data or [None])[0]
        return success_response({'power_hour': active})
    except Exception:
        return success_response({'power_hour': None})


# ==================== DAILY HIGHLIGHTS ====================

@bp.route('/api/daily-highlights/generate', methods=['POST'])
@check_role(['admin', 'manager'])
def generate_daily_highlights():
    """Generate end-of-day highlights cinematic data."""
    try:
        result = db.rpc('generate_daily_highlights', {
            'p_admin_id': request.user_id,
        }).execute()
        return success_response(result.data or {})
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/daily-highlights/latest', methods=['GET'])
@require_auth
def get_latest_highlights():
    """Get the latest daily highlights."""
    try:
        res = db.table('daily_highlights').select('*') \
            .order('highlight_date', desc=True) \
            .limit(1).execute()
        highlights = (res.data or [None])[0]
        return success_response({'highlights': highlights})
    except Exception:
        return success_response({'highlights': None})


# ==================== BREAK ROOM ====================

@bp.route('/api/breakroom/coffee', methods=['POST'])
@require_auth
def breakroom_coffee():
    """Coffee machine: instant +30 stamina (player must be on break, 10-min cooldown client-side)."""
    try:
        result = db.rpc('regen_stamina', {
            'p_employee_id': request.user_id,
            'p_amount': 30,
        }).execute()
        return success_response(result.data, 'قهوة! طاقة +30 ☕')
    except Exception:
        return success_response({'stamina': 100, 'regen': 30}, 'قهوة!')


@bp.route('/api/breakroom/minigame', methods=['POST'])
@require_auth
def breakroom_minigame():
    """Award small XP for completing break room mini-game (reaction time)."""
    data = request.json or {}
    score = data.get('score', 0)
    xp = min(10, max(2, score // 100))  # 2-10 XP based on score
    try:
        multiplier = get_power_hour_multiplier()
        xp = int(xp * multiplier)
        db.rpc('award_xp_and_coins', {
            'p_employee_id': request.user_id,
            'p_xp': xp,
            'p_coins': 1,
            'p_reason': 'minigame',
            'p_ref_type': 'action',
        }).execute()
        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'action': 'minigame',
            'xp_earned': xp,
            'coins_earned': 1,
            'details': {'score': score},
        }).execute()
    except Exception:
        logger.debug('عطل مكتوم في modules/gamification.py:897', exc_info=True)
    return success_response({'xp': xp, 'coins': 1}, f'ميني جيم! +{xp} XP')


# ==================== STORY MODE ====================

STORY_MILESTONES = [
    {'id': 0, 'xp': 0, 'ch': 'Chapter 0', 'title': 'The Rookie'},
    {'id': 1, 'xp': 100, 'ch': 'Chapter 1', 'title': 'First Contact'},
    {'id': 2, 'xp': 300, 'ch': 'Chapter 2', 'title': 'The Caller'},
    {'id': 3, 'xp': 600, 'ch': 'Chapter 3', 'title': 'The Hunter'},
    {'id': 4, 'xp': 1000, 'ch': 'Chapter 4', 'title': 'Face to Face'},
    {'id': 5, 'xp': 1500, 'ch': 'Chapter 5', 'title': 'First Blood'},
    {'id': 6, 'xp': 2200, 'ch': 'Chapter 6', 'title': 'The Machine'},
    {'id': 7, 'xp': 3000, 'ch': 'Chapter 7', 'title': 'The Persuader'},
    {'id': 8, 'xp': 4000, 'ch': 'Chapter 8', 'title': 'Rising Star'},
    {'id': 9, 'xp': 5000, 'ch': 'Chapter 9', 'title': 'The Negotiator'},
    {'id': 10, 'xp': 6500, 'ch': 'Chapter 10', 'title': 'The Obelisk'},
    {'id': 11, 'xp': 8000, 'ch': 'Chapter 11', 'title': 'The Sniper'},
    {'id': 12, 'xp': 10000, 'ch': 'Chapter 12', 'title': 'Elite Access'},
    {'id': 13, 'xp': 12500, 'ch': 'Chapter 13', 'title': "Legend's Gate"},
    {'id': 14, 'xp': 15000, 'ch': 'Chapter 14', 'title': 'The Millionaire'},
    {'id': 15, 'xp': 18000, 'ch': 'Chapter 15', 'title': 'The Mentor'},
    {'id': 16, 'xp': 22000, 'ch': 'Chapter 16', 'title': 'Commander'},
    {'id': 17, 'xp': 27000, 'ch': 'Chapter 17', 'title': 'Champion'},
    {'id': 18, 'xp': 35000, 'ch': 'Chapter 18', 'title': 'The Samurai'},
    {'id': 19, 'xp': 50000, 'ch': 'Chapter 19', 'title': 'The Legend'},
]


@bp.route('/api/story/progress', methods=['GET'])
@require_auth
def story_progress():
    """Returns player's story mode progress — current chapter + unlocked milestones."""
    try:
        emp = db.table('employees').select('total_xp, level').eq(
            'id', request.user_id).single().execute()
        xp = (emp.data or {}).get('total_xp', 0)
        current = 0
        for m in reversed(STORY_MILESTONES):
            if xp >= m['xp']:
                current = m['id']
                break
        return success_response({
            'current_chapter': current,
            'total_chapters': len(STORY_MILESTONES),
            'milestones': [
                {**m, 'unlocked': xp >= m['xp']} for m in STORY_MILESTONES
            ],
        })
    except Exception:
        return success_response({'current_chapter': 0, 'total_chapters': 20, 'milestones': []})


# ==================== CEO VISITS ====================

@bp.route('/api/ceo-visit/start', methods=['POST'])
@check_role(['admin'])
def start_ceo_visit():
    """Start a CEO visit event — 3x multiplier stored in power_hours table."""
    data = request.json or {}
    duration = data.get('duration', 30)
    ends_at = (datetime.utcnow() + timedelta(minutes=duration)).isoformat()
    try:
        db.table('power_hours').insert({
            'type': 'ceo_visit',
            'multiplier': 3.0,
            'started_by': request.user_id,
            'ends_at': ends_at,
            'is_active': True,
        }).execute()
        return success_response({
            'type': 'ceo_visit', 'duration': duration, 'multiplier': 3.0,
        }, 'CEO في المكتب! 🕴️')
    except Exception:
        return success_response({
            'type': 'ceo_visit', 'duration': duration,
        }, 'CEO visit started')


@bp.route('/api/ceo-visit/active', methods=['GET'])
@require_auth
def get_active_ceo_visit():
    """Returns currently active CEO visit (if any)."""
    try:
        result = db.table('power_hours').select('*') \
            .eq('type', 'ceo_visit').eq('is_active', True).execute()
        visit = result.data[0] if result.data else None
        return success_response({'visit': visit})
    except Exception:
        return success_response({'visit': None})


# ==================== SQUADS ====================

@bp.route('/api/squads/create', methods=['POST'])
@require_auth
def create_squad():
    """Create a squad (max 4 members, named by creator)."""
    data = request.json or {}
    name = data.get('name', '').strip()
    if not name:
        return error_response('اسم السكواد مطلوب', 400)
    try:
        squad = db.table('teams').insert({
            'name': name,
            'manager_id': request.user_id,
        }).execute()
        # Add creator as member
        db.table('employees').update({
            'team_id': squad.data[0]['id'],
        }).eq('id', request.user_id).execute()
        return success_response(squad.data[0], 'سكواد جديد! 🤝')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/squads/join', methods=['POST'])
@require_auth
def join_squad():
    """Join an existing squad (max 4 members)."""
    data = request.json or {}
    squad_id = data.get('squad_id')
    if not squad_id:
        return error_response('squad_id مطلوب', 400)
    try:
        # Check squad size (max 4)
        members = db.table('employees').select('id', count='exact') \
            .eq('team_id', squad_id).execute()
        if members.count and members.count >= 4:
            return error_response('السكواد ممتلئ (حد أقصى 4)', 400)
        db.table('employees').update({
            'team_id': squad_id,
        }).eq('id', request.user_id).execute()
        return success_response({'squad_id': squad_id}, 'انضممت للسكواد! 🎯')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/squads', methods=['GET'])
@require_auth
def list_squads():
    """List all squads with member details."""
    try:
        squads = db.table('teams').select(
            '*, employees(id, name, level, total_xp)'
        ).execute()
        return success_response({'squads': squads.data})
    except Exception:
        return success_response({'squads': []})


@bp.route('/api/squads/my', methods=['GET'])
@require_auth
def my_squad():
    """Get my squad details + members + combined stats."""
    try:
        emp = db.table('employees').select('team_id') \
            .eq('id', request.user_id).single().execute()
        if not emp.data or not emp.data.get('team_id'):
            return success_response({'squad': None})
        tid = emp.data['team_id']
        squad = db.table('teams').select(
            '*, employees(id, name, level, total_xp, avatar_color, status)'
        ).eq('id', tid).single().execute()
        return success_response({'squad': squad.data})
    except Exception:
        return success_response({'squad': None})


@bp.route('/api/squads/leave', methods=['POST'])
@require_auth
def leave_squad():
    """Leave current squad."""
    try:
        db.table('employees').update({
            'team_id': None,
        }).eq('id', request.user_id).execute()
        return success_response({}, 'خرجت من السكواد')
    except Exception:
        return success_response({})


# ==================== MAP REWARDS (AL SAEB Tower) ====================
#
# Server-authoritative milestone + skill-branch rewards for /map.
# The MILESTONES array in templates/map.html is the visual mirror; this dict
# is the trust boundary — client-supplied reward values are never honored.

MAP_MILESTONES = [
    {'idx': 0, 'key': 'deira',           'xp_req': 0,     'reward_xp': 0,    'reward_coins': 0},
    {'idx': 1, 'key': 'bur_dubai',       'xp_req': 200,   'reward_xp': 50,   'reward_coins': 25},
    {'idx': 2, 'key': 'karama',          'xp_req': 500,   'reward_xp': 100,  'reward_coins': 50},
    {'idx': 3, 'key': 'al_quoz',         'xp_req': 1000,  'reward_xp': 150,  'reward_coins': 75},
    {'idx': 4, 'key': 'business_bay',    'xp_req': 2000,  'reward_xp': 250,  'reward_coins': 150},
    {'idx': 5, 'key': 'dubai_marina',    'xp_req': 3500,  'reward_xp': 400,  'reward_coins': 250},
    {'idx': 6, 'key': 'downtown_dubai',  'xp_req': 5500,  'reward_xp': 600,  'reward_coins': 400},
    {'idx': 7, 'key': 'jbr',             'xp_req': 8000,  'reward_xp': 800,  'reward_coins': 600},
    {'idx': 8, 'key': 'palm_jumeirah',   'xp_req': 11000, 'reward_xp': 1000, 'reward_coins': 1000},
    {'idx': 9, 'key': 'burj_khalifa',    'xp_req': 15000, 'reward_xp': 2000, 'reward_coins': 2500},
]

MAP_BRANCH_DEFAULTS = {
    'calls':     {'target': 10, 'xp': 150,  'coins': 50},
    'whatsapp':  {'target': 50, 'xp': 250,  'coins': 100},
    'meetings':  {'target': 20, 'xp': 400,  'coins': 200},
    'big_deals': {'target': 1,  'xp': 1000, 'coins': 500},
}
MAP_BRANCH_KEYS = tuple(MAP_BRANCH_DEFAULTS.keys())


def _branch_view(key, row):
    """Project a branch_progress row (or absent row) to the API shape."""
    d = MAP_BRANCH_DEFAULTS[key]
    if not row:
        return {
            'branch_key': key, 'current': 0, 'target': d['target'],
            'xp_reward': d['xp'], 'coin_reward': d['coins'],
            'claimed_at': None, 'claimable': False,
        }
    current = row.get('current_count', 0) or 0
    target = row.get('target_count', d['target']) or d['target']
    claimed = row.get('claimed_at') is not None
    return {
        'branch_key':  key,
        'current':     current,
        'target':      target,
        'xp_reward':   row.get('xp_reward', d['xp']),
        'coin_reward': row.get('coin_reward', d['coins']),
        'claimed_at':  row.get('claimed_at'),
        'claimable':   (not claimed) and current >= target,
    }


@bp.route('/api/map/milestones', methods=['GET'])
@require_auth
def map_milestones():
    """Milestone definitions + claim status + branch progress for current user."""
    try:
        emp_res = db.table('employees') \
            .select('total_xp, level, syb_coins, total_deals, full_name, title') \
            .eq('id', request.user_id).single().execute()
        emp_data = emp_res.data or {}
        total_xp = emp_data.get('total_xp', 0) or 0

        claims_res = db.table('milestone_claims') \
            .select('milestone_idx, xp_awarded, coins_awarded, claimed_at') \
            .eq('employee_id', request.user_id).execute()
        claimed_by_idx = {c['milestone_idx']: c for c in (claims_res.data or [])}

        milestones_out = []
        for m in MAP_MILESTONES:
            unlocked = total_xp >= m['xp_req']
            claimed = m['idx'] in claimed_by_idx
            milestones_out.append({
                **m,
                'unlocked':   unlocked,
                'claimed':    claimed,
                'claimable':  unlocked and not claimed and (m['reward_xp'] > 0 or m['reward_coins'] > 0),
                'claimed_at': claimed_by_idx.get(m['idx'], {}).get('claimed_at'),
            })

        branches_res = db.table('branch_progress') \
            .select('branch_key, current_count, target_count, xp_reward, coin_reward, claimed_at') \
            .eq('employee_id', request.user_id).execute()
        branches_by_key = {b['branch_key']: b for b in (branches_res.data or [])}
        branches_out = [_branch_view(k, branches_by_key.get(k)) for k in MAP_BRANCH_KEYS]

        return success_response({
            'employee':   emp_data,
            'milestones': milestones_out,
            'branches':   branches_out,
        })
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/map/claim/<int:idx>', methods=['POST'])
@rate_limit('map_claim', max_per_min=10)
def claim_map_milestone(idx):
    """Claim the reward for milestone <idx>. Server validates eligibility + uniqueness."""
    if idx < 0 or idx >= len(MAP_MILESTONES):
        return error_response('invalid milestone index', 400)
    m = MAP_MILESTONES[idx]
    if m['reward_xp'] <= 0 and m['reward_coins'] <= 0:
        return error_response('no reward for this milestone', 400)
    try:
        result = db.rpc('claim_milestone_reward', {
            'p_employee_id':   request.user_id,
            'p_milestone_idx': m['idx'],
            'p_milestone_key': m['key'],
            'p_required_xp':   m['xp_req'],
            'p_reward_xp':     m['reward_xp'],
            'p_reward_coins':  m['reward_coins'],
        }).execute()
        data = result.data or {}
        if isinstance(data, dict) and data.get('error'):
            return error_response(data.get('error'), 400)
        invalidate_user_cache(request.user_id)
        return success_response(data, 'تم استلام كافأة المحطة 🏆')
    except Exception as e:
        return error_response(str(e), 500)


@bp.route('/api/map/branches/<branch_key>/claim', methods=['POST'])
@rate_limit('branch_claim', max_per_min=10)
def claim_map_branch(branch_key):
    """Claim the reward for a completed skill branch."""
    if branch_key not in MAP_BRANCH_KEYS:
        return error_response('invalid branch key', 400)
    try:
        result = db.rpc('claim_branch_reward', {
            'p_employee_id': request.user_id,
            'p_branch_key':  branch_key,
        }).execute()
        data = result.data or {}
        if isinstance(data, dict) and data.get('error'):
            return error_response(data.get('error'), 400)
        invalidate_user_cache(request.user_id)
        return success_response(data, 'تم استلام كافأة الفرع 🎯')
    except Exception as e:
        return error_response(str(e), 500)
