"""Read only an operator-approved inventory. Never infer a publisher from an employee or tenant."""
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import re

MAX_BYTES = 16 * 1024 * 1024
FIELDS = frozenset({
    "id", "name", "developer", "city", "location", "lat", "lng", "total_units",
    "handover_date", "price_from", "price_to", "status",
})
REQUIRED = {"id", "name", "developer", "city"}


def _record(items):
    result = dict(items)
    if len(items) != len(result):
        raise ValueError("duplicate key")
    return result


def validate(raw):
    feed = json.loads(raw, object_pairs_hook=_record)
    if (not isinstance(feed, dict) or set(feed) != {"kind", "projects"}
            or feed["kind"] != "barq-public-projects-v1" or not isinstance(feed["projects"], list)):
        raise ValueError("expected an approved public projection")
    seen = set()
    for row in feed["projects"]:
        if not isinstance(row, dict) or not REQUIRED <= row.keys() <= FIELDS:
            raise ValueError("invalid fields")
        for key in REQUIRED | {"location", "status", "handover_date"}:
            if key not in REQUIRED and row.get(key) is None:
                continue
            value = row[key]
            if not isinstance(value, str) or not value.strip() or len(value) > 180:
                raise ValueError("invalid label")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", row["id"]) or row["id"] in seen:
            raise ValueError("invalid public id")
        seen.add(row["id"])
        if row.get("handover_date"):
            if date.fromisoformat(row["handover_date"]).isoformat() != row["handover_date"]:
                raise ValueError("invalid handover")
        for key, minimum, maximum in (("lat",-90,90), ("lng",-180,180), ("price_from",0,1e13),
                                      ("price_to",0,1e13), ("total_units",0,10_000_000)):
            value = row.get(key)
            if value is None:
                continue
            if type(value) not in (int, float) or not minimum <= value <= maximum or not isfinite(value):
                raise ValueError("invalid measure")
            if key == "total_units" and type(value) is not int:
                raise ValueError("invalid units")
        if row.get("price_from") is not None and row.get("price_to") is not None:
            if row["price_from"] > row["price_to"]:
                raise ValueError("invalid price range")
    return tuple(feed["projects"])


@lru_cache(maxsize=1)
def _verified_snapshot(filename, digest, signature):
    path = Path(filename)
    if not path.is_absolute() or not path.is_file() or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("invalid publication settings")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or sha256(raw).hexdigest() != digest:
        raise ValueError("unapproved file")
    return validate(raw)


def catalogue_page(query, offset, limit, *, with_revision=False):
    filename = os.getenv("BARQ_SHARED_PROJECTS_FILE")
    digest = os.getenv("BARQ_SHARED_PROJECTS_SHA256")
    if not filename and not digest:
        return {"available": False, "projects": [], "total": 0}
    if not filename or not digest:
        raise ValueError("incomplete publication settings")
    stat = Path(filename).stat()
    rows = _verified_snapshot(filename, digest, (stat.st_size, stat.st_mtime_ns, stat.st_ino))
    term = query.strip().casefold()
    if term:
        rows = [r for r in rows if any(term in (r.get(key) or "").casefold()
                for key in ("name", "developer", "city", "location"))]
    result = {"available": True, "projects": list(rows[offset:offset+limit]), "total": len(rows)}
    if with_revision:
        result["revision"] = digest
    return result
