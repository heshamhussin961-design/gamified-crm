#!/usr/bin/env python3
"""
مراقب النظام — بيشوف كل حاجة مهمة وبيصرخ أول ما تقع.

⚠️ ليه الملف ده موجود: في ٢١ سبتمبر ٢٠٢٦ اكتشفنا إن واتساب الصائب
كان **واقف ٦ أيام** (آخر رسالة ١٥ سبتمبر) ومحدش عرف — ٩٠ ليد دخلوا
ومحدش كلّمهم. وسكاي كيز كان شغّال **من غير موديل أصلاً** بيرد ردود
محفوظة. الاتنين مكانش عليهم أي مراقبة.

القاعدة هنا: **التنبيه على التحوّل مش على الحالة.** لو فحص فضل
فاشل ١٠٠ مرة، بيبعت مرة واحدة لما يقع ومرة لما يرجع. من غير كده
التنبيهات بتبقى ضوضاء والناس بتبطّل تقراها — وساعتها المراقبة
بتبقى أسوأ من إنها مش موجودة.

بيشتغل من جوه الكونتينر:
    docker exec alsaeb-crm python /app/scripts/monitor.py
    docker exec alsaeb-crm python /app/scripts/monitor.py --json
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logger = logging.getLogger('monitor')

STATE_FILE = os.getenv('MONITOR_STATE', '/app/uploads/.monitor_state.json')

# ── العتبات (قابلة للضبط من البيئة) ──
MAX_QUIET_HOURS = float(os.getenv('MONITOR_MAX_QUIET_HOURS', '12'))
MAX_ERR_PER_HOUR = int(os.getenv('MONITOR_MAX_ERR_PER_HOUR', '25'))


def _now():
    return datetime.now(timezone.utc)


def _load_state() -> dict:
    try:
        with open(STATE_FILE, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        # أول تشغيلة — مفيش حالة سابقة. ده وضع طبيعي مش عطل، بس
        # بيتسجّل عشان «التنبيه على التحوّل» بيعتمد على الملف ده،
        # ولو اتمسح كل مرة هتبقى كل تشغيلة أول تشغيلة.
        logger.info('مفيش ملف حالة (%s) — أول تشغيلة', STATE_FILE)
        return {}
    except (OSError, ValueError) as e:
        logger.warning('ملف الحالة تالف (%s) — هنبدأ من جديد', e)
        print('تحذير: ملف الحالة تالف (%s) — هنبدأ من جديد' % e, file=sys.stderr)
        return {}


def _save_state(state: dict) -> None:
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        tmp = STATE_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False)
        os.replace(tmp, STATE_FILE)
    except OSError as e:
        # ⚠️ مابيتبلعش: من غير الحالة، كل تشغيلة هتبعت تنبيه من أول
        # وجديد — وده بيحوّل المراقبة لمصدر ضوضاء.
        print('خطأ: مقدرتش أحفظ ملف الحالة: %s' % e, file=sys.stderr)


# ═══════════════════════════════════════════════════════════════
#  الفحوص — كل واحد بيرجّع (اسم, تمام؟, تفاصيل)
# ═══════════════════════════════════════════════════════════════

def check_database(db):
    db.table('employees').select('id').limit(1).execute()
    return True, 'PostgREST بيرد'


def check_ai(_db):
    import ai_client
    if not ai_client._openai_key() and not ai_client._anthropic_key():
        return False, 'مفيش مفتاح AI — البوت بيرد ردود محفوظة'
    txt = ai_client.generate_text('قول: OK', max_tokens=2000)
    if not (txt or '').strip():
        return False, 'الموديل رجّع رد فاضي'
    return True, 'موديل %s بيرد' % (ai_client._ai_model() or 'افتراضي')


def check_whatsapp_link(db):
    rows = db.table('wa_accounts').select('id,status').execute().data or []
    if not rows:
        cloud = bool(os.getenv('WHATSAPP_PHONE_ID') and os.getenv('WHATSAPP_TOKEN'))
        return False, 'مفيش رقم واتساب مباشر مربوط' + ('، إعدادات Cloud موجودة والاتصال غير مؤكد' if cloud else '')
    connected = [r for r in rows if r.get('status') == 'connected']
    if not connected:
        states = ', '.join(sorted({str(r.get('status')) for r in rows}))
        return False, 'مفيش رقم متصل (الحالات: %s)' % states
    return True, '%d رقم متصل' % len(connected)


def check_bot_activity(db):
    """أحدث رسالة بوت — بيمسك «النظام شغّال بس ساكت»."""
    rows = (db.table('bot_messages').select('created_at')
            .order('created_at', desc=True).limit(1).execute().data or [])
    if not rows:
        return True, 'مفيش رسايل أصلاً (تركيب جديد)'
    last = str(rows[0].get('created_at') or '')[:19]
    try:
        dt = datetime.fromisoformat(last).replace(tzinfo=timezone.utc)
    except ValueError:
        logger.warning('تاريخ آخر رسالة مش مفهوم: %s', last)
        return True, 'مقدرتش أقرا تاريخ آخر رسالة (%s)' % last
    hours = (_now() - dt).total_seconds() / 3600
    if hours > MAX_QUIET_HOURS:
        return False, 'مفيش رسايل من %.1f ساعة (آخر واحدة %s)' % (hours, last)
    return True, 'آخر رسالة من %.1f ساعة' % hours


def check_error_rate(db):
    since = (_now() - timedelta(hours=1)).isoformat()
    try:
        res = (db.table('system_error_logs').select('id', count='exact')
               .gte('created_at', since).execute())
    except Exception as e:       # noqa: BLE001 — الجدول ممكن مايكونش موجود
        logger.warning('جدول system_error_logs مش متاح: %s', e)
        return True, 'جدول الأخطاء مش متاح — اتخطّى'
    n = res.count or 0
    if n > MAX_ERR_PER_HOUR:
        return False, '%d خطأ في آخر ساعة (الحد %d)' % (n, MAX_ERR_PER_HOUR)
    return True, '%d خطأ في آخر ساعة' % n


def check_guard_hits(db):
    """كام مرة الحراسات اشتغلت — مؤشر جودة مش عطل.

    قفزة مفاجئة في حجب الأسعار معناها الموديل بدأ يخترع أكتر —
    وده بيبان هنا قبل ما العميل يشتكي.
    """
    since = (_now() - timedelta(hours=24)).isoformat()
    try:
        res = (db.table('bot_rate_log').select('id', count='exact')
               .gte('created_at', since).execute())
        return True, '%d رسالة اتسجّلت في السقف (٢٤ ساعة)' % (res.count or 0)
    except Exception as e:       # noqa: BLE001
        logger.warning('جدول bot_rate_log مش متاح: %s', e)
        return True, 'جدول السقف لسه ماتهاجرش'


def source_checks(previous=None):
    """Report completed outcomes only. An in-flight attempt cannot clear a failure."""
    import core
    from source_health import source_summary

    previous = previous or {}
    names = {'dari': 'تحديث DARI', 'dxbinteract': 'تحديث DXBinteract', 'reelly': 'تحديث Reelly'}
    org = core.get_tenant() or core.tenant_default()
    snapshot = None
    if org:
        def read():
            return core.get_setting('source_refresh_server:' + str(org), None, fresh=True)
        snapshot = read() if core.get_tenant() else core.run_with_tenant(org, read)
    if not snapshot and not any(name in previous for name in names.values()):
        return []  # Deployments without a server refresh schedule.
    checks = []
    for key, row in source_summary(snapshot, _now()).items():
        state = row['state']
        if state in ('running', 'scheduled'):
            continue
        checks.append({'name': names[key], 'ok': state == 'current',
                       'detail': ' / '.join(filter(None, (state, row['reason']))), 'critical': False})
    return checks


CHECKS = [
    ('قاعدة البيانات', check_database, True),
    ('الذكاء الاصطناعي', check_ai, True),
    ('ربط الواتساب', check_whatsapp_link, True),
    ('نشاط البوت', check_bot_activity, False),
    ('معدل الأخطاء', check_error_rate, False),
    ('عدّادات الحراسة', check_guard_hits, False),
]


def run(send_alerts: bool = True) -> dict:
    import app          # noqa: F401 — بيهيّئ `db`؛ من غيره بيبقى None
    from core import db

    site = os.getenv('SITE_NAME') or os.getenv('COMPANY_NAME') or 'النظام'
    state = _load_state()
    prev = state.get('checks', {})
    now_state, results = dict(prev), []

    for name, fn, critical in CHECKS:
        try:
            ok, detail = fn(db)
        except Exception as e:          # noqa: BLE001
            logger.error('فحص «%s» نفسه فشل: %s', name, e)
            ok, detail = False, 'الفحص نفسه فشل: %s' % e
        now_state[name] = ok
        results.append({'name': name, 'ok': ok, 'detail': detail,
                        'critical': critical})

    for check in source_checks(prev):
        now_state[check['name']] = check['ok']
        results.append(check)

    # ── التنبيه على التحوّل بس ──
    broke = [r for r in results if not r['ok'] and prev.get(r['name'], True)]
    fixed = [r for r in results if r['ok'] and prev.get(r['name']) is False]

    if send_alerts and (broke or fixed):
        try:
            import alerting
            # ⚠️ `blocking=True` إجباري هنا مش تحسين.
            # `alerting.send` الافتراضي بيبعت في خيط `daemon=True`،
            # وده منطقي جوه سيرفر شغّال. بس السكربت ده بيقفل بعد
            # ثانية — وبايثون بيقتل خيوط الـdaemon على طول. يعني
            # المراقب كان هيكتشف العطل ومايبلّغش عنه: نفس الصمت
            # اللي هو موجود عشان يمنعه.
            if broke:
                body = '\n'.join('• %s — %s' % (r['name'], r['detail'])
                                 for r in broke)
                sev = '🔴' if any(r['critical'] for r in broke) else '🟠'
                sent = alerting.send('%s عطل في %s' % (sev, site), body,
                              key='monitor_break_' + ','.join(
                                  sorted(r['name'] for r in broke)),
                              blocking=True)
                if sent is False and os.getenv('ALERT_WEBHOOK'):
                    now_state.update({r['name']: True for r in broke})
            if fixed:
                sent = alerting.send(
                    '✅ رجع يشتغل — %s' % site,
                    '\n'.join('• %s — %s' % (r['name'], r['detail'])
                              for r in fixed),
                    key='monitor_fix_' + ','.join(
                        sorted(r['name'] for r in fixed)),
                    blocking=True)
                if sent is False and os.getenv('ALERT_WEBHOOK'):
                    now_state.update({r['name']: False for r in fixed})
        except Exception as exc:
            logger.error('Monitoring webhook failed (%s)', type(exc).__name__)
            now_state = dict(prev)

    # ⚠️ التشغيلة اللي مابتبعتش تنبيهات **مابتحفظش الحالة**.
    # من غير الشرط ده، `--no-alert` بتسجّل العطل كأنه «اتبلّغ عنه»،
    # فالتشغيلة الجاية تشوفه حالة قديمة ومابتنبّهش — يعني تجربة
    # واحدة بتبلع تنبيه حقيقي. ده بالظبط الصمت اللي الملف ده
    # موجود عشانه.
    if send_alerts:
        # Independent snapshot for the estate host monitor, even when the webhook failed.
        state["observations"] = {**state.get("observations", prev),
                                 **{r["name"]: r["ok"] for r in results}}
        state['checks'] = now_state
        state['last_run'] = _now().isoformat()
        _save_state(state)

    return {'site': site, 'results': results,
            'broke': [r['name'] for r in broke],
            'fixed': [r['name'] for r in fixed],
            'down': [r['name'] for r in results if not r['ok']]}


def main():
    ap = argparse.ArgumentParser(description='مراقب النظام')
    ap.add_argument('--json', action='store_true', help='مخرج JSON')
    ap.add_argument('--no-alert', action='store_true',
                    help='افحص من غير ما تبعت تنبيهات')
    args = ap.parse_args()

    out = run(send_alerts=not args.no_alert)

    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print('══ مراقبة %s ══' % out['site'])
        for r in out['results']:
            mark = '✅' if r['ok'] else ('🔴' if r['critical'] else '🟠')
            print('  %s %-20s %s' % (mark, r['name'], r['detail']))
        if out['broke']:
            print('\n  🔔 وقع دلوقتي: ' + '، '.join(out['broke']))
        if out['fixed']:
            print('\n  🔔 رجع يشتغل: ' + '، '.join(out['fixed']))

    # كود الخروج: ١ لو فيه عطل حرج — عشان الكرون يعرف
    critical_down = [r for r in out['results']
                     if not r['ok'] and r['critical']]
    return 1 if critical_down else 0


if __name__ == '__main__':
    sys.exit(main())
