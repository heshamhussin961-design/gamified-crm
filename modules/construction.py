"""Private Construction routes. Only direct DB transactions can access these tables."""

import base64
import io
import re
from uuid import UUID
from flask import Blueprint, request, send_file
from psycopg2.extras import Json, RealDictCursor
from core import check_role, rate_limit, success_response, audit_log
from company_workflow_store import connection
from company_workflows import WorkflowError
from company_identity import public_identity
from modules.company_agents import safe_action, identity
import construction as c
import storage_local

bp = Blueprint("construction", __name__)
ROLES = ["owner", "admin", "manager", "accountant", "sales_agent"]


def uid(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError):
        raise WorkflowError("Invalid reference / مرجع غير صالح", 400) from None


def access(q, org, actor):
    if public_identity()["industry"] != "Construction":
        raise WorkflowError("Construction unavailable / القسم غير مفعّل", 404)
    q.execute(
        "SELECT role FROM employees WHERE organization_id=%s AND id=%s AND is_active", (org, actor)
    )
    row = q.fetchone()
    if not row or row["role"] not in ROLES:
        raise WorkflowError("Access denied / غير مصرح", 403)
    return row["role"]


def site(q, org, actor, role, sid, lock=False):
    q.execute(
        """SELECT id,details,revision,staff FROM construction_sites
                 WHERE organization_id=%s AND id=%s"""
        + (" FOR UPDATE" if lock else ""),
        (org, uid(sid)),
    )
    row = q.fetchone()
    if not row or (role == "sales_agent" and str(row["staff"]) != actor):
        raise WorkflowError("Project not found / المشروع غير متاح", 404)
    details = row["details"]
    if role == "sales_agent":
        details = {k: details[k] for k in ("title", "site", "engineer", "date", "due")}
    return dict(id=str(row["id"]), revision=row["revision"], **details)


def records(q, org, sid, role):
    q.execute(
        """SELECT id,kind,details,attachment FROM construction_records
                 WHERE organization_id=%s AND site_id=%s AND kind=ANY(%s)
                 ORDER BY created_at,id""",
        (org, sid, list(c.visible(role))),
    )
    return [
        dict(id=str(r["id"]), kind=r["kind"], photo=bool(r["attachment"]), **r["details"])
        for r in q.fetchall()
    ]


def local_report(org, actor, persona, body):
    from company_workflow_runner import allowed_agents

    sid = uid(body["site_report"])
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = access(q, org, actor)
        if role == "sales_agent" or persona not in allowed_agents(role):
            raise WorkflowError("Access denied / غير مصرح", 403)
        project = site(q, org, actor, role, sid)
        reply = c.report(
            persona,
            project,
            records(q, org, sid, role),
            body.get("language") == "en",
            role in c.FINANCE,
        )
        return {"reply": reply, "cost_usd": 0}


def project_followup(q, org, actor, role):
    day = c.today()
    kinds = sorted(c.visible(role) & {"phase", "task", "snag", "warranty"})
    q.execute(
        """SELECT s.id::text AS site, s.details->>'title' AS project,
                  s.details->>'engineer' AS engineer, s.details->>'due' AS deadline,
                  r.id::text AS id, r.kind, r.details->>'title' AS title,
                  r.details->>'person' AS person, r.details->>'due' AS due,
                  r.details->>'qty' AS qty, r.details->>'progress' AS progress,
                  r.details->>'status' AS status
             FROM construction_sites s LEFT JOIN construction_records r
             ON r.organization_id=s.organization_id AND r.site_id=s.id AND r.kind=ANY(%s)
            WHERE s.organization_id=%s AND (s.staff=%s OR %s)
            ORDER BY s.updated_at DESC, s.id, r.id""",
        (kinds, org, actor, role != "sales_agent"),
    )
    projects = {}
    for row in q.fetchall():
        sid = row.pop("site")
        name = row.pop("project")
        engineer = row.pop("engineer")
        deadline = row.pop("deadline")
        if sid not in projects:
            projects[sid] = dict(id=sid, title=name, engineer=engineer, due=deadline, items=[])
        if row["id"]:
            projects[sid]["items"].append(row)
    for site in projects.values():
        site.update(c.followup(site.pop("items"), day))
    ordered = sorted(projects.values(), key=lambda x: (-x["late"], -len(x["actions"]), x["due"]))
    return success_response({"today": day, "projects": ordered})


