#!/usr/bin/env bash
# برق — تحكّم مركزي خفيف (brain) في أسطول العوامل.
# بيشغّل تجهيز/مسح/عرض على أي سيرفر عامل عن بُعد عبر SSH.
# قايمة العوامل في: /opt/barq-fleet/workers.tsv   (سطر لكل عامل:  اسم<TAB>ssh_host)
#
# الاستخدام:
#   fleet.sh list                         عرض كل الشركات على كل العوامل
#   fleet.sh workers                      عرض العوامل
#   fleet.sh new <worker> <slug> "الاسم"  تجهيز شركة على عامل معيّن
#   fleet.sh remove <worker> <slug>       مسح شركة من عامل
set -euo pipefail
FLEET=/opt/barq-fleet/workers.tsv
host_of(){ awk -F'\t' -v w="$1" '$1==w{print $2}' "$FLEET"; }
[ -f "$FLEET" ] || { echo "مفيش عوامل مسجّلة في $FLEET"; echo "ضيف سطر:  <اسم العامل><TAB><ssh host>"; exit 1; }

cmd="${1:-list}"
case "$cmd" in
  workers) column -t -s$'\t' "$FLEET";;
  list)
    while IFS=$'\t' read -r w host; do [ -z "$w" ] && continue
      echo "═══ عامل: $w ($host) ═══"
      ssh -o ConnectTimeout=8 "$host" "bash /srv/_provision/list.sh" 2>/dev/null || echo "  ⚠ مش قادر أوصل للعامل"
    done < "$FLEET";;
  new)
    w="${2:?عامل}"; slug="${3:?slug}"; disp="${4:?اسم}"; host="$(host_of "$w")"
    [ -n "$host" ] || { echo "عامل مش معروف: $w"; exit 1; }
    ssh "$host" "cd /srv/_provision && ./provision.sh '$slug' '$disp'";;
  remove)
    w="${2:?عامل}"; slug="${3:?slug}"; host="$(host_of "$w")"
    [ -n "$host" ] || { echo "عامل مش معروف: $w"; exit 1; }
    ssh "$host" "/srv/_provision/deprovision.sh '$slug'";;
  *) echo "أمر مش معروف: $cmd"; exit 1;;
esac
