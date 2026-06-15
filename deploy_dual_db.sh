#!/bin/bash
# ============================================================
# deploy_dual_db.sh — تقسيم الداتابيز: Supabase Auth + Local PostgreSQL
# شغّل على السيرفر بعد ما ترفع المشروع: bash deploy_dual_db.sh
# ============================================================

set -e  # stop on any error

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  AlSaeb CRM — Dual DB Deployment${NC}"
echo -e "${GREEN}========================================${NC}"

# ─── Step 0: Check we're in the right directory ───
if [ ! -f "docker-compose.yml" ] || [ ! -f "app.py" ]; then
    echo -e "${RED}ERROR: Run this script from the Gamified-CRM directory${NC}"
    echo "  cd /path/to/Gamified-CRM && bash deploy_dual_db.sh"
    exit 1
fi

if [ ! -f "schema_local.sql" ]; then
    echo -e "${RED}ERROR: schema_local.sql not found — make sure you uploaded all files${NC}"
    exit 1
fi

# ─── Step 1: Check .env exists ───
echo ""
echo -e "${YELLOW}[1/7] Checking .env file...${NC}"
if [ ! -f ".env" ]; then
    echo -e "${RED}.env not found! Creating from env.example...${NC}"
    cp env.example .env
    echo -e "${RED}>>> EDIT .env NOW with your real keys, then re-run this script <<<${NC}"
    echo "  nano .env"
    exit 1
fi

# Check critical env vars
source <(grep -E '^(SUPABASE_URL|SUPABASE_SERVICE_KEY|LOCAL_PG_PASSWORD)=' .env)
if [ -z "$SUPABASE_URL" ] || [ "$SUPABASE_URL" = "https://YOUR_PROJECT.supabase.co" ]; then
    echo -e "${RED}ERROR: SUPABASE_URL not set in .env — edit it first${NC}"
    exit 1
fi
if [ -z "$SUPABASE_SERVICE_KEY" ] || [ "$SUPABASE_SERVICE_KEY" = "your_service_role_key_here" ]; then
    echo -e "${RED}ERROR: SUPABASE_SERVICE_KEY not set in .env — edit it first${NC}"
    exit 1
fi
if [ -z "$LOCAL_PG_PASSWORD" ] || [ "$LOCAL_PG_PASSWORD" = "alsaeb_secret_2026" ]; then
    echo -e "${YELLOW}WARNING: Using default password 'alsaeb_secret_2026' — consider changing it${NC}"
fi
echo -e "${GREEN}✓ .env looks good${NC}"

# ─── Step 2: Install Docker if needed ───
echo ""
echo -e "${YELLOW}[2/7] Checking Docker...${NC}"
if ! command -v docker &> /dev/null; then
    echo "Installing Docker..."
    curl -fsSL https://get.docker.com | sh
    systemctl enable docker
    systemctl start docker
fi
if ! command -v docker compose &> /dev/null && ! docker compose version &> /dev/null; then
    echo "Installing docker-compose plugin..."
    apt-get update && apt-get install -y docker-compose-plugin
fi
echo -e "${GREEN}✓ Docker ready$(docker --version | grep -oP 'Docker version \K[0-9.]+')${NC}"

# ─── Step 3: Create uploads directory ───
echo ""
echo -e "${YELLOW}[3/7] Creating upload directories...${NC}"
mkdir -p /app/uploads/{documents,avatars,listings,brochures,imports,misc}
chmod -R 755 /app/uploads
echo -e "${GREEN}✓ /app/uploads created${NC}"

# ─── Step 4: Start PostgreSQL + PostgREST ───
echo ""
echo -e "${YELLOW}[4/7] Starting PostgreSQL + PostgREST...${NC}"
docker compose down 2>/dev/null || true
docker compose up -d --build postgres
echo "Waiting for PostgreSQL to be ready..."
sleep 5

# Wait for postgres to be healthy
for i in $(seq 1 30); do
    if docker compose exec -T postgres pg_isready -U alsaeb &>/dev/null; then
        break
    fi
    echo "  waiting... ($i/30)"
    sleep 2
done

