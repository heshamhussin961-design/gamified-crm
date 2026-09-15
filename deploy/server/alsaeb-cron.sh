#!/bin/bash
set -u
BASE="http://127.0.0.1:5000"
SECRET=$(grep -E '^CRON_SECRET=' /root/gamified-crm/.env | cut -d= -f2- | tr -d "\"'")
LOG=/var/log/alsaeb-cron.log
log(){ echo "[$(date '+%F %T')] $*" >> "$LOG"; }
call(){
  local out
  if [ -n "${3:-}" ]; then
    out=$(curl -sS -m 120 -X POST "$BASE$2" -H "X-Cron-Secret: $SECRET" -H "Content-Type: application/json" -d "$3" 2>&1)
  else
    out=$(curl -sS -m 120 -X POST "$BASE$2" -H "X-Cron-Secret: $SECRET" 2>&1)
  fi
  log "$1 -> ${out:0:200}"
}
case "${1:-}" in
  escalations) call escalations /api/escalations/run ;;
  followups)   call followups /api/bot/followups/run; call sweep /api/leads/followup-sweep ;;
  outreach)    call outreach /api/bot/outreach/run ;;
  cleanup)     call cleanup /api/admin/cleanup '{"message_days":180,"log_days":90}' ;;
  keepalive)   log "keepalive -> $(curl -sS -m 60 "$BASE/api/keepalive" 2>&1 | head -c 120)" ;;
  autocheckout) call autocheckout /api/attendance/auto-checkout ;;
  hotleads)    call hotleads /api/leads/hot-noreply/run ;;
  chatpurge)   call chatpurge /api/chat/purge ;;
  weeklyreport) call weeklyreport /api/reports/weekly-performance/notify ;;
  briefing)    call briefing /api/agent/briefing/notify ;;
  sessions)    call sessions /api/activity/sessions/sweep ;;
  autocheckout) call autocheckout /api/attendance/auto-checkout ;;
  *) echo "usage: $0 {escalations|followups|outreach|cleanup|keepalive|autocheckout|sessions}"; exit 1 ;;
esac
