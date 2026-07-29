#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
#  فحص صحة AlSaeb CRM — بيتشغّل على السيرفر نفسه
#
#  الفكرة: مش فحص كود، ده فحص **النظام الشغّال**. بيسأل الحاجات
#  اللي بتقع فعلاً في الإنتاج: الحاويات، الشهادة، القرص، القاعدة،
#  الأخطاء في اللوج، والملفات المرفوعة.
#
#  التشغيل:  bash /root/gamified-crm/tools/server_check.sh
# ═══════════════════════════════════════════════════════════════
set -uo pipefail

APP_DIR="${APP_DIR:-/root/gamified-crm}"
DOMAIN="${DOMAIN:-al-saeb-crm.online}"

PASS=0; WARN=0; FAIL=0
ok()   { echo -e "  ✅ $*"; PASS=$((PASS+1)); }
warn() { echo -e "  ⚠️  $*"; WARN=$((WARN+1)); }
bad()  { echo -e "  ❌ $*"; FAIL=$((FAIL+1)); }
hdr()  { echo; echo "───────────────────────────────────────────────"; echo "  $*"; echo "───────────────────────────────────────────────"; }

echo "═══════════════════════════════════════════════"
echo "  فحص صحة AlSaeb CRM — $(date '+%Y-%m-%d %H:%M')"
echo "═══════════════════════════════════════════════"

# ═══════════ ١. الحاويات ═══════════
hdr "١. الحاويات (Docker)"
if ! command -v docker >/dev/null; then
  bad "docker مش متسطّب"
else
  # الأسماء المتوقّعة — لو واحدة ناقصة يبقى فيه خدمة واقعة
  for c in alsaeb-crm alsaeb-postgres alsaeb-postgrest alsaeb-wa-gateway; do
    line=$(docker ps --format '{{.Names}}\t{{.Status}}' | grep -P "^${c}\t" || true)
    if [ -z "$line" ]; then
      # ممكن تكون واقفة مش مش موجودة — الفرق مهم
      if docker ps -a --format '{{.Names}}' | grep -qx "$c"; then
        bad "$c موجودة بس **واقفة** — docker start $c"
      else
        warn "$c مش موجودة (ممكن الاسم مختلف عندك)"
      fi
    else
      st=$(echo "$line" | cut -f2)
      case "$st" in
        *unhealthy*) bad "$c شغّالة بس unhealthy — $st" ;;
        *Restarting*) bad "$c بتعيد التشغيل في لوب — $st" ;;
        *) ok "$c — $st" ;;
      esac
    fi
  done
  # إعادة تشغيل متكررة = انهيار متكرر حتى لو دلوقتي شغّالة
  while read -r name count; do
    [ -z "${name:-}" ] && continue
    [ "${count:-0}" -gt 3 ] && warn "$name اتعادت $count مرة — فيه انهيار متكرر"
  done < <(docker ps --format '{{.Names}}' | while read -r n; do
             echo "$n $(docker inspect -f '{{.RestartCount}}' "$n" 2>/dev/null || echo 0)"; done)
fi

# ═══════════ ٢. المسارات الحيّة ═══════════
hdr "٢. المسارات (HTTP)"
check_url() {
  local url="$1" want="$2" label="$3"
  local out code t
  # الوقت من curl نفسه — `/usr/bin/time` مش مضمون وجوده
  out=$(curl -s -o /dev/null -w '%{http_code} %{time_total}' --max-time 15 "$url" 2>/dev/null || echo "000 0")
  code=${out%% *}; t=${out##* }
  if [ "$code" = "$want" ]; then
    ok "$label → $code (${t}s)"
  elif [ "$code" = "000" ]; then
    bad "$label → مفيش رد خالص (السيرفر واقع أو الشهادة باظت)"
  else
    bad "$label → $code (المتوقّع $want)"
  fi
}
check_url "https://$DOMAIN/api/health"  200 "الصحة  /api/health"
check_url "https://$DOMAIN/api/config" 200 "الإعداد /api/config"
check_url "https://$DOMAIN/admin"      200 "الإدارة /admin"
# /agent اتأرشف والنظام اتوحّد — التحويل لـ/admin هو السلوك الصح
check_url "https://$DOMAIN/agent"      302 "الوكيل  /agent → /admin"
# مسار محمي لازم يرفض من غير توكن — لو ٢٠٠ يبقى تسريب
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "https://$DOMAIN/api/leads" || echo 000)
if [ "$code" = "401" ] || [ "$code" = "403" ]; then
  ok "الحماية /api/leads من غير توكن → $code"