def views():
    org, actor = identity()
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        q.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        role = access(q, org, actor)
        if request.args.get("view") == "portfolio":
            from construction_erp import portfolio

            return success_response(dict(projects=portfolio(q, org, role, actor), today=c.today(),
                                         finance=role in c.FINANCE, role=role))
        if request.args.get("view") == "followup":
            return project_followup(q, org, actor, role)
        allowed = c.visible(role)
        write = (
            allowed
            if role in ("admin", "owner", "manager")
            else (c.FIELD if role == "sales_agent" else allowed - c.SITE)
        )
        q.execute(
            """SELECT id,details->>'title' AS title FROM construction_sites
                    WHERE organization_id=%s AND (staff=%s OR %s) ORDER BY updated_at DESC""",
            (org, actor, role != "sales_agent"),
        )
        sites = q.fetchall()
        staff = []
        if "project" in write:
            q.execute(
                """SELECT id,full_name FROM employees WHERE organization_id=%s AND is_active
                         AND role='sales_agent' ORDER BY full_name""",
                (org,),
            )
            staff = q.fetchall()
        sid = request.args.get("site") or (str(sites[0]["id"]) if sites else None)
        data = dict(
            sites=sites,
            staff=staff,
            write=sorted(write),
            today=c.today(),
            specs={k: v for k, v in c.SPECS.items() if k in allowed},
            options=c.OPTIONS,
            refs=c.REF,
            finance=role in c.FINANCE,
            role=role,
        )
        if sid:
            sid = uid(sid)
            project = site(q, org, actor, role, sid)
            entries = records(q, org, sid, role)
            stats = c.totals(entries)
            if role not in c.FINANCE:
                stats = {k: stats[k] for k in ("progress", "overdue")}
            data.update(project=project, entries=entries, stats=stats)
        return success_response(data)


@bp.route("/api/construction", methods=["GET"])
@check_role(ROLES)
def construction_read():
    return safe_action(views)


def encode_photo(raw):
    from PIL import Image, ImageOps

    if (
        not isinstance(raw, str)
        or len(raw) > 5600000
        or not re.match(r"^data:image/(jpeg|png|webp);base64,", raw)
    ):
        raise WorkflowError("Invalid photo (max 4 MB) / صورة غير صالحة أو كبيرة", 422)
    try:
        with Image.open(
            io.BytesIO(base64.b64decode(raw.split(",", 1)[1], validate=True)),
            formats=("JPEG", "PNG", "WEBP"),
        ) as im:
            if im.width * im.height > 20000000:
                raise ValueError
            im.thumbnail((1800, 1800))
            out = io.BytesIO()
            ImageOps.exif_transpose(im).convert("RGB").save(out, format="JPEG", quality=85)
            return out.getvalue()
    except (OSError, Image.DecompressionBombError, ValueError, TypeError):
        raise WorkflowError("Invalid photo / صورة غير صالحة", 422) from None


