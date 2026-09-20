#!/usr/bin/env python3
"""يحقن تنبيه عند الفشل في سكربتات الكرون (الصائب + سكاي كيز).

⚠️ المشكلة اللي بيحلها: `call()` القديمة كانت بتنادي المسار وتكتب الرد
في اللوج وخلاص — من غير أي تحقق من كود HTTP ولا من جسم الرد. يعني
أي كرون يقع (500، timeout، اتصال مرفوض) بيعدّي في صمت. الـ33 كرون
كلهم كانوا كده.

النسخة الجديدة بتفشل بصوت:
  • بتقرا كود HTTP فعليًا (`-w %{http_code}`؛ و000 لو الاتصال نفسه فشل)
  • بتتحقق من `"status": "error"` جوه رد 200 — لأن الـAPI بيرجّع
    الأخطاء جوه 200 أحيانًا، فالكود لوحده مش دليل نجاح
  • بتبعت على ALERT_WEBHOOK (ديسكورد) — قناة مستقلة عن الـCRM، فلو
    الـCRM هو اللي واقع التنبيه بيوصل برضه
  • كتم ٣٠ دقيقة لكل مهمة (نفس `_MUTE_SECONDS` في alerting.py) عشان
    `sessions` اللي كل ٥ دقايق ماتبعتش ٢٨٨ رسالة في اليوم

بيشتغل مرة واحدة وبيعدّي لو الباتش متركّب قبل كده (idempotent).
"""
import logging
import re
import shutil
import sys
import time

logger = logging.getLogger('patch_cron_alerts')

TARGETS = [
    # (مسار السكربت, مسار .env, اسم الموقع في التنبيه, بادئة مجلد الكتم)
    ('/root/alsaeb-cron.sh', '/root/gamified-crm/.env', 'الصائب', 'alsaeb'),
    ('/srv/skykeys/cron.sh', '/srv/skykeys/.env', 'سكاي كيز', 'skykeys'),
]

MARK = '# --- تنبيه عند الفشل (برق360) ---'

BLOCK = '''%(mark)s
ALERT=$(grep -E '^ALERT_WEBHOOK=' %(env)s 2>/dev/null | cut -d= -f2- | tr -d "\\"'")
SITE="%(site)s"
MUTE_DIR=/var/tmp/%(prefix)s-cron-mute
MUTE_SECS=1800

alert(){
  # $1 = اسم المهمة، $2 = نص التنبيه
  if [ -z "${ALERT:-}" ]; then
    log "الانذار ماتبعتش ($1) - مفيش ALERT_WEBHOOK"
    return
  fi
  mkdir -p "$MUTE_DIR" 2>/dev/null
  local f="$MUTE_DIR/$1" now last
  now=$(date +%%s)
  last=0
  [ -f "$f" ] && last=$(cat "$f" 2>/dev/null || echo 0)
  if [ $((now - last)) -lt $MUTE_SECS ]; then
    log "انذار مكتوم ($1)"
    return
  fi
  echo "$now" > "$f"

  # ⚠️ الترميز لازم يتعمل في متغيّر **قبل** الإرسال، مش في أنبوبة.
  # لو اتعمل pipe على طول: python3 يفشل → curl يبعت جسم فاضي → الأمر
  # ينجح → التنبيه يضيع في صمت. اختبار محلي أثبت الحالة دي بالظبط.
  local py payload
  py=$(command -v python3 || command -v python)
  payload=''
  if [ -n "$py" ]; then
    payload=$(printf '%%s' "$2" | "$py" -c \\
      'import json,sys; sys.stdout.write(json.dumps({"content": sys.stdin.read()[:1800]}))' 2>/dev/null)
  fi
  if [ -z "$payload" ]; then
    log "تحذير: ترميز JSON فشل ($1) - python مش متاح؟ اتبعت نص مبسّط"
    payload=$(printf '{"content":"%%s"}' \\
      "$(printf '%%s' "$2" | tr '\\n' ' ' | sed 's/\\\\/\\\\\\\\/g; s/"/\\\\"/g' | cut -c1-1500)")
  fi

  if printf '%%s' "$payload" | curl -sS -m 15 -H 'Content-Type: application/json' \\
       --data-binary @- "$ALERT" >/dev/null 2>&1; then
    log "انذار اتبعت ($1)"
  else
    log "فشل ارسال الانذار ($1)"
  fi
}

call(){
  local out code body
  if [ -n "${3:-}" ]; then
    out=$(curl -sS -m 120 -w '\\n%%{http_code}' -X POST "$BASE$2" -H "X-Cron-Secret: $SECRET" -H "Content-Type: application/json" -d "$3" 2>&1)
  else
    out=$(curl -sS -m 120 -w '\\n%%{http_code}' -X POST "$BASE$2" -H "X-Cron-Secret: $SECRET" 2>&1)
  fi
  code=$(printf '%%s' "$out" | tail -n1)
  body=$(printf '%%s' "$out" | sed '$d')
  log "$1 -> [$code] ${body:0:200}"
  if [ "$code" = "200" ]; then
    # ⚠️ 200 مش معناه نجاح: success_response و error_response الاتنين
    # ممكن يخرجوا بـ200 حسب المسار. الحكم من جسم الرد.
    if printf '%%s' "$body" | grep -qE '"status"[[:space:]]*:[[:space:]]*"error"'; then
      alert "$1" "كرون \\`$1\\` رجّع خطأ — $SITE"$'\\n'"\\`\\`\\`${body:0:400}\\`\\`\\`"
    fi
  else
    alert "$1" "كرون \\`$1\\` فشل [HTTP $code] — $SITE"$'\\n'"\\`\\`\\`${body:0:400}\\`\\`\\`"
  fi
}
'''

# الدالة القديمة: من `call(){` لحد أول `}` في أول العمود
OLD_CALL = re.compile(r'^call\(\)\{\n.*?^\}\n', re.S | re.M)


def patch(path, env, site, prefix):
    with open(path, encoding='utf-8') as f:
        src = f.read()

    if MARK in src:
        return 'متركّب قبل كده — اتساب زي ما هو'

    if not OLD_CALL.search(src):
        return 'فشل: مالقيتش دالة call() بالشكل المتوقّع'

    new_block = BLOCK % {'mark': MARK, 'env': env, 'site': site, 'prefix': prefix}
    out = OLD_CALL.sub(lambda _: new_block, src, count=1)

    backup = '%s.bak.%d' % (path, int(time.time()))
    shutil.copy2(path, backup)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(out)
    return 'اتعدّل ✅ (نسخة احتياطية: %s)' % backup


if __name__ == '__main__':
    fail = 0
    for path, env, site, prefix in TARGETS:
        try:
            print('%-28s %s' % (path, patch(path, env, site, prefix)))
        except FileNotFoundError:
            logger.warning('السكربت مش موجود: %s', path)
            print('%-28s مش موجود — اتخطّى' % path)
        except Exception as e:  # noqa: BLE001
            logger.error('الباتش فشل على %s: %s', path, e)
            print('%-28s فشل: %s' % (path, e))
            fail = 1
    sys.exit(fail)
