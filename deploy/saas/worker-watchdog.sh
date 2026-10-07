#!/usr/bin/env bash
# برق — مراقب نسخ العامل. بيقرا سجل الشركات ويفحص كل نسخة محليًا،
# وبيبعت إنذار ديسكورد لما حالة أي شركة تتغيّر (مش كل دقيقة).
# بيتحط في كرون كل ٥ دقايق على كل سيرفر عامل.
set -u
WEBHOOK="$(cat /opt/barq-watchdog/webhook.txt 2>/dev/null | tr -d '\r\n')"
REGISTRY=/srv/_provision/instances.tsv
STATE_DIR=/opt/barq-watchdog/instances; mkdir -p "$STATE_DIR"
FROM="$(hostname)"
[ -f "$REGISTRY" ] || exit 0

notify(){ [ -z "$WEBHOOK" ] && return
  curl -s -m 10 -H 'Content-Type: application/json' -d "$(printf '{"embeds":[{"title":%s,"description":%s,"color":%s,"footer":{"text":"عامل %s"}}]}' \
    "$(printf '%s' "$1"|python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()))')" \
    "$(printf '%s' "$2"|python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()))')" "$3" "$FROM")" "$WEBHOOK" >/dev/null 2>&1; }

while IFS=$'\t' read -r slug disp dom port created; do
  [ -z "$slug" ] && continue
  sf="$STATE_DIR/$slug.state"; prev="$(cat "$sf" 2>/dev/null || echo up)"
  code="$(curl -s -o /dev/null -m 12 -w '%{http_code}' "http://127.0.0.1:$port/api/health/deep" 2>/dev/null)"
  [ "$code" = "200" ] && now=up || now=down
  if [ "$now" = down ] && [ "$prev" = up ]; then echo down >"$sf"
    notify "🔴 $disp واقعة" "النسخة $slug ($dom) — /api/health/deep رجّع ${code:-timeout}. افحص فورًا." 15158332
  elif [ "$now" = up ] && [ "$prev" = down ]; then echo up >"$sf"
    notify "🟢 $disp رجعت" "$disp ($dom) رجعت سليمة." 3066993
  else echo "$now" >"$sf"; fi
done < "$REGISTRY"
