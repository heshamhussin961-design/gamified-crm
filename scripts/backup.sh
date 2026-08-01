#!/bin/bash
# ═══════════════════════════════════════════════════════════════
#  نسخة احتياطية يومية — قاعدة البيانات + الملفات المرفوعة
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ المشكلة اللي بيحلها: النسخة الوحيدة الموجودة دلوقتي على **نفس
# قرص السيرفر**. لو القرص باظ أو الاستضافة قفلت الحساب، ٩٦٠٠ ليد
# وكل محادثات الواتساب بيروحوا مع بعض. نسخة على نفس الجهاز مش
# نسخة احتياطية — دي نسخة تانية من نفس المخاطرة.
#
# التشغيل:
#   bash /root/gamified-crm/scripts/backup.sh
#
# كرون يومي ٣ الفجر:
#   0 3 * * * bash /root/gamified-crm/scripts/backup.sh >> /var/log/alsaeb-backup.log 2>&1
#
# الرفع الخارجي **اختياري**: لو `BACKUP_REMOTE` متظبط في .env
# بيترفع بـrclone. لو مش متظبط، بيفضل محلي **وبيحذّرك** — عشان
# ماتفتكرش إنك متأمّن وإنت لأ.

set -uo pipefail

APP_DIR="${APP_DIR:-/root/gamified-crm}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/alsaeb}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
STAMP="$(date +%F_%H%M)"
LOG_TAG="[backup $STAMP]"

# shellcheck disable=SC1090
[ -f "$APP_DIR/.env" ] && set -a && . "$APP_DIR/.env" && set +a

PG_CONTAINER="${PG_CONTAINER:-alsaeb-postgres}"
BACKUP_REMOTE="${BACKUP_REMOTE:-}"
CRON_SECRET="${CRON_SECRET:-}"

mkdir -p "$BACKUP_DIR"
FAILED=0

log() { echo "$LOG_TAG $*"; }

# ── تنبيه الأونر لو فشل ──
# نسخة احتياطية بتفشل في صمت أسوأ من مفيش نسخة: بتديك إحساس أمان
# مزيّف لحد اليوم اللي تحتاجها فيه.
notify_failure() {
  local msg="$1"
  log "❌ $msg"
  if [ -n "$CRON_SECRET" ]; then
    curl -sS -m 20 -X POST "http://127.0.0.1:5000/api/backup/alert" \
      -H "X-Cron-Secret: $CRON_SECRET" \
      -H "Content-Type: application/json" \
      -d "{\"message\": \"$msg\"}" >/dev/null 2>&1 || true
  fi
}

# ═══ ١. قاعدة البيانات ═══
DB_FILE="$BACKUP_DIR/db_$STAMP.sql.gz"
log "بياخد نسخة من قاعدة البيانات…"
if docker exec "$PG_CONTAINER" pg_dumpall -U alsaeb 2>/dev/null | gzip > "$DB_FILE"; then
  SIZE=$(stat -c%s "$DB_FILE" 2>/dev/null || echo 0)
  # dump فاضي بيتكتب بنجاح وبيطلع ملف صغير. الحجم هو الفرق بين
  # «اتعملت» و«اتعملت وفيها حاجة».
  if [ "$SIZE" -lt 10000 ]; then
    notify_failure "نسخة قاعدة البيانات طلعت فاضية (${SIZE} بايت)"
    FAILED=1
  else
    log "✅ قاعدة البيانات: $(du -h "$DB_FILE" | cut -f1)"
  fi
else
  notify_failure "فشل pg_dumpall"
  FAILED=1
fi

# ═══ ٢. الملفات المرفوعة ═══
UP_SRC="${FILE_STORAGE_PATH_HOST:-/home/ubuntu/uploads}"
if [ -d "$UP_SRC" ]; then
  UP_FILE="$BACKUP_DIR/uploads_$STAMP.tar.gz"
  if tar -czf "$UP_FILE" -C "$(dirname "$UP_SRC")" "$(basename "$UP_SRC")" 2>/dev/null; then
    log "✅ الملفات: $(du -h "$UP_FILE" | cut -f1)"
  else
    log "⚠️ فشل ضغط الملفات المرفوعة"
  fi
else
  log "⚠️ مجلد الملفات مش موجود: $UP_SRC"
fi

# ═══ ٣. الرفع الخارجي ═══
if [ -n "$BACKUP_REMOTE" ]; then
  if command -v rclone >/dev/null 2>&1; then
    log "بيرفع لـ$BACKUP_REMOTE…"
    if rclone copy "$BACKUP_DIR" "$BACKUP_REMOTE" \
         --include "*_$STAMP.*" --transfers 2 2>&1 | tail -3; then
      log "✅ اترفع بره السيرفر"
    else
      notify_failure "الرفع الخارجي فشل — النسخة محلية بس"
      FAILED=1
    fi
  else
    notify_failure "BACKUP_REMOTE متظبط بس rclone مش متنصّب"
    FAILED=1
  fi
else
  # ⚠️ ده مش تحذير شكلي. من غير رفع خارجي، السكريبت ده بيعمل
  # نسخة على **نفس القرص** اللي بيحمي منه — يعني صفر حماية من
  # عطل القرص أو ضياع السيرفر.
  log "⚠️⚠️ مفيش BACKUP_REMOTE — النسخة على نفس السيرفر."
  log "     ده مابيحميش من عطل القرص. ظبّط rclone."
fi

# ═══ ٤. تنضيف القديم ═══
find "$BACKUP_DIR" -name "db_*.sql.gz" -mtime "+$KEEP_DAYS" -delete 2>/dev/null
find "$BACKUP_DIR" -name "uploads_*.tar.gz" -mtime "+$KEEP_DAYS" -delete 2>/dev/null

COUNT=$(find "$BACKUP_DIR" -name "db_*.sql.gz" | wc -l)
log "خلص. عدد النسخ المحفوظة: $COUNT (بنحتفظ بـ$KEEP_DAYS يوم)"
exit $FAILED