else
  bad "🔓 /api/leads رجّع $code من غير توكن — لازم 401"
fi

# ملحوظة: فحص توقيع المستندات اتنقل للقسم ٦ (الملفات المرفوعة).
# كان بيجرّب مسار وهمي (nonexistent.pdf) — وده بيرجع 404 من nginx
# حتى لو التوقيع متخطّى تماماً، يعني الفحص كان بينجح وهو مش شايف
# حاجة. لازم ملف **موجود فعلاً**، وأسماء الملفات في القاعدة، والقاعدة
# مابتتفتحش غير بعدين.

# ═══════════ ٣. الشهادة ═══════════
hdr "٣. شهادة SSL"
exp=$(echo | openssl s_client -servername "$DOMAIN" -connect "$DOMAIN:443" 2>/dev/null \
      | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)
if [ -z "$exp" ]; then
  bad "مش قادر أقرا الشهادة"
else
  left=$(( ( $(date -d "$exp" +%s) - $(date +%s) ) / 86400 ))
  if   [ "$left" -lt 7 ];  then bad  "الشهادة بتخلص خلال $left يوم — جدّدها دلوقتي"
  elif [ "$left" -lt 21 ]; then warn "الشهادة بتخلص خلال $left يوم"
  else ok "الشهادة سليمة — باقي $left يوم"; fi
fi

# ═══════════ ٤. القرص والذاكرة ═══════════
hdr "٤. الموارد"
use=$(df -P / | awk 'NR==2{gsub("%","",$5); print $5}')
free_h=$(df -Ph / | awk 'NR==2{print $4}')
if   [ "$use" -ge 90 ]; then bad  "القرص ${use}% — فاضي $free_h. القاعدة بتقف لما يمتلي"
elif [ "$use" -ge 80 ]; then warn "القرص ${use}% — فاضي $free_h"
else ok "القرص ${use}% — فاضي $free_h"; fi

mem=$(free -m | awk 'NR==2{printf "%d", $3*100/$2}')
if [ "$mem" -ge 90 ]; then warn "الرام ${mem}%"; else ok "الرام ${mem}%"; fi

# ═══════════ ٥. القاعدة ═══════════
hdr "٥. قاعدة البيانات"
PSQL="docker exec -i alsaeb-postgres psql -U alsaeb -d alsaeb -tAc"
if ! $PSQL "select 1" >/dev/null 2>&1; then
  bad "مش قادر أوصل للقاعدة (docker exec alsaeb-postgres psql -U alsaeb)"
else
  ok "الاتصال بالقاعدة شغّال"
  for t in employees leads documents actions_log; do
    n=$($PSQL "select count(*) from $t" 2>/dev/null || echo ERR)
    [ "$n" = "ERR" ] && bad "جدول $t مش موجود أو مش مقروء" || ok "$t: $n صف"
  done

  # اتصالات مفتوحة — تسريب اتصالات بيقفل القاعدة
  conns=$($PSQL "select count(*) from pg_stat_activity" 2>/dev/null || echo 0)
  maxc=$($PSQL "show max_connections" 2>/dev/null || echo 100)
  pct=$(( conns * 100 / maxc ))
  if [ "$pct" -ge 80 ]; then bad "الاتصالات $conns/$maxc (${pct}%) — قرب يقفل"
  else ok "الاتصالات $conns/$maxc"; fi

  # استعلامات معلّقة أكتر من دقيقة
  stuck=$($PSQL "select count(*) from pg_stat_activity where state='active' and now()-query_start > interval '1 minute'" 2>/dev/null || echo 0)
  [ "${stuck:-0}" -gt 0 ] && warn "$stuck استعلام معلّق أكتر من دقيقة" || ok "مفيش استعلامات معلّقة"

  # مستندات بتشاور على ملفات مش موجودة على القرص
  ok "— فحص الملفات تحت —"
