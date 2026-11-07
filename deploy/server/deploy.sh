#!/bin/bash
set -euo pipefail
exec 9>/run/lock/alsaeb-deploy.lock
flock -n 9 || { echo 'Another release is running'; exit 1; }
cd /root/gamified-crm

CHANGED=$(git status --porcelain | grep -v '^??' || true)
if [ -n "$CHANGED" ]; then
  echo "═══════════════════════════════════════════"
  echo "❌ النشر اتوقف — فيه تعديلات على السيرفر"
  echo "═══════════════════════════════════════════"
  echo "$CHANGED"
  echo ""
  echo "التعديلات دي مش على GitHub، والنشر مش هيكتب فوقها."
  echo ""
  echo "لو التعديلات دي مهمة:"
  echo "  انقلها لجهازك وارفعها من هناك"
  echo "لو مش مهمة:"
  echo "  cd /root/gamified-crm && git checkout -- ."
  exit 1
fi

echo "🔄 سحب التحديثات..."
git fetch origin main
EXPECTED=${1:-$(git rev-parse origin/main)}
[[ "$EXPECTED" =~ ^[0-9a-f]{40}$ ]] || { echo 'Invalid release revision'; exit 1; }
git merge-base --is-ancestor "$EXPECTED" origin/main
# Refuse stale/out-of-order releases instead of silently deploying another commit.
git merge-base --is-ancestor HEAD "$EXPECTED"
git merge --ff-only "$EXPECTED"
test "$(git rev-parse HEAD)" = "$EXPECTED"

# Build the React UI before restarting anything. The server needs no Node install.
test "$(df -Pk /var/www/alsaeb-app | awk 'NR==2 {print $4}')" -gt 8388608
UI_IMAGE="alsaeb-ui:$EXPECTED"
UI_CONTAINER="alsaeb-ui-export-$$"
UI_STAGE=$(mktemp -d /root/alsaeb-ui-release.XXXXXX)
cleanup() {
  docker rm "$UI_CONTAINER" >/dev/null 2>&1 || true
  rm -rf -- "$UI_STAGE"
}
trap cleanup EXIT
docker build -f deploy/server/Dockerfile.ui -t "$UI_IMAGE" crm-ui
docker create --name "$UI_CONTAINER" "$UI_IMAGE" >/dev/null
docker cp "$UI_CONTAINER:/dist/." "$UI_STAGE"
# ── دمج الأصول الصغيّرة قبل بناء الصورة ──
# ٣١ ملف JS/CSS صغير كانوا ٣١ رحلة ذهاب وعودة عند كل فتح للصفحة.
# القايمة في static/bundles.json — القالب بيقرا منها برضه.
# لو السطر ده فشل، القالب بيرجع للملفات المنفصلة تلقائيًا:
# الصفحة بتبقى أبطأ، مش مكسورة. عشان كده `|| true` مش `set -e`.
echo "📦 دمج الأصول..."
python3 tools/build_assets.py || echo "⚠️  الدمج فشل — هنكمّل بالملفات المنفصلة"

echo "🔨 إعادة البناء..."
docker compose up -d --build app
# ⚠️ `up -d` على كل الخدمات كمان — مش تكرار.
# السطر اللي فوق بيلمس `app` بس، فأي خدمة جديدة في
# docker-compose.yml (زي `autoheal`) مكانتش بتتعمل أبدًا على
# السيرفر رغم إنها مرفوعة على جيت. `up -d` مابيعيدش تشغيل غير
# اللي إعداده اتغيّر فعلاً، فده رخيص وآمن.
docker compose up -d
for attempt in $(seq 1 60); do
  if [ "$(docker inspect --format '{{.State.Health.Status}}' alsaeb-crm)" = healthy ]; then break; fi
  sleep 2
done
test "$(docker inspect --format '{{.State.Health.Status}}' alsaeb-crm)" = healthy
docker exec -w /app alsaeb-crm python scripts/migrate.py
python3 deploy/server/publish_ui.py --source "$UI_STAGE" --destination /var/www/alsaeb-app \
  --commit "$EXPECTED" --public-url https://al-saeb-crm.online/app/
echo "✅ تم النشر"
