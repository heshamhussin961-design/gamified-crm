#!/usr/bin/env bash
# برق — تجهيز نسخة شركة جديدة معزولة بالكامل على سيرفر العامل.
# الاستخدام:  provision.sh <slug> "<اسم الشركة>" [--seed] [--no-tls]
#   slug: حروف صغيرة وأرقام وشرطة (بيبقى اسم الساب دومين: <slug>.barq360.ae)
# بيعمل: مجلد معزول + كومبوز + .env بسيكرتس فريدة + يرفع الستاك + يحمّل السكيما
#        + nginx + TLS + يسجّل في السجل المركزي. كله idempotent (مابيكسرش لو اتعاد).
set -euo pipefail
umask 077

ROOT=/srv/_provision
TEMPLATE=/srv/_template
REGISTRY=$ROOT/instances.tsv
BASE_DOMAIN=barq360.ae
PORT_START=5100

die(){ echo "❌ $*" >&2; exit 1; }
rand(){ head -c32 /dev/urandom | base64 | tr -dc 'a-zA-Z0-9' | head -c40; }

SLUG="${1:-}"; DISPLAY="${2:-}"; shift 2 2>/dev/null || true
SEED=0; TLS=1
for a in "$@"; do case "$a" in --seed) SEED=1;; --no-tls) TLS=0;; esac; done

[ -n "$SLUG" ] && [ -n "$DISPLAY" ] || die "الاستخدام: provision.sh <slug> \"<اسم الشركة>\" [--seed] [--no-tls]"
echo "$SLUG" | grep -qE '^[a-z0-9]([a-z0-9-]{1,30}[a-z0-9])$' || die "slug غلط: حروف صغيرة/أرقام/شرطة بس (2-32 حرف)"
DIR=/srv/$SLUG; DOMAIN=$SLUG.$BASE_DOMAIN
mkdir -p "$ROOT"; touch "$REGISTRY"

grep -q "^$SLUG	" "$REGISTRY" && die "النسخة '$SLUG' موجودة بالفعل في السجل. امسحها الأول لو عايز تعيدها."
[ -d "$DIR" ] && die "المجلد $DIR موجود بالفعل."

# بورت فريد: أكبر بورت مستخدم + 1 (أو البداية)
USED_MAX=$(awk -F'\t' 'NR>0{print $4}' "$REGISTRY" | sort -n | tail -1)
APP_PORT=$(( ${USED_MAX:-$((PORT_START-1))} + 1 )); [ "$APP_PORT" -lt "$PORT_START" ] && APP_PORT=$PORT_START

echo "▶ تجهيز نسخة: $DISPLAY  ($DOMAIN)  بورت $APP_PORT"
mkdir -p "$DIR/uploads"
chown -R 1000:1000 "$DIR/uploads"   # المستخدم app جوه الكونتينر (uid 1000) لازم يكتب فيه

# ── 1) .env بسيكرتس فريدة + إعدادات المصادقة المشتركة ──
cp "$TEMPLATE/env.example" "$DIR/.env"
setv(){ grep -q "^$1=" "$DIR/.env" && sed -i "s#^$1=.*#$1=$2#" "$DIR/.env" || echo "$1=$2" >> "$DIR/.env"; }
PGPW=$(rand); JWT=$(rand); setv LOCAL_PG_PASSWORD "$PGPW"
setv POSTGREST_JWT_SECRET "$JWT"; setv FILE_SIGN_KEY "$(rand)"
setv SECRET_KEY "$(rand)"; setv CRON_SECRET "$(rand)"; setv WA_GATEWAY_SECRET "$(rand)"
setv FILE_STORAGE_PATH "/app/uploads"; setv FILE_STORAGE_URL "/files"
setv FLASK_ENV production; setv FLASK_DEBUG 0
setv LANDING_ROOT_REDIRECT 1   # الدومين لوحده يحوّل على /admin بدل 404
setv COMPANY_NAME "$DISPLAY"; setv PUBLIC_URL "https://$DOMAIN"
setv SLUG "$SLUG"; setv APP_PORT "$APP_PORT"
# Shared Auth is supported; bootstrap must never adopt/reset an existing identity.
[ -f "$ROOT/shared.env" ] && while IFS='=' read -r k v; do [ -n "$k" ] && setv "$k" "$v"; done < <(grep -E '^(SUPABASE_URL|SUPABASE_ANON_KEY|SUPABASE_SERVICE_KEY|OPENAI_API_KEY)=' "$ROOT/shared.env")

# ── 2) كومبوز النسخة ──
cp "$TEMPLATE/../_provision/compose.tmpl.yml" "$DIR/docker-compose.yml" 2>/dev/null || cp "$ROOT/compose.tmpl.yml" "$DIR/docker-compose.yml"

# ── 3) رفع الستاك (مشروع معزول باسم السلج) ──
export COMPOSE_PROJECT_NAME="$SLUG"
( cd "$DIR" && docker compose up -d )

