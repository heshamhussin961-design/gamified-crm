#!/bin/bash
# يحط مفتاح OpenAI لنظام معيّن — بيتأكد إنه شغّال قبل ما يحفظه.
#
# ⚠️ ليه التحقق قبل الحفظ: قبل كده اتحفظت قيمة فيها بقايا نص حاجب
# («اللصق_هنا») والتنبيهات كلها فشلت في صمت. المفتاح هنا بيتجرّب
# على OpenAI الأول؛ لو مارضيش، مايتكتبش أصلاً.
#
# الاستخدام:  bash set_openai_key.sh alsaeb
#             bash set_openai_key.sh skykeys

set -u

case "${1:-}" in
  alsaeb)  ENV_FILE=/root/gamified-crm/.env; CONTAINER=alsaeb-crm;  LABEL="الصائب"
           COMPOSE_DIR=/root/gamified-crm; SERVICE=app ;;
  skykeys) ENV_FILE=/srv/skykeys/.env;       CONTAINER=skykeys-crm; LABEL="سكاي كيز"
           COMPOSE_DIR=/srv/skykeys;      SERVICE=app ;;
  *) echo "الاستخدام: bash $0 {alsaeb|skykeys}"; exit 1 ;;
esac

[ -f "$ENV_FILE" ] || { echo "❌ مش لاقي $ENV_FILE"; exit 1; }

echo "══════════════════════════════════════════"
echo "  مفتاح OpenAI — $LABEL"
echo "  الملف: $ENV_FILE"
echo "══════════════════════════════════════════"
echo ""
echo "الصق المفتاح وادوس Enter (مش هيظهر على الشاشة):"
read -rs KEY
echo ""

# تنضيف: مسافات وسطور وعلامات تنصيص لو اتلصقت بالغلط
KEY=$(printf '%s' "$KEY" | tr -d '[:space:]' | tr -d '"'"'")

if [ -z "$KEY" ]; then
  echo "❌ مادخلتش حاجة."; exit 1
fi
if [ "${KEY#sk-}" = "$KEY" ]; then
  echo "❌ المفتاح لازم يبدأ بـ sk- — اللي اتلصق بيبدأ بـ: $(printf '%s' "$KEY" | cut -c1-6)…"
  exit 1
fi

echo "الطول: ${#KEY} حرف · البداية: $(printf '%s' "$KEY" | cut -c1-7)…"
echo ""
echo "⏳ بجرّب المفتاح على OpenAI قبل الحفظ…"

MODEL=$(grep -E '^AI_MODEL=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- | tr -d '[:space:]"'"'")
MODEL=${MODEL:-gpt-5.1}

BODY=$(printf '{"model":"%s","messages":[{"role":"user","content":"رد بكلمة: تمام"}],"max_completion_tokens":2000}' "$MODEL")
RESP=$(printf '%s' "$BODY" | curl -sS -m 60 -o /tmp/oai_test.$$ -w '%{http_code}' \
        -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
        --data-binary @- https://api.openai.com/v1/chat/completions 2>&1)

if [ "$RESP" != "200" ]; then
  echo "❌ المفتاح مارضيش — كود HTTP $RESP"
  echo "الرسالة من OpenAI:"
  head -c 400 "/tmp/oai_test.$$" 2>/dev/null; echo ""
  rm -f "/tmp/oai_test.$$"
  echo ""
  echo "⚠️ ماتحفظش حاجة. الأسباب الشايعة:"
  echo "   • المفتاح اتنسخ ناقص"
  echo "   • الموديل $MODEL مش متاح في البروجكت ده"
  echo "   • البروجكت مفيهوش رصيد"
  exit 1
fi

echo "✅ المفتاح شغّال. رد الموديل: $(python3 -c "
import json,sys
try:
    d=json.load(open('/tmp/oai_test.$$', encoding='utf-8'))
    print((d['choices'][0]['message']['content'] or '(فاضي)')[:60])
except Exception as e: print('(مقدرتش أقرا الرد)')
" 2>/dev/null)"
rm -f "/tmp/oai_test.$$"
echo ""

# ── الحفظ ──
BACKUP="$ENV_FILE.bak.$(date +%s)"
cp "$ENV_FILE" "$BACKUP"

KEY="$KEY" ENV_FILE="$ENV_FILE" python3 <<'PY'
import os, io
key, path = os.environ['KEY'], os.environ['ENV_FILE']
lines = io.open(path, encoding='utf-8', errors='replace').read().splitlines()
out, found = [], False
for ln in lines:
    if ln.startswith('OPENAI_API_KEY='):
        out.append('OPENAI_API_KEY=' + key); found = True
    else:
        out.append(ln)
if not found:
    out.append('OPENAI_API_KEY=' + key)
io.open(path, 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
print('تم الحفظ (السطر ' + ('اتعدّل' if found else 'اتضاف') + ')')
PY

echo "نسخة احتياطية: $BACKUP"
echo ""
# ⚠️ **`docker restart` مايكفيش هنا.**
# الـcompose بيمرّر المتغيّرات بـ`env_file:`، ودي بتتقرا وقت **إنشاء**
# الكونتينر مش وقت تشغيله. restart بيسيب القيمة القديمة (كانت فاضية)
# فالمفتاح يتحفظ في .env صح والكونتينر مايشوفهوش — والنتيجة تبان
# كأن المفتاح غلط. لازم إعادة إنشاء.
echo "⏳ إعادة إنشاء $CONTAINER (عشان يقرا .env من جديد)…"
if [ -f "$COMPOSE_DIR/docker-compose.yml" ]; then
  (cd "$COMPOSE_DIR" && docker compose up -d "$SERVICE" 2>&1 | tail -2)
else
  echo "⚠️ مالقيتش docker-compose.yml في $COMPOSE_DIR — بعمل restart عادي"
  docker restart "$CONTAINER" >/dev/null
fi

for i in $(seq 1 40); do
  docker exec "$CONTAINER" python -c "import ai_client" >/dev/null 2>&1 && break
  sleep 3
done

echo ""
echo "═══ التأكيد النهائي (من جوه الكونتينر) ═══"
docker exec "$CONTAINER" python -c "
import ai_client
m = ai_client._ai_model()
r = ai_client.generate_text('رد بكلمة واحدة: تمام', max_tokens=2000)
print('الموديل:', m)
print('الرد   :', repr((r or '')[:80]) if r else '❌ فاضي — لسه فيه مشكلة')
" 2>&1 | tail -3
