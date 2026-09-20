#!/bin/bash
# فحص حي لكل المفاتيح في النظامين.
#
# ⚠️ ده **مش** فحص وجود. كل سطر هنا بيعمل نداء حقيقي ويستنى رد —
# لأن مفتاح موجود وفاسد أخطر من مفتاح ناقص: بيديك إحساس إنك مغطّى.
# (حصل بالظبط: OPENAI_API_KEY كان موجود جوه كونتينر سكاي كيز بطول صفر.)

set -u
OK=0; BAD=0; WARN=0
pass(){ printf "  ✅ %-26s %s\n" "$1" "${2:-}"; OK=$((OK+1)); }
fail(){ printf "  ❌ %-26s %s\n" "$1" "${2:-}"; BAD=$((BAD+1)); }
warn(){ printf "  ⚠️  %-26s %s\n" "$1" "${2:-}"; WARN=$((WARN+1)); }

getenv(){ grep -E "^$2=" "$1" 2>/dev/null | cut -d= -f2- | tr -d '"'"'" | tr -d '\r'; }

check_system(){
  local LABEL="$1" ENVF="$2" CONT="$3" PORT="$4"
  echo ""
  echo "══════ $LABEL ══════"

  # ── الذكاء الاصطناعي (من جوه الكونتينر — ده اللي بيشتغل فعلاً) ──
  local AI
  AI=$(docker exec "$CONT" python -c "
import ai_client
r = ai_client.generate_text('قول: OK', max_tokens=2000)
print(('RESP:' + (r or '').strip()[:20]) if r else 'EMPTY')
print('MODEL:' + (ai_client._ai_model() or 'default'))
" 2>&1 | tr '\n' ' ')
  if echo "$AI" | grep -q "RESP:"; then
    pass "OpenAI (نداء حي)" "$(echo "$AI" | grep -oE 'MODEL:[^ ]+')"
  else
    fail "OpenAI (نداء حي)" "البوت هيرد ردود جاهزة!"
  fi

  # ── قاعدة البيانات عبر PostgREST ──
  if docker exec "$CONT" python -c "
from core import db
db.table('employees').select('id').limit(1).execute()
" >/dev/null 2>&1; then
    pass "قاعدة البيانات (PostgREST)"
  else
    fail "قاعدة البيانات (PostgREST)" "الـCRM مش هيقرا داتا"
  fi

  # ── Supabase (المصادقة) ──
  local SU SK
  SU=$(getenv "$ENVF" SUPABASE_URL); SK=$(getenv "$ENVF" SUPABASE_ANON_KEY)
  if [ -n "$SU" ] && [ -n "$SK" ]; then
    local C
    C=$(curl -s -o /dev/null -w '%{http_code}' -m 15 "$SU/auth/v1/settings" -H "apikey: $SK" 2>/dev/null)
    [ "$C" = "200" ] && pass "Supabase (تسجيل الدخول)" || fail "Supabase (تسجيل الدخول)" "HTTP $C"
  else
    fail "Supabase" "مفيش URL أو ANON_KEY"
  fi

  # ── جيتواي الواتساب ──
  local WG
  WG=$(docker exec "$CONT" printenv WA_GATEWAY_URL 2>/dev/null)
  if [ -n "$WG" ]; then
    if docker exec "$CONT" python -c "
import urllib.request, os
urllib.request.urlopen(os.environ['WA_GATEWAY_URL'] + '/health', timeout=10).read()
" >/dev/null 2>&1; then
      pass "جيتواي الواتساب"
    else
      warn "جيتواي الواتساب" "مش رادّ على /health"
    fi
  else
    fail "جيتواي الواتساب" "WA_GATEWAY_URL ناقص"
  fi

  # ── حساب واتساب متصل فعلاً؟ ──
  local WACC
  WACC=$(docker exec "$CONT" python -c "
from core import db
r = db.table('wa_accounts').select('id').eq('status','connected').execute().data
print(len(r or []))
" 2>/dev/null | tr -d '[:space:]')
  if [ "${WACC:-0}" -gt 0 ] 2>/dev/null; then
    pass "رقم واتساب متصل" "$WACC رقم"
  else
    warn "رقم واتساب متصل" "مفيش — الرسايل والمتابعات مش هتتبعت"
  fi

  # ── ويبهوك التنبيهات (GET مابيبعتش رسالة) ──
  local AW
  AW=$(getenv "$ENVF" ALERT_WEBHOOK)
  if [ -n "$AW" ]; then
    local C
    C=$(curl -s -o /dev/null -w '%{http_code}' -m 15 "$AW" 2>/dev/null)
    [ "$C" = "200" ] && pass "ويبهوك التنبيهات (ديسكورد)" || fail "ويبهوك التنبيهات" "HTTP $C — التنبيهات مش هتوصل"
  else
    fail "ويبهوك التنبيهات" "ناقص"
  fi

  # ── سر الكرون ──
  local CS
  CS=$(getenv "$ENVF" CRON_SECRET)
  if [ -n "$CS" ]; then
    local C
    C=$(curl -s -o /dev/null -w '%{http_code}' -m 20 -X POST "http://127.0.0.1:$PORT/api/activity/sessions/sweep" -H "X-Cron-Secret: $CS" 2>/dev/null)
    [ "$C" = "200" ] && pass "سر الكرون" || fail "سر الكرون" "HTTP $C"
  else
    fail "سر الكرون" "ناقص"
  fi

  # ── ميتا (اختياري) ──
  local MT
  MT=$(getenv "$ENVF" META_ADS_TOKEN)
  if [ -n "$MT" ]; then
    local C
    C=$(curl -s -o /dev/null -w '%{http_code}' -m 20 "https://graph.facebook.com/v21.0/me?access_token=$MT" 2>/dev/null)
    [ "$C" = "200" ] && pass "توكن إعلانات ميتا" || warn "توكن إعلانات ميتا" "HTTP $C — غالباً منتهي"
  else
    printf "  —  %-26s %s\n" "توكن إعلانات ميتا" "مش مستخدم"
  fi
}

check_system "الصائب"   /root/gamified-crm/.env alsaeb-crm  5000
check_system "سكاي كيز" /srv/skykeys/.env       skykeys-crm 5020

echo ""
echo "══════ خدمات مشتركة ══════"
docker ps --filter name=n8n --format "{{.Status}}" | grep -q "Up" \
  && pass "n8n شغّال" "$(curl -s -m 5 http://127.0.0.1:5678/healthz 2>/dev/null)" \
  || fail "n8n" "واقف"

echo ""
echo "════════════════════════════════════"
printf "  سليم: %d   |   تحذير: %d   |   عطل: %d\n" "$OK" "$WARN" "$BAD"
echo "════════════════════════════════════"
[ "$BAD" -eq 0 ] && echo "  الدنيا تمام ✅" || echo "  فيه $BAD عطل محتاج تدخّل ⚠️"
exit 0
