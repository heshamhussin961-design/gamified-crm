"""Complete the single-company schema after applying the original migrations."""
import os
import psycopg2
from psycopg2 import sql

SCOPED = ("account_devices", "agent_messages", "agent_runs", "app_settings", "chat_messages",
          "chat_typing", "employee_ref_codes", "ip_geo_cache", "lead_views", "meta_leadgen_events",
          "wa_access_log", "wa_holds", "wa_qual_sessions")

def finish():
    org = os.environ["DEFAULT_ORG_ID"]
    with psycopg2.connect(os.environ["LOCAL_PG_DSN"]) as conn, conn.cursor() as q:
        q.execute("SELECT id::text,slug FROM organizations")
        if q.fetchall() != [(org, "saeb-construction")]:
            raise ValueError("This setup is only for the dedicated construction database")
        for name in SCOPED:
            q.execute(sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS organization_id uuid NOT NULL "
                              "DEFAULT {} REFERENCES organizations(id)").format(sql.Identifier(name), sql.Literal(org)))
            q.execute(sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} (organization_id)").format(
                sql.Identifier("idx_" + name + "_org"), sql.Identifier(name)))
        q.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO alsaeb_api")
        q.execute("GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO alsaeb_api")
        q.execute("NOTIFY pgrst, 'reload schema'")

if __name__ == "__main__":
    finish()