fi

# ═══════════ ٦. الملفات المرفوعة ═══════════
hdr "٦. الملفات المرفوعة"
UPD=$(docker exec alsaeb-crm printenv FILE_STORAGE_PATH 2>/dev/null || echo /app/uploads)
cnt=$(docker exec alsaeb-crm sh -c "find $UPD -type f 2>/dev/null | wc -l" 2>/dev/null || echo ERR)
if [ "$cnt" = "ERR" ]; then
  bad "مش قادر أقرا مجلد الملفات $UPD"
else
  ok "$cnt ملف على القرص في $UPD"
  # ملفات من غير امتداد = الباج القديم بتاع الأسماء العربية
  noext=$(docker exec alsaeb-crm sh -c "find $UPD -type f ! -name '*.*' 2>/dev/null | wc -l" 2>/dev/null || echo 0)
  [ "${noext:-0}" -gt 0 ] \
    && warn "$noext ملف من غير امتداد (رُفعوا قبل الإصلاح — بيتقروا بكشف المحتوى)" \
    || ok "كل الملفات ليها امتداد"
  # صفوف بتشاور على ملفات مش موجودة
  if $PSQL "select 1" >/dev/null 2>&1; then
    miss=0
    while read -r u; do
      [ -z "$u" ] && continue
      rel="${u#/files/}"
      docker exec alsaeb-crm test -f "$UPD/$rel" 2>/dev/null || miss=$((miss+1))
    done < <($PSQL "select file_url from documents where file_url like '/files/%' limit 200" 2>/dev/null)
    [ "$miss" -gt 0 ] \
      && warn "$miss مستند في القاعدة ملفه مش موجود على القرص" \
      || ok "كل المستندات ملفاتها موجودة"

    # ── فحص التوقيع على مستند **موجود فعلاً** ──
    # الفحص ده هو اللي بيكشف لو nginx بيقدّم /files/documents/ من
    # القرص من غير ما يعدّي على فلاسك. لازم ملف موجود: المسار
    # الوهمي بيرجع 404 من nginx وبيخلّي الفحص ينجح وهو أعمى.
    real=$($PSQL "select file_url from documents
                  where file_url like '/files/documents/%' limit 1" 2>/dev/null | head -1)
    if [ -z "$real" ]; then
      warn "مفيش مستندات شخصية في القاعدة — فحص التوقيع اتخطّى"
    else
      rel="${real#/files/}"
      if ! docker exec alsaeb-crm test -f "$UPD/$rel" 2>/dev/null; then
        warn "أول مستند ملفه مش على القرص — فحص التوقيع اتخطّى"
      else
        code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 \
               "https://$DOMAIN$real" || echo 000)
        if [ "$code" = "403" ]; then
          ok "مستند موجود من غير توقيع → 403"
        elif [ "$code" = "200" ]; then
          bad "🔓 مستند شخصي اتقدّم 200 من غير توقيع — nginx بيتخطى فلاسك. طبّق nginx-files.conf"
        else
          warn "مستند من غير توقيع رجّع $code (متوقع 403)"
        fi
      fi
    fi
  fi
fi

# ═══════════ ٧. الأخطاء في اللوج ═══════════
hdr "٧. أخطاء آخر ساعة"
log=$(docker logs --since 1h alsaeb-crm 2>&1 || true)
if [ -z "$log" ]; then
  warn "مفيش لوج — الحاوية لسه اتعادت؟"
else
  tb=$(echo "$log" | grep -c 'Traceback (most recent call last)' || true)
  e5=$(echo "$log" | grep -cE '" (500|502|503)' || true)
  e4=$(echo "$log" | grep -cE '" 40[0-9]' || true)
  [ "$tb" -gt 0 ] && bad "$tb استثناء (Traceback)" || ok "مفيش استثناءات"
  [ "$e5" -gt 0 ] && bad "$e5 رد 5xx" || ok "مفيش أخطاء سيرفر (5xx)"
  ok "$e4 رد 4xx (طبيعي — رفض توثيق/إدخال غلط)"
  if [ "$tb" -gt 0 ]; then
    echo; echo "  آخر استثناء:"
    echo "$log" | grep -A6 'Traceback (most recent call last)' | tail -8 | sed 's/^/    /'
  fi
