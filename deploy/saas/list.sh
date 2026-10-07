#!/usr/bin/env bash
# برق — عرض كل النسخ على العامل ده وحالتها الحية.
set -euo pipefail
REGISTRY=/srv/_provision/instances.tsv
[ -f "$REGISTRY" ] || { echo "مفيش نسخ لسه."; exit 0; }
printf '%-14s %-28s %-26s %-6s %-6s\n' "SLUG" "الشركة" "الدومين" "بورت" "الحالة"
printf '%.0s─' {1..86}; echo
while IFS=$'\t' read -r slug disp dom port created; do
  [ -z "$slug" ] && continue
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1:$port/api/health" 2>/dev/null || echo '---')
  st="🔴"; [ "$code" = "200" ] && st="🟢"
  printf '%-14s %-28s %-26s %-6s %s %s\n' "$slug" "$disp" "$dom" "$port" "$st" "$code"
done < "$REGISTRY"
