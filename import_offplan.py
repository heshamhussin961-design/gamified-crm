import json, os, urllib.request

DATA   = os.environ.get("DATA", "behomes_data.json")
LIMIT  = int(os.environ.get("LIMIT", "0"))      # 0 = الكل
DEST   = "/app/uploads/listings/offplan"
URLB   = "/files/listings/offplan"
PGREST = "http://127.0.0.1:3000/offplan_projects"
UA     = {"User-Agent": "Mozilla/5.0"}

os.makedirs(DEST, exist_ok=True)
d = json.load(open(DATA, encoding="utf-8"))
if LIMIT:
    d = d[:LIMIT]

existing = set()
try:
    req = urllib.request.Request(PGREST + "?select=name")
    existing = {r["name"] for r in json.load(urllib.request.urlopen(req, timeout=30))}
except Exception as e:
    print("warn: could not read existing:", e)
print("existing:", len(existing), "| to process:", len(d))

def ext_of(url):
    for e in ('.jpg','.jpeg','.png','.webp','.gif'):
        if url and url.lower().split('?')[0].endswith(e): return e
    return '.jpg'

def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0: return True
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r, open(path, "wb") as f:
        f.write(r.read())
    return True

def insert(row):
    body = json.dumps(row, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(PGREST, data=body, method="POST",
        headers={"Content-Type": "application/json", "Prefer": "return=minimal"})
    urllib.request.urlopen(req, timeout=30).read()

added = skipped = imgok = imgfail = insfail = 0
for i, p in enumerate(d, 1):
    name = p.get("short_name") or p.get("long_name")
    if not name or name in existing:
        skipped += 1; continue
    raw = p.get("raw") or {}; loc = raw.get("location") or {}
    images = []
    if p.get("image_url"):
        fn = "%s%s" % (p.get("id"), ext_of(p["image_url"]))
        try:
            download(p["image_url"], os.path.join(DEST, fn))
            images = ["%s/%s" % (URLB, fn)]; imgok += 1
        except Exception as e:
            imgfail += 1
            if imgfail <= 5: print("  img fail:", name, e)
    row = {"name": name, "developer": p.get("developer"),
           "location": p.get("district") or loc.get("district_name"),
           "city": p.get("city") or "Dubai",
           "handover_date": (p.get("delivery_date") or "")[:10] or None,
           "total_units": p.get("layouts_count") or 0,
           "price_from": p.get("price_min"),
           "status": "sold_out" if p.get("sold_out") else "upcoming",
           "description": p.get("long_name"),
           "amenities": [f.get("name") for f in (raw.get("features") or []) if f.get("name")],
           "images": images}
    try:
        insert(row); existing.add(name); added += 1
    except Exception as e:
        insfail += 1
        if insfail <= 5: print("  insert fail:", name, e)
    if i % 50 == 0: print("...%d/%d (added %d, imgs %d)" % (i, len(d), added, imgok))

print("DONE: added=%d skipped=%d images_ok=%d image_fail=%d insert_fail=%d" % (added, skipped, imgok, imgfail, insfail))
