#!/usr/bin/env python3
"""يضيف إعادة محاولة واحدة لفشل الاتصال في سكربتات الكرون.

⚠️ المشكلة اللي بيحلها: ٢٢ سبتمبر ٢٠٢٦، الساعة 08:40:01 كرون
`sessions` بتاع سكاي كيز رجّع:

    [000] curl: (7) Failed to connect to 127.0.0.1 port 5020

والكونتينر بدأ الساعة **08:40:08** — بعدها بسبع ثواني. يعني
الكرون ضرب في نافذة إعادة التشغيل بتاعة النشر. التنبيه كان صح
تقنيًا، بس ده إنذار كاذب: مفيش عطل، فيه نشر.

ولو سبناه، كل نشر هيولّد إنذار — والقناة تبقى ضجيج، والناس
تكتمها، والعطل الحقيقي مايوصلش. نفس الدرس المتكرر.

⚠️ **الإعادة بس على فشل الاتصال (`000`).**

ده مش تحفّظ زيادة. `000` معناها إن curl **ماوصلش السيرفر أصلاً**
— فمفيش أي حاجة اتنفّذت، والإعادة آمنة تمامًا.

أما 500 أو `status: error` فمعناها إن الطلب **وصل واشتغل** وفشل
في النص. إعادته ممكن تكرر عملية نصّها اتعمل — توزيع ليدز، إرسال
رسالة، خصم رصيد. دي بتتبلّغ فورًا من غير إعادة.

بيشتغل مرة واحدة وبيعدّي لو متركّب قبل كده (idempotent).
"""

import logging
import re
import shutil
import sys
import time

logger = logging.getLogger('patch_cron_retry')

TARGETS = ['/root/alsaeb-cron.sh', '/srv/skykeys/cron.sh']

MARK = '# --- إعادة محاولة على فشل الاتصال (برق360) ---'

NEW_CALL = '''%(mark)s
# ⚠️ الإعادة بس لما الاتصال نفسه يفشل (كود 000). ساعتها curl
# ماوصلش السيرفر ومفيش حاجة اتنفّذت، فالإعادة آمنة.
# أما 500 أو status:error فمعناها إن الطلب اشتغل وفشل في النص —
# إعادته ممكن تكرر عملية نصّها اتعمل. دي بتتبلّغ فورًا.
RETRY_WAIT=${RETRY_WAIT:-25}

_hit(){
  # $1=المسار  $2=البودي (اختياري). بيطبع: الكود سطر، والجسم بعده.
  if [ -n "${2:-}" ]; then
    curl -sS -m 120 -w '\\n%%{http_code}' -X POST "$BASE$1" -H "X-Cron-Secret: $SECRET" -H "Content-Type: application/json" -d "$2" 2>&1
  else
    curl -sS -m 120 -w '\\n%%{http_code}' -X POST "$BASE$1" -H "X-Cron-Secret: $SECRET" 2>&1
  fi
}

call(){
  local out code body
  out=$(_hit "$2" "${3:-}")
  code=$(printf '%%s' "$out" | tail -n1)
  body=$(printf '%%s' "$out" | sed '$d')

  # نافذة نشر: الكونتينر بيقوم في ثواني. محاولة تانية بتفرّق بين
  # «بيترستَرت» و«واقع فعلاً».
  if [ "$code" = "000" ]; then
    log "$1 -> [000] مفيش اتصال — إعادة بعد ${RETRY_WAIT}ث"
    sleep "$RETRY_WAIT"
    out=$(_hit "$2" "${3:-}")
    code=$(printf '%%s' "$out" | tail -n1)
    body=$(printf '%%s' "$out" | sed '$d')
  fi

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

OLD_CALL = re.compile(r'^call\(\)\{\n.*?^\}\n', re.S | re.M)


def patch(path):
    with open(path, encoding='utf-8') as f:
        src = f.read()
    if MARK in src:
        return 'متركّب قبل كده — اتساب زي ما هو'
    if not OLD_CALL.search(src):
        return 'فشل: مالقيتش دالة call() بالشكل المتوقّع'
    backup = '%s.bak.%d' % (path, int(time.time()))
    shutil.copy2(path, backup)
    out = OLD_CALL.sub(lambda _: NEW_CALL % {'mark': MARK}, src, count=1)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(out)
    return 'اتعدّل ✅ (نسخة احتياطية: %s)' % backup


if __name__ == '__main__':
    fail = 0
    for p in TARGETS:
        try:
            print('%-26s %s' % (p, patch(p)))
        except FileNotFoundError:
            logger.warning('السكربت مش موجود: %s', p)
            print('%-26s مش موجود — اتخطّى' % p)
        except Exception as e:  # noqa: BLE001
            logger.error('الباتش فشل على %s: %s', p, e)
            print('%-26s فشل: %s' % (p, e))
            fail = 1
    sys.exit(fail)
