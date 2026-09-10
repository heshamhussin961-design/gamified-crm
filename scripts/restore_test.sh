#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════
#  تجربة استرجاع النسخة الاحتياطية
# ══════════════════════════════════════════════════════════════════
#
#  ⚠️ ليه ده موجود:
#
#  نسخة ما اترجعتش ولا مرة **مش نسخة** — هي ملف مضغوط بتتمنى إنه
#  سليم. والملف ممكن يبقى ناقص، أو مفتاح التشفير اتغيّر، أو السكيما
#  اتطوّرت بحيث إن نسخة قديمة مابتركّبش. كل ده مابيتكشفش غير في
#  اليوم اللي تحتاجها فيه — وساعتها بيبقى متأخر.
#
#  السكربت ده بيرجّع أحدث نسخة على **قاعدة مؤقتة** ويعدّ الجداول
#  والصفوف ويقارنها بالإنتاج، وبعدين بيمسح القاعدة المؤقتة.
#
#  ─── الأمان ───
#
#  ⚠️ القاعدة المؤقتة اسمها ثابت وواضح (`restore_test_<تاريخ>`)،
#  والسكربت **بيرفض** يشتغل لو الاسم ده قريب من اسم قاعدة الإنتاج.
#  الإنتاج مابيتلمسش خالص — لا قراءة مدمّرة ولا كتابة.
#
#  التشغيل (على السيرفر):
#      bash /root/gamified-crm/scripts/restore_test.sh
#
#  شغّله **مرة كل شهر**. لو فشل، النسخ بتاعتك وهمية وانت فاكرها
#  حقيقية — وده أخطر من إنك تعرف إنك من غير نسخ.
# ══════════════════════════════════════════════════════════════════
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/root/backups}"
PROD_DB="${PROD_DB:-alsaeb}"
DB_USER="${DB_USER:-alsaeb}"
PG_CONTAINER="${PG_CONTAINER:-alsaeb-postgres}"
TEST_DB="restore_test_$(date +%Y%m%d_%H%M%S)"

RED=$'\033[31m'; GREEN=$'\033[32m'; DIM=$'\033[2m'; YEL=$'\033[33m'; OFF=$'\033[0m'

say()  { echo "$*"; }
fail() { echo "${RED}✗ $*${OFF}"; exit 1; }

# ⚠️ حاجز أخير قبل أي أمر بيمسح: الاسم لازم يبدأ بـrestore_test_.
# من غيره، غلطة في متغيّر بيئة ممكن تمسح قاعدة الإنتاج.
guard_name() {
  case "$1" in
    restore_test_*) : ;;
    *) fail "اسم قاعدة الاختبار مش آمن: $1" ;;
  esac
  [ "$1" != "$PROD_DB" ] || fail "اسم قاعدة الاختبار = الإنتاج! اتوقفنا."
}

cleanup() {
  guard_name "$TEST_DB"
  docker exec "$PG_CONTAINER" psql -U "$DB_USER" -d postgres \
    -c "DROP DATABASE IF EXISTS \"$TEST_DB\";" >/dev/null 2>&1 || true
}
trap cleanup EXIT

say "${DIM}══ تجربة استرجاع — $(date '+%F %T') ══${OFF}"

# ─── ١. أحدث نسخة ───
LATEST="$(ls -t "$BACKUP_DIR"/db_*.sql.gz 2>/dev/null | head -1 || true)"
[ -n "$LATEST" ] || fail "مفيش أي نسخة في $BACKUP_DIR"

SIZE_MB=$(( $(stat -c%s "$LATEST") / 1024 / 1024 ))
say "النسخة : $(basename "$LATEST") · ${SIZE_MB}MB · $(date -r "$LATEST" '+%F %H:%M')"

# ⚠️ نسخة أقدم من يومين معناها إن الكرون واقف — والملف نفسه ممكن
# يبقى سليم تمامًا، فالفحص ده منفصل عن نجاح الاسترجاع.
AGE_H=$(( ( $(date +%s) - $(stat -c%Y "$LATEST") ) / 3600 ))
if [ "$AGE_H" -gt 48 ]; then
  say "${YEL}⚠ أحدث نسخة عمرها ${AGE_H} ساعة — الكرون واقف؟${OFF}"
