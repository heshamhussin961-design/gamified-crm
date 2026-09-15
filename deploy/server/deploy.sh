#!/bin/bash
set -e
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
git pull --ff-only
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
sleep 8
docker ps --format '{{.Names}} {{.Status}}' | grep alsaeb-crm
echo "✅ تم النشر"
