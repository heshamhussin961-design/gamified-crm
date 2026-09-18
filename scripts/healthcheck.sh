#!/bin/bash
# ═══════════════════════════════════════════════════════════════
#  فحص شامل — النظام كله شغّال ولا فيه عطل؟
# ═══════════════════════════════════════════════════════════════
#
#   bash /root/gamified-crm/scripts/healthcheck.sh
#
# ⚠️ السكريبت ده **بيقرا بس** — مابيغيّرش ولا بيمسح ولا بيبعت حاجة.
# آمن تشغّله في أي وقت.
#
# ⚠️ ومابيطبعش أي قيمة سرية. بيقول «موجود/ناقص» بس — لأن السكريبت
# ده ناتجه بيتنسخ ويتبعت، ومفتاح واحد بيتسرّب كده بيفضل متسرّب.

set -uo pipefail
APP_DIR="${APP_DIR:-/root/gamified-crm}"
BASE="http://127.0.0.1:5000"
PASS=0; WARN=0; FAIL=0

ok()   { echo "  ✅ $*"; PASS=$((PASS+1)); }
warn() { echo "  ⚠️  $*"; WARN=$((WARN+1)); }
bad()  { echo "  ❌ $*"; FAIL=$((FAIL+1)); }
head_() { echo; echo "═══ $* ═══"; }

# كونتينر التطبيق — بيتغيّر في نسخ العملاء (skykeys-crm مثلاً)
APP_CONTAINER="${APP_CONTAINER:-alsaeb-crm}"
DB_CONTAINER="${DB_CONTAINER:-alsaeb-postgres}"

env_has() {  # موجود ومش فاضي؟ — من غير ما نطبع القيمة
  grep -qE "^$1=.+" "$APP_DIR/.env" 2>/dev/null && return 0
  # ⚠️ مش كل المتغيّرات في `.env`. العناوين الداخلية (LOCAL_PG_DSN،
  # LOCAL_POSTGREST_URL) متحدّدة في docker-compose عن قصد — عشان
  # `localhost` في `.env` كانت بتكسر الاتصال بصمت. الفحص كان بيقول
  # «ناقص» على نسخة شغّالة تمامًا، وإنذار كداب أسوأ من مفيش إنذار.
  docker exec "$APP_CONTAINER" printenv "$1" 2>/dev/null | grep -q '.'
}

# للقيم **غير السرية** بس (روابط ونطاقات). ممنوع تستخدمها لمفتاح.
env_get_val() {
  # زي env_has: لو مش في `.env` يبقى غالبًا متعرّف في docker-compose.
  local v
  v=$(grep -E "^$1=" "$APP_DIR/.env" 2>/dev/null | tail -1 | cut -d= -f2- \
    | sed -e 's/^["'"'"']//' -e 's/["'"'"']$//')
  [ -z "$v" ] && v=$(docker exec "$APP_CONTAINER" printenv "$1" 2>/dev/null)
  printf '%s' "$v"
}

# ═══ ١. الكونتينرات ═══
head_ "الكونتينرات"
for c in alsaeb-crm alsaeb-postgres alsaeb-postgrest alsaeb-wa-gateway; do
  st=$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null || echo "مش موجود")
  hl=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}-{{end}}' "$c" 2>/dev/null || echo "-")
  if [ "$st" = "running" ]; then
    [ "$hl" = "unhealthy" ] && bad "$c شغّال بس unhealthy" || ok "$c ($st${hl:+, $hl})"
  else
    bad "$c → $st"
  fi
done

# إعادة تشغيل متكررة = عطل بيتخفي وراء «شغّال»
for c in alsaeb-crm alsaeb-postgres; do
  n=$(docker inspect -f '{{.RestartCount}}' "$c" 2>/dev/null || echo 0)
  [ "${n:-0}" -gt 3 ] && warn "$c اتعاد تشغيله $n مرة — فيه حاجة بتوقعه"
