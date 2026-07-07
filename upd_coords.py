import json, os, re, urllib.request
DATA = os.environ.get("DATA", "behomes_data.json")
PG   = "http://127.0.0.1:3000/offplan_projects"
d = json.load(open(DATA, encoding="utf-8"))
coords = {}
for p in d:
    loc = (p.get('raw') or {}).get('location') or {}
    if loc.get('lat') and loc.get('lng'):
        coords[str(p.get('id'))] = (loc['lat'], loc['lng'])
print("coords loaded:", len(coords))
rows = json.load(urllib.request.urlopen(PG + "?select=id,images&limit=5000", timeout=90))
print("offplan rows:", len(rows))
patched = miss = 0
for r in rows:
    imgs = r.get('images') or []
    bid = None
    if imgs:
        m = re.search(r"/offplan/(\d+)\.", imgs[0])
        if m: bid = m.group(1)
    if bid and bid in coords:
        lat, lng = coords[bid]
        body = json.dumps({"lat": lat, "lng": lng}).encode()
        req = urllib.request.Request(PG + "?id=eq." + r['id'], data=body, method="PATCH",
            headers={"Content-Type": "application/json", "Prefer": "return=minimal"})
        try:
            urllib.request.urlopen(req, timeout=30).read(); patched += 1
        except Exception as e:
            miss += 1
            if miss <= 5: print("patch fail", r['id'], e)
    else:
        miss += 1
    if (patched+miss) % 200 == 0: print("...%d done"%(patched+miss))
print("patched=%d miss=%d total=%d" % (patched, miss, len(rows)))
