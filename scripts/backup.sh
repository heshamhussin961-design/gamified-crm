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

# ⚠️ **ممنوع** نعمل `source` لملف .env.
# الملف فيه مفاتيح فيها رموز خاصة (`-` و`_` وأقواس)، وباش بيحاول
# ينفّذ أي سطر مايفهموش كأنه أمر — فبيطبع **المفتاح نفسه** في رسالة
# «command not found». والكرون بيكتب ده في اللوج كل ليلة، فالمفتاح
# يقعد في ملف نصّي على السيرفر للأبد.
# الحل: نقرا المتغيّر اللي محتاجينه بالاسم، من غير تنفيذ.
env_get() {
  local key="$1" default="${2:-}" val
  [ -f "$APP_DIR/.env" ] || { echo "$default"; return; }
  val=$(grep -E "^${key}=" "$APP_DIR/.env" | tail -1 | cut -d= -f2- \
        | sed -e 's/^["'"'"']//' -e 's/["'"'"']$//')
  echo "${val:-$default}"
}

PG_CONTAINER="$(env_get PG_CONTAINER alsaeb-postgres)"
BACKUP_REMOTE="$(env_get BACKUP_REMOTE)"
CRON_SECRET="$(env_get CRON_SECRET)"
FILE_STORAGE_PATH_HOST="$(env_get FILE_STORAGE_PATH_HOST /home/ubuntu/uploads)"
BACKUP_UPLOADS_DAY="$(env_get BACKUP_UPLOADS_DAY 1)"   # الاتنين
# رابط «مفتاح الرجل الميت» (healthchecks.io): لو السكربت ماشتغلش خالص
# — كرون اتمسح، سيرفر واقع — مفيش حد يبعت إنذار فشل. الخدمة دي بتنذر
# لما **مايجيهاش** ping. كان في `/root/backup_alsaeb.sh` (سكربت تاني
# بيعمل نسخة في نفس الدقيقة) واتنقل هنا عشان يفضل سكربت واحد.
BACKUP_PING_URL="$(env_get BACKUP_PING_URL)"

mkdir -p "$BACKUP_DIR"
# Avoid concurrent manual/cron runs changing a shared backup destination.
exec 9>"$BACKUP_DIR/backup.lock"
flock -n 9 || { echo "Backup already running"; exit 1; }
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
# Files can exceed local free space. Transfer incrementally to the configured
# remote; retain replaced versions and verify content, without staging a tar.
UP_SRC="$FILE_STORAGE_PATH_HOST"
TODAY_DOW="$(date +%u)"   # 1=الاتنين … 7=الأحد
if [ "$TODAY_DOW" != "$BACKUP_UPLOADS_DAY" ] && [ "${FORCE_UPLOADS:-0}" != "1" ]; then
  log "⏭️  الملفات بتتاخد يوم $BACKUP_UPLOADS_DAY بس (النهاردة $TODAY_DOW)"
  UP_SRC=""
fi
if [ -n "$UP_SRC" ] && [ -d "$UP_SRC" ]; then
  if [ -n "$BACKUP_REMOTE" ] && command -v rclone >/dev/null 2>&1; then
    FILE_ARGS=()
    [ "$(env_get BACKUP_REMOTE_ENCRYPTED 1)" = 1 ] || FILE_ARGS+=(--unencrypted)
    if python3 "$APP_DIR/scripts/backup_files.py" --source "$UP_SRC" --remote "$BACKUP_REMOTE" \
       --state "$BACKUP_DIR/files_status.json" "${FILE_ARGS[@]}"; then
      log "✅ الملفات محفوظة خارج السيرفر ومحتواها متحقق منه"
    else
      notify_failure "فشل نسخ الملفات أو التحقق منها؛ النسخ السابقة محفوظة"
      FAILED=1
    fi
  else
    notify_failure "تعذر نسخ الملفات: التخزين الخارجي غير جاهز؛ لم ننشئ أرشيفًا يملأ القرص"
    FAILED=1
  fi
elif [ -n "$UP_SRC" ]; then
  notify_failure "مجلد الملفات غير موجود"
  FAILED=1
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
find "$BACKUP_DIR" -name "uploads_*.tar.gz" -mtime "+${BACKUP_UPLOADS_KEEP_DAYS:-30}" -delete 2>/dev/null

COUNT=$(find "$BACKUP_DIR" -name "db_*.sql.gz" | wc -l)
log "خلص. عدد النسخ المحفوظة: $COUNT (بنحتفظ بـ$KEEP_DAYS يوم)"

# ═══ ٥. الحالة — لشاشة «صحة النظام» + مفتاح الرجل الميت ═══
# مجلد الملفات مربوط جوّه الكونتينر (/app/uploads)، فالتطبيق بيقرا الملف
# ده من غير ما يوصل لقرص السيرفر.
if [ -d "$FILE_STORAGE_PATH_HOST" ]; then
  mkdir -p "$FILE_STORAGE_PATH_HOST/_system"
  printf '{"at": "%s", "ok": %s, "db_bytes": %s, "remote": %s, "copies": %s}
'     "$(date -u +%FT%TZ)" "$([ "$FAILED" = 0 ] && echo true || echo false)"     "${SIZE:-0}" "$([ -n "$BACKUP_REMOTE" ] && echo true || echo false)" "$COUNT"     > "$FILE_STORAGE_PATH_HOST/_system/backup_status.json"
fi
if [ -n "$BACKUP_PING_URL" ]; then
  if [ "$FAILED" = 0 ]; then
    curl -fsS -m 10 --retry 3 "$BACKUP_PING_URL" >/dev/null 2>&1 || log "⚠️ ping فشل"
  else
    curl -fsS -m 10 --retry 3 "$BACKUP_PING_URL/fail" >/dev/null 2>&1 || true
  fi
fi
exit $FAILED
