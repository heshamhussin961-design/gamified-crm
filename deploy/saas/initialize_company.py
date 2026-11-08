"""Initialize a NEW dedicated database from a checksum-pinned, schema-only bundle."""

import hashlib
import json
import os
from pathlib import Path
import re
import sys

import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json


def initialize(config, bundle, source, connection):
    manifest = json.loads((bundle / "manifest.json").read_text())
    raw = (bundle / "schema.sql").read_bytes()
    if (
        manifest.get("data_included") is not False
        or hashlib.sha256(raw).hexdigest() != manifest["schema_sha256"]
    ):
        raise ValueError("Schema bundle provenance failed")
    for name, checksum in manifest["migrations"].items():
        path = source / "migrations" / name
        if (
            Path(name).name != name
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != checksum
        ):
            raise ValueError("Schema bundle migration checksum mismatch")
    script = re.sub(r"^\\(?:un)?restrict [A-Za-z0-9]+\s*$", "", raw.decode(), flags=re.M)
    if re.search(r"^\\|^COPY .+ FROM stdin", script, re.M):
        raise ValueError("Unsupported data or meta-command in schema-only bundle")
    with connection, connection.cursor() as q:
        q.execute("SELECT count(*) FROM pg_tables WHERE schemaname IN ('public','app','auth')")
        if q.fetchone()[0]:
            raise ValueError("Database is not empty; existing companies are never overwritten")
        for role in ("alsaeb_api", "anon", "authenticated", "service_role", "postgres"):
            q.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
        for role, password in [
            ("tenant_owner", config["db_password"]),
            ("tenant_auth", config["auth_db_password"]),
            ("tenant_rest", config["rest_db_password"]),
        ]:
            q.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}"
                ).format(sql.Identifier(role), sql.Literal(password))
            )
        q.execute("GRANT alsaeb_api TO tenant_owner,tenant_rest")
        q.execute("ALTER ROLE tenant_rest NOINHERIT")
        q.execute("GRANT CREATE ON DATABASE tenant TO tenant_owner")
        q.execute("DROP SCHEMA public")
        q.execute("SET ROLE tenant_owner")
        q.execute(script)
        q.execute("RESET ROLE")
        # pg_dump deliberately clears search_path; restore it before seeding.
        q.execute("SET search_path=public")
        for extension, namespace in manifest["extensions"]:
            if extension != "pgcrypto" or namespace != "public":
                raise ValueError("Unreviewed extension in schema bundle")
            q.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public")
        q.execute("CREATE SCHEMA auth AUTHORIZATION tenant_auth")
        q.execute("ALTER ROLE tenant_auth SET search_path=auth,public")
        q.execute("GRANT USAGE ON SCHEMA public TO tenant_auth")
        q.execute("GRANT USAGE ON SCHEMA public,app TO alsaeb_api")
        q.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO alsaeb_api")
        q.execute("GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO alsaeb_api")
        q.execute("GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public,app TO alsaeb_api")
        q.execute(
            sql.SQL(
                "ALTER ROLE tenant_owner IN DATABASE tenant SET app.organization_id TO {}"
            ).format(sql.Literal(config["org_id"]))
        )
        q.execute(
            "SELECT table_name FROM information_schema.columns WHERE table_schema='public' AND column_name='organization_id'"
        )
        for (table,) in q.fetchall():
            q.execute(
                sql.SQL(
                    "ALTER TABLE public.{} ALTER COLUMN organization_id SET DEFAULT {}::uuid"
                ).format(sql.Identifier(table), sql.Literal(config["org_id"]))
            )
        q.execute(
            "INSERT INTO organizations(id,name,slug,plan,is_active) VALUES(%s,%s,%s,%s,true)",
            (config["org_id"], config["company_name"], config["slug"], "pro"),
        )
        for name, checksum in manifest["migrations"].items():
            q.execute(
                "INSERT INTO schema_migrations(filename,checksum,applied_by) VALUES(%s,%s,'verified-schema-bundle')",
                (name, checksum),
            )
        q.execute(
            "INSERT INTO app_settings(key,value) VALUES('company_agent_profile',%s)",
            (Json({"company_name": config["company_name"], "industry": "Real estate brokerage"}),),
        )
        q.execute(
            "INSERT INTO app_settings(key,value) VALUES('company_agents_daily_usd',%s)", (Json(0),)
        )
        q.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='public'")
        tables = q.fetchone()[0]
    return {
        "organization_id": config["org_id"],
        "schema_tables": tables,
        "migrations": len(manifest["migrations"]),
        "business_data_copied": False,
        "auth_shared_with_other_companies": False,
    }


if __name__ == "__main__":
    config = json.load(sys.stdin)
    connection = psycopg2.connect(os.environ["PG_BOOTSTRAP_DSN"], connect_timeout=15)
    try:
        result = initialize(config, Path("/bundle"), Path("/app"), connection)
        print(json.dumps(result))
    finally:
        connection.close()