fi

# ═══════════ ٨. الكود المنشور ═══════════
hdr "٨. الكود المنشور"
if [ -d "$APP_DIR/.git" ]; then
  cd "$APP_DIR"
  local_sha=$(git rev-parse --short HEAD)
  msg=$(git log -1 --format='%s (%cr)')
  ok "الحالي: $local_sha — $msg"
  git fetch -q origin 2>/dev/null && {
    behind=$(git rev-list --count HEAD..origin/$(git rev-parse --abbrev-ref HEAD) 2>/dev/null || echo 0)
    [ "${behind:-0}" -gt 0 ] \
      && warn "متأخّر $behind commit عن GitHub — محتاج deploy" \
      || ok "متطابق مع GitHub"
  }
  # كود متغيّر على السيرفر مباشرة = هيضيع في أول deploy
  dirty=$(git status --porcelain | wc -l)
  [ "$dirty" -gt 0 ] && warn "$dirty ملف متعدّل على السيرفر مباشرة — هيضيع مع أول deploy"
else
  warn "$APP_DIR مش مستودع git"
fi

# ═══════════ ٩. الإعدادات الحسّاسة ═══════════
hdr "٩. الإعدادات"
envq() { docker exec alsaeb-crm printenv "$1" 2>/dev/null; }
[ -n "$(envq SUPABASE_SERVICE_KEY)" ] && ok "SUPABASE_SERVICE_KEY متظبّط" || bad "SUPABASE_SERVICE_KEY ناقص"
[ -n "$(envq LOCAL_POSTGREST_URL)" ]  && ok "LOCAL_POSTGREST_URL متظبّط" || warn "LOCAL_POSTGREST_URL ناقص — النظام بيرجع لSupabase"
[ -n "$(envq FILE_SIGN_KEY)" ] \
  && ok "FILE_SIGN_KEY متظبّط" \
  || warn "FILE_SIGN_KEY ناقص — التوقيع بيستخدم SERVICE_KEY (شغّال بس أفضل تفصله)"
rlb=$(envq RATE_LIMIT_BACKEND)
[ "$rlb" = "db" ] && ok "RATE_LIMIT_BACKEND=db" \
  || warn "RATE_LIMIT_BACKEND=${rlb:-memory} — مع 4 عمّال gunicorn الحد الفعلي بيبقى ×4"
mt=$(envq MULTI_TENANT)
ok "MULTI_TENANT=${mt:-0} (مطفي = شركة واحدة، وده الوضع الحالي المقصود)"
# FLASK_DEBUG بيتقرا جوّه `if __name__ == '__main__'` بس، والحاوية
# بتشغّل gunicorn — يعني `app.run()` عمره ما بيتنفّذ والديبَجر مش
# شغّال. بس سيبها =1 خطر لو حد شغّل `python app.py` يدوي يوم.
if [ "$(envq FLASK_DEBUG)" = "1" ]; then
  warn "FLASK_DEBUG=1 — مش مفعّل مع gunicorn، بس الأنضف تشيلها من .env"
else
  ok "الديباج مطفي"
fi

# ═══════════ النتيجة ═══════════
echo
echo "═══════════════════════════════════════════════"
echo "  ✅ $PASS سليم   ⚠️  $WARN تحذير   ❌ $FAIL خطأ"
if [ "$FAIL" -gt 0 ]; then
  echo "  الحالة: فيه أعطال محتاجة تدخّل"
elif [ "$WARN" -gt 0 ]; then
  echo "  الحالة: شغّال — فيه ملاحظات مش مستعجلة"
else
  echo "  الحالة: كله تمام"
fi
echo "═══════════════════════════════════════════════"
[ "$FAIL" -gt 0 ] && exit 1 || exit 0