# ── 4) تحميل السكيما الذهبية (بنية مطابقة للإنتاج — ٩٨ جدول) ──
echo "▶ تحميل السكيما..."
for i in $(seq 1 30); do docker exec "$SLUG-postgres" pg_isready -U app -d app >/dev/null 2>&1 && break; sleep 2; done
# دور stub اللي الـGRANTs بتشاور عليه (مش مستخدم فعليًا — كل نسخة معزولة وبتشتغل بدور app)
docker exec "$SLUG-postgres" psql -U app -d app -c "DO \$\$ BEGIN CREATE ROLE alsaeb_api; EXCEPTION WHEN duplicate_object THEN NULL; END \$\$;" >/dev/null 2>&1 || true
docker cp "$ROOT/golden-schema.sql" "$SLUG-postgres:/tmp/schema.sql"
docker exec "$SLUG-postgres" psql -U app -d app -v ON_ERROR_STOP=1 -f /tmp/schema.sql >/dev/null \
  || die "فشل تجهيز قاعدة الشركة؛ النسخة لم تُسجّل كجاهزة"
if [ "$SEED" = 1 ] && [ -f "$TEMPLATE/seed_demo.sql" ]; then
  docker cp "$TEMPLATE/seed_demo.sql" "$SLUG-postgres:/tmp/seed.sql"
  docker exec "$SLUG-postgres" psql -U app -d app -v ON_ERROR_STOP=1 -f /tmp/seed.sql >/dev/null \
    || die "فشل تجهيز بيانات التجربة"
fi
# صف الشركة الافتراضي (النظام multi-tenant — الموظفين مربوطين بيه)
ORG_ID=00000000-0000-0000-0000-000000000001
docker exec -i "$SLUG-postgres" psql -U app -d app -v ON_ERROR_STOP=1 \
  --set=org="$ORG_ID" --set=display="$DISPLAY" --set=slug="$SLUG" >/dev/null <<'SQL'
INSERT INTO organizations (id,name,slug,plan,is_active)
VALUES (:'org',:'display',:'slug','pro',true)
ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name,slug=EXCLUDED.slug;
SQL

# PostgREST بيكاش السكيما وقت الإقلاع — لازم يعيد قراءتها بعد التحميل
docker restart "$SLUG-postgrest" >/dev/null 2>&1; sleep 6

# ── 4.5) أول حساب «مالك» للشركة ──
OWNER_EMAIL="owner@$DOMAIN"
OWNER_PASS="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
echo "▶ إنشاء حساب المالك..."
for i in $(seq 1 20); do [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$APP_PORT/api/health 2>/dev/null)" = 200 ] && break; sleep 2; done
docker cp "$ROOT/bootstrap_owner.py" "$SLUG-crm:/app/bootstrap_owner.py" >/dev/null 2>&1
if printf '%s\n' "$OWNER_PASS" | docker exec -i "$SLUG-crm" python /app/bootstrap_owner.py "$OWNER_EMAIL" --password-stdin "$DISPLAY" | grep -q OWNER_OK; then
  OWNER_DONE=1
  printf 'email=%s\npassword=%s\n' "$OWNER_EMAIL" "$OWNER_PASS" > "$DIR/owner-access.txt"
  chmod 600 "$DIR/owner-access.txt"
else
  die "لم يتم إنشاء حساب جديد؛ الحسابات الموجودة لم تتغير. النسخة ليست جاهزة"
fi

# ── 5) nginx + TLS ──
NGINX_AVAIL=/etc/nginx/sites-available/$SLUG.conf
sed -e "s#__DOMAIN__#$DOMAIN#g" -e "s#__APP_PORT__#$APP_PORT#g" "$ROOT/nginx.tmpl.conf" > "$NGINX_AVAIL"
ln -sf "$NGINX_AVAIL" /etc/nginx/sites-enabled/$SLUG.conf
nginx -t >/dev/null 2>&1 && nginx -s reload
if [ "$TLS" = 1 ]; then
  certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m office@barq360.ae --redirect >/dev/null 2>&1 \
    && echo "✔ TLS اتفعّل لـ$DOMAIN" || echo "⚠ TLS فشل — افحص إن DNS لـ$DOMAIN بيشاور على السيرفر ده، وبعدين: certbot --nginx -d $DOMAIN"
fi

# ── 6) تسجيل في السجل المركزي ──
printf '%s\t%s\t%s\t%s\t%s\n' "$SLUG" "$DISPLAY" "$DOMAIN" "$APP_PORT" "$(date -u +%Y-%m-%dT%H:%MZ)" >> "$REGISTRY"

echo ""
echo "✅ النسخة جاهزة:"
echo "   الشركة : $DISPLAY"
echo "   الرابط : https://$DOMAIN"
echo "   البورت : 127.0.0.1:$APP_PORT"
echo "   المجلد : $DIR"
echo "   الحالة : $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$APP_PORT/api/health || echo '؟')"
if [ "${OWNER_DONE:-0}" = 1 ]; then
  echo ""
  echo "   بيانات الوصول محفوظة بملف خاص بالمسؤول: $DIR/owner-access.txt"
fi
