#!/usr/bin/env bash
# برق — مسح نسخة شركة بالكامل (مع نسخة احتياطية أوتوماتيك قبل المسح).
# الاستخدام:  deprovision.sh <slug> [--no-backup]
set -euo pipefail
ROOT=/srv/_provision; REGISTRY=$ROOT/instances.tsv
SLUG="${1:-}"; [ -n "$SLUG" ] || { echo "الاستخدام: deprovision.sh <slug> [--no-backup]"; exit 1; }
BACKUP=1; [ "${2:-}" = "--no-backup" ] && BACKUP=0
DIR=/srv/$SLUG

[ -d "$DIR" ] || { echo "❌ مفيش نسخة اسمها $SLUG"; exit 1; }

if [ "$BACKUP" = 1 ]; then
  B=/srv/backups/$SLUG-decommission-$(date +%Y%m%d); mkdir -p "$B"
  echo "▶ نسخة احتياطية في $B ..."
  docker exec "$SLUG-postgres" pg_dump -U app app 2>/dev/null | gzip > "$B/$SLUG-db.sql.gz" || echo "⚠ القاعدة مش رادة — تخطّي الـdump"
  tar czf "$B/srv-$SLUG.tgz" -C /srv "$SLUG" 2>/dev/null || true
  cp /etc/nginx/sites-available/$SLUG.conf "$B/" 2>/dev/null || true
  echo "  تم."
fi

echo "▶ مسح الستاك..."
export COMPOSE_PROJECT_NAME="$SLUG"
( cd "$DIR" && docker compose down -v 2>/dev/null ) || true
# أي كونتينر/فوليوم متبقي بالاسم
for c in $(docker ps -a --format '{{.Names}}' | grep "^$SLUG-"); do docker rm -f "$c" >/dev/null 2>&1 || true; done
for v in $(docker volume ls --format '{{.Name}}' | grep "^${SLUG}_"); do docker volume rm "$v" >/dev/null 2>&1 || true; done
rm -f /etc/nginx/sites-enabled/$SLUG.conf /etc/nginx/sites-available/$SLUG.conf
nginx -t >/dev/null 2>&1 && nginx -s reload 2>/dev/null || true
rm -rf "$DIR"
# شيل من السجل
if [ -f "$REGISTRY" ]; then grep -v "^$SLUG	" "$REGISTRY" > "$REGISTRY.tmp" 2>/dev/null || true; mv "$REGISTRY.tmp" "$REGISTRY" 2>/dev/null || true; fi

echo "✅ النسخة $SLUG اتمسحت بالكامل."
[ "$BACKUP" = 1 ] && echo "   الباكب: $B"
