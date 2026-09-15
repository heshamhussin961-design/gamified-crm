#!/bin/bash
# ═══════════════════════════════════════════════════════════════
#  إعدادات السيرفر من المشروع — nginx + crontab + deploy.sh
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ ليه: لحد ١٥ سبتمبر ٢٠٢٦ الإعدادات دي كانت **على السيرفر بس**. يومها
# اتصلّح عطل في nginx (طلبات بتتقفل وقت تجديد عمّال جونيكورن) — والإصلاح
# ماكانش ليه أي أثر في GitHub. سيرفر جديد أو عميل جديد = نفس العطل تاني،
# ومحدش فاكر اتصلّح إزاي. وكمان كان فيه سكربتين نسخ احتياطي في نفس
# الدقيقة ومحدش عارف مين الأساسي.
#
#   bash scripts/server_config.sh check   # السيرفر مطابق للمشروع؟ (exit 1 لو لأ)
#   bash scripts/server_config.sh apply   # ركّب — بياخد نسخة من القديم الأول
#
# `apply` بيرجّع nginx القديم لوحده لو `nginx -t` فشل.

set -uo pipefail
APP_DIR="${APP_DIR:-/root/gamified-crm}"
SRC="$APP_DIR/deploy/server"

# مصدر في المشروع → مكانه على السيرفر
MAP=(
  "nginx/alsaeb.conf:/etc/nginx/sites-enabled/alsaeb.conf"
  "nginx/ratelimit.conf:/etc/nginx/conf.d/ratelimit.conf"
  "nginx/security-headers.conf:/etc/nginx/snippets/security-headers.conf"
  "deploy.sh:/root/deploy.sh"
  "alsaeb-cron.sh:/root/alsaeb-cron.sh"
)

check() {
  local drift=0
  for pair in "${MAP[@]}"; do
    local rel="${pair%%:*}" live="${pair#*:}"
    if ! diff -q "$SRC/$rel" "$live" >/dev/null 2>&1; then
      echo "❌ مختلف: $live  (المشروع: deploy/server/$rel)"
      diff -u "$live" "$SRC/$rel" 2>/dev/null | head -20
      drift=1
    fi
  done
  if ! diff -q <(crontab -l 2>/dev/null) "$SRC/crontab" >/dev/null; then
    echo "❌ مختلف: crontab"
    diff -u <(crontab -l 2>/dev/null) "$SRC/crontab" | head -20
    drift=1
  fi
  [ "$drift" = 0 ] && echo "✅ السيرفر مطابق للمشروع"
  return $drift
}

apply() {
  local bak="/root/config-backups/$(date +%F_%H%M%S)"
  mkdir -p "$bak"
  crontab -l > "$bak/crontab" 2>/dev/null || true
  for pair in "${MAP[@]}"; do
    local rel="${pair%%:*}" live="${pair#*:}"
    [ -f "$live" ] && cp -p "$live" "$bak/$(echo "$rel" | tr / _)"
    install -m "$([[ $rel == *.sh ]] && echo 755 || echo 644)" "$SRC/$rel" "$live"
  done
  if ! nginx -t 2>&1 | tail -2; then
    echo "❌ nginx -t فشل — برجّع القديم من $bak"
    for pair in "${MAP[@]}"; do
      local rel="${pair%%:*}" live="${pair#*:}"
      [ -f "$bak/$(echo "$rel" | tr / _)" ] && cp -p "$bak/$(echo "$rel" | tr / _)" "$live"
    done
    return 1
  fi
  systemctl reload nginx
  crontab "$SRC/crontab"
  echo "✅ اتركّب. النسخة القديمة في $bak"
  check
}

case "${1:-check}" in
  check) check ;;
  apply) apply ;;
  *) echo "الاستخدام: $0 check|apply"; exit 2 ;;
esac
