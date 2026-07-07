import json, os, urllib.request
DATA = os.environ.get("DATA", "listings_import.json")
DEST = "/app/uploads/listings/props"
URLB = "/files/listings/props"
PG   = "http://127.0.0.1:3000/listings"
UA   = {"User-Agent": "Mozilla/5.0"}
os.makedirs(DEST, exist_ok=True)
d = json.load(open(DATA, encoding="utf-8"))
existing = set()
try:
    existing = {(r.get("title"), r.get("listing_type")) for r in json.load(urllib.request.urlopen(PG + "?select=title,listing_type&limit=20000", timeout=60))}
except Exception as e: print("warn:", e)
print("existing:", len(existing), "| to process:", len(d))
def dl(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0: return True
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r, open(path, "wb") as f: f.write(r.read())
    return True
added=skip=imgok=imgfail=insfail=0
for p in d:
    key=(p.get("title"), p.get("listing_type"))
    if not p.get("title") or key in existing: skip+=1; continue
    images=[]
    if p.get("image_url"):
        fn="%s%s"%(p["_id"], p.get("ext",".jpg"))
        try:
            dl(p["image_url"], os.path.join(DEST, fn)); images=["%s/%s"%(URLB, fn)]; imgok+=1
        except Exception as e:
            imgfail+=1
            if imgfail<=5: print("img fail", p.get("title"), e)
    row={"title":p["title"],"listing_type":p.get("listing_type","sale"),
         "price":p.get("price"),"bedrooms":p.get("bedrooms"),
         "area_sqft":p.get("area_sqft"),"property_type":"apartment",
         "status":"available","currency":"AED",
         "description":("الوكيل: "+p["agency"]) if p.get("agency") else None,
         "images":images}
    body=json.dumps(row,ensure_ascii=False).encode()
    req=urllib.request.Request(PG,data=body,method="POST",headers={"Content-Type":"application/json","Prefer":"return=minimal"})
    try:
        urllib.request.urlopen(req,timeout=30).read(); existing.add(key); added+=1
    except Exception as e:
        insfail+=1
        if insfail<=5: print("insert fail", p.get("title"), e)
    if (added+skip)%100==0: print("...%d/%d"%(added+skip,len(d)))
print("DONE added=%d skip=%d images=%d imgfail=%d insfail=%d"%(added,skip,imgok,imgfail,insfail))