# Verify schema loaded
TABLE_COUNT=$(docker compose exec -T postgres psql -U alsaeb -d alsaeb -t -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';" 2>/dev/null | tr -d ' ')
echo "  Tables found: $TABLE_COUNT"

if [ "$TABLE_COUNT" -lt 50 ]; then
    echo -e "${YELLOW}  Schema incomplete — loading schema_local.sql...${NC}"
    docker compose exec -T postgres psql -U alsaeb -d alsaeb < schema_local.sql
    TABLE_COUNT=$(docker compose exec -T postgres psql -U alsaeb -d alsaeb -t -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';" | tr -d ' ')
    echo "  Tables after schema load: $TABLE_COUNT"
fi

# Start PostgREST
docker compose up -d postgrest
sleep 3
echo -e "${GREEN}✓ PostgreSQL ($TABLE_COUNT tables) + PostgREST running${NC}"

# ─── Step 5: Migrate data from Supabase ───
echo ""
echo -e "${YELLOW}[5/7] Migrating data from Supabase...${NC}"

# Build app container first (we need Python + deps)
docker compose build app

# Dry run first
echo "  Running dry-run..."
docker compose run --rm --no-deps app python scripts/migrate_to_local.py --dry-run 2>&1 | tee /tmp/migrate_dry.log

echo ""
echo -e "${YELLOW}  ─── DRY RUN COMPLETE ───${NC}"
echo -e "  Check the numbers above. Do they match your Supabase data?"
echo ""
read -p "  Proceed with ACTUAL migration? (y/n): " CONFIRM

if [ "$CONFIRM" = "y" ] || [ "$CONFIRM" = "Y" ]; then
    echo "  Migrating data..."
    docker compose run --rm app python scripts/migrate_to_local.py --storage 2>&1 | tee /tmp/migrate_actual.log
    echo -e "${GREEN}✓ Data migration complete${NC}"
else
    echo -e "${YELLOW}  Skipped migration — you can run it later:${NC}"
    echo "  docker compose run --rm app python scripts/migrate_to_local.py --storage"
fi

# ─── Step 6: Verify data ───
echo ""
echo -e "${YELLOW}[6/7] Verifying data...${NC}"
echo "  Row counts in local PostgreSQL:"
docker compose exec -T postgres psql -U alsaeb -d alsaeb -c "
SELECT 'employees' as table_name, count(*) FROM employees
UNION ALL SELECT 'leads', count(*) FROM leads
UNION ALL SELECT 'actions_log', count(*) FROM actions_log
UNION ALL SELECT 'whatsapp_messages', count(*) FROM whatsapp_messages
UNION ALL SELECT 'documents', count(*) FROM documents
UNION ALL SELECT 'quests', count(*) FROM quests
UNION ALL SELECT 'leaderboard', count(*) FROM leaderboard
UNION ALL SELECT 'competitions', count(*) FROM competitions
ORDER BY 1;
"

echo ""
echo -e "${GREEN}✓ Compare these numbers with your Supabase dashboard${NC}"

# ─── Step 7: Start Flask app ───
echo ""
echo -e "${YELLOW}[7/7] Starting Flask app...${NC}"
docker compose up -d app
sleep 5

# Health check
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5000/api/config 2>/dev/null || echo "000")
if [ "$HTTP_CODE" = "200" ]; then
    echo -e "${GREEN}✓ Flask app is running! (HTTP $HTTP_CODE)${NC}"
else
    echo -e "${RED}⚠ Flask returned HTTP $HTTP_CODE — check logs:${NC}"
    echo "  docker compose logs app --tail 30"
fi

# ─── Summary ───
echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  DEPLOYMENT COMPLETE${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo "  Services running:"
docker compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}" 2>/dev/null || docker compose ps
echo ""
echo "  Next steps:"
echo "  1. Configure Nginx (see nginx-files.conf)"
echo "  2. Test: curl http://YOUR_IP/api/health"
echo "  3. Open /admin in browser and verify data"
echo "  4. Setup backups (see FULL_DOCUMENTATION.md)"
echo ""
echo -e "  ${YELLOW}⚠ Keep Supabase data for 1-2 weeks as backup${NC}"
echo -e "  ${YELLOW}  Don't delete anything from Supabase yet!${NC}"
echo ""