def write_record():
    org, actor = identity()
    b = request.get_json(silent=True)
    if not isinstance(b, dict) or not isinstance(b.get("kind"), str):
        raise WorkflowError("Invalid request / طلب غير صالح", 400)
    kind = b["kind"]
    sid = uid(b.get("site"))
    rid = uid(b.get("id"))
    revision = b.get("revision")
    with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
        role = access(q, org, actor)
        if (
            kind not in c.visible(role)
            or (role == "sales_agent" and kind not in c.FIELD)
            or (role == "accountant" and kind in c.SITE)
        ):
            raise WorkflowError("Access denied / غير مصرح", 403)
        data = c.clean(kind, b.get("data"))
        if kind == "project":
            if "staff" in data:
                data["staff"] = uid(data["staff"])
                q.execute(
                    """SELECT 1 FROM employees WHERE id=%s AND organization_id=%s AND role='sales_agent' AND is_active""",
                    (data["staff"], org),
                )
                c.check(q.fetchone(), "Invalid staff assignment", "الموظف غير متاح")
            if revision == 0:
                if b.get("source_lead"):
                    from modules.leads import lead_guard

                    lead = uid(b["source_lead"])
                    if lead_guard(lead):
                        raise WorkflowError("Client not available / العميل غير متاح", 403)
                    q.execute("SELECT 1 FROM leads WHERE organization_id=%s AND id=%s", (org, lead))
                    c.check(q.fetchone(), "Client not found", "العميل غير موجود")
                    data["source_lead"] = lead
                q.execute(
                    """INSERT INTO construction_sites(organization_id,id,details,staff,created_by)
                             VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (org, sid, Json(data), data.get("staff"), actor),
                )
                if q.rowcount != 1:
                    raise WorkflowError("Reload project / أعد فتح المشروع", 409)
        if kind != "project" or revision != 0:
            current = site(q, org, actor, role, sid, True)
            if revision != current["revision"]:
                raise WorkflowError(
                    "Project changed. Refresh before editing / اتغير المشروع، حدّث البيانات", 409
                )
            if kind == "project":
                if current.get("source_lead"):
                    data["source_lead"] = current["source_lead"]
                q.execute(
                    "UPDATE construction_sites SET details=%s,staff=%s WHERE organization_id=%s AND id=%s",
                    (Json(data), data.get("staff"), org, sid),
                )
            else:
                items = records(q, org, sid, role)
                original = next((r for r in items if r["id"] == rid), None)
                if original and (original["kind"] != kind or role == "sales_agent"):
                    raise WorkflowError("Edit not permitted / التعديل غير متاح", 403)
                if (original is not None) != bool(b.get("editing")):
                    raise WorkflowError("Reload project / أعد فتح المشروع", 409)
                next_items = [r for r in items if r["id"] != rid] + [
                    dict(id=rid, kind=kind, **data)
                ]
                if role in c.FINANCE:
                    c.validate(next_items)
                elif kind == "handover" or (kind == "phase" and c.rows(items, "handover")):
                    # Managers only need to know if a contract exists, never its value.
                    q.execute(
                        """SELECT EXISTS(SELECT 1 FROM construction_records
                           WHERE organization_id=%s AND site_id=%s AND kind='contract') AS signed""",
                        (org, sid),
                    )
                    c.check_handover(next_items, q.fetchone()["signed"])
                path = None
                if b.get("image"):
                    c.check(
                        not original or not original["photo"],
                        "Photo already filed",
                        "الصورة محفوظة بالفعل",
                    )
                    path = storage_local.save_bytes(
                        encode_photo(b["image"]), "site.jpg", "documents", "image/jpeg"
                    )["storage_path"]
                if original:
                    q.execute(
                        """UPDATE construction_records SET details=%s,updated_by=%s,updated_at=now(),
                               attachment=coalesce(%s,attachment) WHERE organization_id=%s AND site_id=%s AND id=%s""",
                        (Json(data), actor, path, org, sid, rid),
                    )
                else:
                    q.execute(
                        """INSERT INTO construction_records
                                (organization_id,site_id,id,kind,details,created_by,updated_by,attachment)
                                VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (org, sid, rid, kind, Json(data), actor, actor, path),
                    )
            q.execute(
                "UPDATE construction_sites SET revision=revision+1,updated_at=now() WHERE organization_id=%s AND id=%s",
                (org, sid),
            )
        q.execute(
            """INSERT INTO construction_log(organization_id,site_id,revision,actor_id,kind,record_id,entry)
                     VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (org, sid, revision + 1, actor, kind, rid, Json(data)),
        )
    return success_response({"id": rid, "site": sid, "revision": revision + 1})


@bp.route("/api/construction", methods=["POST"])
@check_role(ROLES)
@audit_log("construction_save", "construction_site")
@rate_limit("construction_save", max_per_min=60)
def construction_write():
    return safe_action(write_record)


@bp.route("/api/construction/<uuid:project_id>/photo/<uuid:entry_id>", methods=["GET"])
@check_role(ROLES)
def construction_photo(project_id, entry_id):
    def read():
        org, actor = identity()
        with connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as q:
            role = access(q, org, actor)
            site(q, org, actor, role, project_id)
            q.execute(
                """SELECT attachment FROM construction_records
                         WHERE organization_id=%s AND site_id=%s AND id=%s AND kind=ANY(%s)""",
                (org, str(project_id), str(entry_id), list(c.visible(role))),
            )
            r = q.fetchone()
            if not r or not r["attachment"]:
                raise WorkflowError("Image unavailable / الصورة غير متاحة", 404)
            res = send_file(storage_local.get_abs_path(r["attachment"]), mimetype="image/jpeg")
            res.headers["Cache-Control"] = "private, no-store"
            return res

    return safe_action(read)
