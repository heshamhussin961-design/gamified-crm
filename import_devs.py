import json, os, urllib.request
DATA = os.environ.get("DATA", "developers.json")
DEST = "/app/uploads/listings/developers"
URLB = "/files/listings/developers"
PG   = "http://127.0.0.1:3000/developers"
UA   = {"User-Agent": "Mozilla/5.0"}
os.makedirs(DEST, exist_ok=True)
d = json.load(open(DATA, encoding="utf-8"))
existing = set()
try:
    existing = {r["name"] for r in json.load(urllib.request.urlopen(PG + "?select=name", timeout=30))}
except Exception as e: print("warn:", e)
print("existing:", len(existing), "| to process:", len(d))
def dl(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0: return True
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r, open(path, "wb") as f: f.write(r.read())
    return True
added = skip = logook = logofail = insfail = 0
for p in d:
    name = p.get("name")
    if not name or name in existing: skip += 1; continue
    logo = ""
    if p.get("logo_url") and p.get("source_id"):
        fn = "%s%s" % (p["source_id"], p.get("logo_ext", ".png"))
        try:
            dl(p["logo_url"], os.path.join(DEST, fn)); logo = "%s/%s" % (URLB, fn); logook += 1
        except Exception as e:
            logofail += 1
            if logofail <= 5: print("logo fail", name, e)
    row = {"name": name, "logo_url": logo, "phone": p.get("phone"), "email": p.get("email"),
           "website": p.get("website"), "description": p.get("description"), "source_id": p.get("source_id")}
    body = json.dumps(row, ensure_ascii=False).encode()
    req = urllib.request.Request(PG, data=body, method="POST",
        headers={"Content-Type": "application/json", "Prefer": "return=minimal"})
    try:
        urllib.request.urlopen(req, timeout=30).read(); existing.add(name); added += 1
    except Exception as e:
        insfail += 1
        if insfail <= 5: print("insert fail", name, e)
print("DONE added=%d skip=%d logos=%d logofail=%d insfail=%d" % (added, skip, logook, logofail, insfail))