done

# ═══ ٢. التطبيق ═══
head_ "التطبيق"
code=$(curl -sS -o /dev/null -w '%{http_code}' -m 15 "$BASE/api/config" 2>/dev/null || echo 000)
[ "$code" = "200" ] && ok "/api/config يرد 200" || bad "/api/config رجع $code"

# ⚠️ الجذر عنده **تلات** سلوكيات شرعية، مش اتنين:
#   200      = صفحة الهبوط مفعّلة (LANDING_ENABLED=1)
#   301/302  = بيحوّل على النظام (LANDING_ROOT_REDIRECT=1)
#   404      = الدومين المفروض يبان فاضي — ده الإعداد الافتراضي
#              ومكتوب صراحةً في `marketing_landing` في app.py
#
# الفحص كان بيعتبر الـ404 عطل، فالسكربت كان بيقول ❌ كل يوم على
# إعداد صح. والإنذار الكاذب المتكرر بيعلّم اللي بيقرا إنه يتجاهل
# الـ❌ — وساعتها العطل الحقيقي بيعدّي من غير ما حد ياخد باله.
#
# اللي بيبقى عطل فعلاً: 5xx (التطبيق واقع) أو 000 (مفيش رد).
code=$(curl -sS -o /dev/null -w '%{http_code}' -m 15 "$BASE/" 2>/dev/null || echo 000)
case "$code" in
  200)     ok  "الجذر يفتح (صفحة الهبوط مفعّلة)" ;;
  301|302) ok  "الجذر بيحوّل على النظام" ;;
  404)     ok  "الجذر 404 (الدومين مخفي بقصد — LANDING_ENABLED=0)" ;;
  5*|000)  bad "الجذر رجع $code" ;;
  *)       warn "الجذر رجع $code — غير متوقّع بس مش عطل" ;;
esac

code=$(curl -sS -o /dev/null -w '%{http_code}' -m 15 "$BASE/admin" 2>/dev/null || echo 000)
[ "$code" = "200" ] && ok "/admin يفتح" || bad "/admin رجع $code"

# المسارات المحمية لازم ترفض من غير توكن — لو ردّت 200 يبقى مكشوفة
code=$(curl -sS -o /dev/null -w '%{http_code}' -m 15 "$BASE/api/leads" 2>/dev/null || echo 000)
if [ "$code" = "401" ] || [ "$code" = "403" ]; then
  ok "/api/leads محمي (رجع $code من غير توكن)"
else
  bad "/api/leads رجع $code من غير توكن — لازم 401/403"
fi

# ═══ ٢ب. بوابة الواتساب ═══
# ⚠️ الكونتينر شغّال **مش معناه** إن فلاسك بيوصله. `wa_gateway`
# مصمّم إنه يبلع أي فشل في صمت، فلو الرابط غلط أو السر مش مطابق،
# الحساب بيتعمل و«جاري الربط» تفضل للأبد من غير أي خطأ.
head_ "بوابة الواتساب"
GW=$(env_get_val WA_GATEWAY_URL)
if [ -z "$GW" ]; then
  warn "WA_GATEWAY_URL مش متظبط — الربط بالـQR مش هيشتغل"