fi

# ─── ٢. الملف نفسه سليم؟ ───
gzip -t "$LATEST" 2>/dev/null || fail "الملف المضغوط تالف — النسخة دي مش صالحة"
say "${GREEN}✓${OFF} الضغط سليم"

# ─── ٣. قاعدة مؤقتة ───
guard_name "$TEST_DB"
docker exec "$PG_CONTAINER" psql -U "$DB_USER" -d postgres \
  -c "CREATE DATABASE \"$TEST_DB\";" >/dev/null \
  || fail "مقدرناش نعمل قاعدة مؤقتة"
say "${GREEN}✓${OFF} قاعدة مؤقتة: $TEST_DB"

# ─── ٤. الاسترجاع ───
say "${DIM}جاري الاسترجاع…${OFF}"
if ! gunzip -c "$LATEST" | docker exec -i "$PG_CONTAINER" \
     psql -U "$DB_USER" -d "$TEST_DB" -v ON_ERROR_STOP=0 >/dev/null 2>/tmp/restore_err.log; then
  say "${YEL}⚠ الاسترجاع طلّع تحذيرات — بنكمّل ونقارن الأرقام${OFF}"
fi

# ─── ٥. المقارنة بالإنتاج ───
q() { docker exec "$PG_CONTAINER" psql -U "$DB_USER" -d "$1" -tAc "$2" 2>/dev/null | tr -d '[:space:]'; }

P_TABLES=$(q "$PROD_DB" "SELECT count(*) FROM pg_tables WHERE schemaname='public';")
T_TABLES=$(q "$TEST_DB" "SELECT count(*) FROM pg_tables WHERE schemaname='public';")
say ""
printf "  %-16s الإنتاج %-8s المسترجَع %s\n" "الجداول" "$P_TABLES" "$T_TABLES"

FAILED=0
[ "${T_TABLES:-0}" -gt 0 ] || { say "${RED}  مفيش أي جدول اترجع${OFF}"; FAILED=1; }

# الجداول اللي لو ناقصة يبقى الاسترجاع مالوش قيمة
for t in leads employees actions_log chat_messages; do
  P=$(q "$PROD_DB" "SELECT count(*) FROM $t;" || echo "?")
  T=$(q "$TEST_DB"  "SELECT count(*) FROM $t;" || echo "?")
  MARK="${GREEN}✓${OFF}"
  # ⚠️ **صفر في المسترجَع مش فشل لو الإنتاج نفسه صفر.**
  #
  # أول تشغيلة (١٠ سبتمبر) طلّعت «فشل» على `chat_messages` —
  # والجدول فاضي في الإنتاج أصلاً، لأن رسايل الشات بتتمسح كل
  # ٢٤ ساعة بالكرون. الاسترجاع كان مضبوط ١٠٠٪.
  #
  # فحص بيصرخ من غير سبب بيتجاهل بعد تالت مرة، وساعتها بيبقى
  # أوحش من مفيش فحص. المقارنة بقت بالإنتاج مش بصفر مطلق.
  # فرق بسيط طبيعي: النسخة اتاخدت من ساعات والإنتاج بيتحرّك.
  if [ "$T" = "?" ]; then
    MARK="${RED}✗${OFF}"; FAILED=1
  elif [ "${P:-0}" -gt 0 ] 2>/dev/null && [ "${T:-0}" -eq 0 ] 2>/dev/null; then
    MARK="${RED}✗${OFF}"; FAILED=1
  elif [ "${P:-0}" -eq 0 ] 2>/dev/null && [ "${T:-0}" -eq 0 ] 2>/dev/null; then
    MARK="${DIM}—${OFF}"   # فاضي في الاتنين — مطابق
  fi
  printf "  %s %-14s الإنتاج %-8s المسترجَع %s\n" "$MARK" "$t" "$P" "$T"
done

say ""
if [ "$FAILED" -eq 0 ]; then
  say "${GREEN}✓ النسخة سليمة وقابلة للاسترجاع${OFF}"
  exit 0
fi
say "${RED}✗ الاسترجاع ناقص — راجع /tmp/restore_err.log${OFF}"
exit 1
