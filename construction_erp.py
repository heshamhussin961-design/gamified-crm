"""Construction-only navigation boundaries and permission-filtered project summaries."""

from decimal import Decimal

import construction as c


EXCLUDED = {
    "projects",
    "developers",
    "external-sales",
    "listings",
    "owners",
    "offplan",
    "offers",
    "market-data",
    "map",
    "transactions",
    "trades",
    "partnerships",
    "feeds",
    "kpi",
    "reports",
    "archive",
    "targets",
    "ai",
    "garage",
    "game",
    "analytics",
    "openapi.json",
    "docs",
}


def restricted(rule):
    path = rule.rstrip("/")
    if path.startswith("/api/"):
        area = path.split("/")[2]
        if path in {
            "/api/accounting/summary",
            "/api/accounts/transactions.csv",
            "/api/actions/close-deal",
            "/api/admin/bot/booking",
        }:
            return True
        if area in EXCLUDED:
            return True
        if area == "agent":
            return len(path.split("/")) < 4 or path.split("/")[3] not in {
                "workflows",
                "usage",
                "chat-requests",
                "chat-actions",
                "persona-chat",
                "persona-file",
                "persona-history",
            }
        return path.startswith(
            (
                "/api/public/",
                "/api/admin/dashboard/",
                "/api/admin/reports/",
                "/api/bot/portal-leads",
                "/api/agent/ask",
            )
        )
    return path.startswith(
        ("/offer/", "/go/", "/admin/", "/static/game", "/static/js/app/")
    ) or path in {"/world", "/skills", "/game", "/game3d", "/map", "/landing", "/pricing"}


def stage(items):
    kinds = {r["kind"] for r in items}
    if "handover" in kinds:
        return (
            "delivered"
            if any(r.get("status") == "final" for r in c.rows(items, "handover"))
            else "handover"
        )
    if "phase" in kinds or "daily" in kinds:
        return "execution"
    if "contract" in kinds:
        return "signed"
    for kind, rejected in (("quote", "rejected"), ("tender", "lost")):
        docs = c.rows(items, kind)
        if docs:
            return "lost" if all(d.get("status") == rejected for d in docs) else kind
    return "survey" if "survey" in kinds else "request"


def summary(site, items, role, day):
    allowed = c.visible(role)
    work = [r for r in items if r["kind"] in allowed]
    metrics = c.followup(work, day)
    row = {k: site[k] for k in ("id", "title", "engineer", "due")}
    row.update(
        stage=stage(items),
        progress=metrics["progress"],
        open=metrics["open"],
        late=metrics["late"],
        soon=len(metrics["actions"]) - metrics["late"],
        issues=sum(r["kind"] in ("snag", "safety") and r.get("status") == "open" for r in work),
    )
    if role in ("admin", "manager", "owner"):
        row.update(source_lead=site.get("source_lead"), client=site.get("client"))
    if role in c.FINANCE:
        totals = c.totals(work)
        row["money"] = {
            k: totals[k]
            for k in (
                "contract",
                "budget",
                "cost",
                "certified",
                "paid",
                "cash_out",
                "cash_net",
                "held",
                "due",
                "subdue",
                "stock",
            )
        }
    return row


def portfolio(q, org, role, actor=None):
    """Bound to one organization. Field staff only see their assigned sites."""
    if role not in c.FINANCE | {"manager", "sales_agent"} or (role == "sales_agent" and not actor):
        raise PermissionError("Project scope unavailable")
    q.execute(
        """SELECT id::text AS id,details FROM construction_sites
        WHERE organization_id=%s AND (staff=%s OR %s)
        ORDER BY updated_at DESC,id""",
        (org, actor, role != "sales_agent"),
    )
    projects = {r["id"]: dict(id=r["id"], **r["details"]) for r in q.fetchall()}
    entries = {sid: [] for sid in projects}
    if entries:
        q.execute(
            """SELECT site_id::text AS site, id::text AS id, kind,
               CASE WHEN kind=ANY(%s) THEN details - 'notes' - 'person' ELSE jsonb_build_object('status',details->>'status') END AS details FROM construction_records
            WHERE organization_id=%s AND site_id=ANY(%s::uuid[]) AND kind=ANY(%s)
            ORDER BY created_at,id""",
            (
                sorted(c.visible(role)),
                org,
                list(projects),
                sorted(c.visible(role) | {"quote", "contract", "survey", "tender", "handover"}),
            ),
        )
        for r in q.fetchall():
            entries[r["site"]].append(dict(id=r["id"], kind=r["kind"], **r["details"]))
    day = c.today()
    return [summary(site, entries[key], role, day) for key, site in projects.items()]


def agent_snapshot(projects, persona, role):
    """No contact data, free-text site records or customer names in automatic prompts."""
    fact = {
        "project_count": len(projects),
        "day": c.today(),
        "stages": {},
        "open_items": sum(x["open"] for x in projects),
        "late_items": sum(x["late"] for x in projects),
        "upcoming_7_days": sum(x["soon"] for x in projects),
        "unresolved_inspections": sum(x["issues"] for x in projects),
    }
    for x in projects:
        fact["stages"][x["stage"]] = fact["stages"].get(x["stage"], 0) + 1
    if role in c.FINANCE and persona in ("mahmoud", "barq", "hana"):
        fact["money"] = {
            key: sum((x["money"][key] for x in projects), Decimal(0))
            for key in ("contract", "cost", "paid", "cash_out", "due", "held", "subdue")
        }
    return fact


def office_context(org, role, persona):
    from company_workflow_store import connection
    from psycopg2.extras import RealDictCursor

    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        q.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return agent_snapshot(portfolio(q, org, role), persona, role)