else
  gcode=$(docker exec alsaeb-crm python -c "
import os, requests
try:
    r = requests.get(os.environ.get('WA_GATEWAY_URL','')+'/health', timeout=8)
    print(r.status_code)
except Exception:
    print('000')
" 2>/dev/null | tr -dc '0-9')
  if [ "${gcode:-000}" = "200" ]; then
    ok "فلاسك بيوصل للبوابة"
  else
    bad "فلاسك مش بيوصل للبوابة (رجع ${gcode:-000}) — مفيش QR هيطلع"
  fi
fi

# ═══ ٣. قاعدة البيانات ═══
head_ "قاعدة البيانات"
# ⚠️ الـDSN ممكن يكون متعرّف في docker-compose مش في `.env` (نسخة سكاي
# كده) — ساعتها نقراه من جوّه الحاوية نفسها بدل ما نقول «ناقص» بالغلط.
DSN=$(grep -E '^LOCAL_PG_DSN=' "$APP_DIR/.env" 2>/dev/null | cut -d= -f2- | tr -d "\"'")
[ -z "$DSN" ] && DSN=$(docker exec "$APP_CONTAINER" printenv LOCAL_PG_DSN 2>/dev/null)
DSN=$(printf '%s' "$DSN" | sed 's|@postgres:|@127.0.0.1:|')
if [ -n "$DSN" ]; then
  q() { docker exec "$DB_CONTAINER" psql "$DSN" -tAc "$1" 2>/dev/null; }
  if [ "$(q 'SELECT 1')" = "1" ]; then
    ok "الاتصال شغّال"
    echo "     الليدز:      $(q 'SELECT count(*) FROM leads WHERE is_active')"
    echo "     منهم بلا صاحب: $(q 'SELECT count(*) FROM leads WHERE is_active AND assigned_to IS NULL')"
    echo "     الموظفين:    $(q "SELECT count(*) FROM employees WHERE is_active")"
    echo "     حركات ٢٤س:   $(q "SELECT count(*) FROM actions_log WHERE created_at > now() - interval '24 hours'")"
    # اتصالات شبه مقفولة = تسريب اتصالات
    idle=$(q "SELECT count(*) FROM pg_stat_activity WHERE state='idle in transaction'")
    [ "${idle:-0}" -gt 5 ] && warn "$idle اتصال معلّق في transaction" || ok "مفيش اتصالات معلّقة"
  else
    bad "مش قادر أوصل لقاعدة البيانات"
  fi
else
  bad "LOCAL_PG_DSN مش موجود في .env"
fi

# ═══ ٤. المفاتيح (موجود/ناقص بس) ═══
head_ "المفاتيح والإعدادات"
for k in SUPABASE_URL SUPABASE_SERVICE_KEY LOCAL_POSTGREST_URL CRON_SECRET \
         POSTGREST_JWT_SECRET FILE_SIGN_KEY; do
  env_has "$k" && ok "$k موجود" || bad "$k ناقص"
done
for k in VAPID_PRIVATE_KEY FIREBASE_SERVICE_ACCOUNT_JSON BACKUP_REMOTE; do
  env_has "$k" && ok "$k موجود" || warn "$k ناقص (اختياري)"
done

# ⚠️ الفحص ده كان بيحذّر لو ANTHROPIC_API_KEY ناقص — وده غلط.
# `ai_client` بيجرّب Anthropic ← OpenAI ← قواعد ثابتة. المطلوب
# **مزوّد ذكاء واحد**، مش مزوّد بعينه. تحذير على شرط متحقق فعلاً
# بيخلّي اللي بيقرا الفحص يتعوّد يتجاهل الأصفر — وساعتها التحذير
# الحقيقي بيعدّي معاه.
if env_has ANTHROPIC_API_KEY || env_has OPENAI_API_KEY; then
  ok "مزوّد الذكاء الاصطناعي متظبط"
else
  warn "مفيش مزوّد ذكاء — صائب هيشتغل بقواعد ثابتة بس"
fi
if env_has TARGETS_ENFORCE && grep -q '^TARGETS_ENFORCE=1' "$APP_DIR/.env"; then
  warn "حدود المندوبين **مفعّلة** — بتبعت تنبيهات وبتسحب ليدز"
else
  ok "حدود المندوبين على وضع العرض فقط"
fi

# ═══ ٥. المهام المجدولة ═══
head_ "المهام المجدولة"
cron=$(crontab -l 2>/dev/null)
for j in followups backup keepalive; do
  echo "$cron" | grep -q "$j" && ok "كرون $j موجود" || warn "كرون $j مش موجود"
done

# ═══ ٦. النسخة الاحتياطية ═══
head_ "النسخة الاحتياطية"
last=$(ls -t /var/backups/alsaeb/db_*.sql.gz 2>/dev/null | head -1)
if [ -n "$last" ]; then
  age_h=$(( ($(date +%s) - $(stat -c %Y "$last")) / 3600 ))
  sz=$(du -h "$last" | cut -f1)
  if [ "$age_h" -lt 26 ]; then
    ok "آخر نسخة من $age_h ساعة ($sz)"
  else
    bad "آخر نسخة بقالها $age_h ساعة — الكرون واقف؟"
  fi
  gunzip -t "$last" 2>/dev/null && ok "الملف سليم" || bad "الملف تالف!"
else
  bad "مفيش أي نسخة احتياطية"
fi

# ═══ ٧. القرص والذاكرة ═══
head_ "الموارد"
use=$(df / --output=pcent 2>/dev/null | tail -1 | tr -dc '0-9')
if [ "${use:-0}" -ge 90 ]; then bad "القرص ${use}٪ — على وشك الامتلاء"
elif [ "${use:-0}" -ge 80 ]; then warn "القرص ${use}٪"
else ok "القرص ${use}٪"; fi
free -h 2>/dev/null | awk '/^Mem:/{print "     الرام: "$3" مستخدمة من "$2}'

# ═══ ٨. الأخطاء في اللوج ═══
head_ "الأخطاء (آخر ساعة)"
# ⚠️ `grep -c` بترجّع 0 **وبتخرج بكود فشل** لما مالاقيش حاجة، فـ
# `|| echo 0` كانت بتضيف صفر تاني والناتج يبقى "0\n0" مش رقم —
# فالفحص كان بيقول «عطل» والنظام سليم. إنذار كاذب في أداة فحص
# بيخلّي اللي بعده يتقال عليه «ده السكريبت بيهبّب».
errs=$(docker logs --since 1h alsaeb-crm 2>&1 | grep -c "ERROR\|Traceback")
errs=${errs:-0}
if [ "${errs:-0}" -eq 0 ]; then ok "مفيش أخطاء"
elif [ "${errs:-0}" -lt 10 ]; then warn "$errs خطأ — شوفهم بـ: docker logs --since 1h alsaeb-crm | grep ERROR"
else bad "$errs خطأ في ساعة واحدة"; fi

# ═══ ٩. الشهادة ═══
head_ "شهادة SSL"
dom=$(grep -E '^PUBLIC_DOMAIN=' "$APP_DIR/.env" 2>/dev/null | cut -d= -f2- | tr -d "\"'")
dom="${dom:-al-saeb-crm.online}"
exp=$(echo | timeout 10 openssl s_client -servername "$dom" -connect "$dom:443" 2>/dev/null \
      | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)
if [ -n "$exp" ]; then
  days=$(( ($(date -d "$exp" +%s) - $(date +%s)) / 86400 ))
  [ "$days" -lt 14 ] && bad "الشهادة بتنتهي خلال $days يوم" || ok "الشهادة صالحة $days يوم"
else
  warn "مقدرتش أفحص الشهادة لـ$dom"
fi

# ═══ الخلاصة ═══
echo
echo "═══════════════════════════════════"
echo "  ✅ $PASS سليم · ⚠️  $WARN تحذير · ❌ $FAIL عطل"
if [ "$FAIL" -eq 0 ] && [ "$WARN" -eq 0 ]; then
  echo "  النظام كله شغّال تمام."
elif [ "$FAIL" -eq 0 ]; then
  echo "  مفيش عطل. التحذيرات دي حاجات اختيارية أو تستاهل نظرة."
else
  echo "  فيه $FAIL عطل محتاج تدخّل — شوف الـ❌ فوق."
fi
echo "═══════════════════════════════════"
exit $([ "$FAIL" -eq 0 ] && echo 0 || echo 1)
