# -*- coding: utf-8 -*-
"""Property Finder -> offplan_projects : full importer.
Phase 1: collect project URLs from listing pages.
Phase 2: open each project page, extract everything.
Phase 3: insert/update in DB.

  PAGES=3 python3 pf_full.py            # dry run, 3 listing pages
  PAGES=120 APPLY=1 python3 pf_full.py  # everything
"""
import json, re, gzip, os, sys, time, urllib.request
from collections import Counter

PPAT = re.compile(r"^\d{1,2}(?:\s*/\s*\d{1,2}){1,4}$")

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
     "Accept-Language": "en-US,en;q=0.9"}
APPLY = os.environ.get("APPLY") == "1"
PAGES = int(os.environ.get("PAGES", "3"))
LIMIT = int(os.environ.get("LIMIT", "0"))
PAUSE = float(os.environ.get("PAUSE", "0.7"))
PG    = "http://127.0.0.1:3000/offplan_projects"
BASE  = "https://www.propertyfinder.ae"


def get(u, t=45):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=t)
    d = r.read()
    if d[:2] == b'\x1f\x8b':
        d = gzip.decompress(d)
    return d.decode("utf-8", "ignore")


def nextdata(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    return json.loads(m.group(1)) if m else None


def flat(o, p="", out=None):
    """flatten nested json -> {dotted.path: scalar}"""
    if out is None:
        out = {}
    if isinstance(o, dict):
        for k, v in o.items():
            flat(v, (p + "." + k) if p else k, out)
    elif isinstance(o, list):
        for i, v in enumerate(o[:40]):
            flat(v, "%s[%d]" % (p, i), out)
    elif o not in (None, ""):
        out[p] = o
    return out


def pick(fl, pats, want_num=False, many=False):
    """find values whose dotted path matches any pattern"""
    hits = []
    for k, v in fl.items():
        if isinstance(v, bool):
            continue
        kl = k.lower()
        if any(p in kl for p in pats):
            if want_num:
                if isinstance(v, (int, float)) and v > 100000:
                    hits.append(v)
                else:
                    m = re.search(r'[\d][\d,]*', str(v))
                    if m:
                        n = int(m.group(0).replace(",", ""))
                        if n > 100000:
                            hits.append(n)
            else:
                hits.append(v)
    if many:
        seen, out = set(), []
        for h in hits:
            s = str(h)
            if s not in seen:
                seen.add(s)
                out.append(h)
        return out
    return hits[0] if hits else None


# ───────────────────────── phase 1 ─────────────────────────
print("=" * 55)
print("PHASE 1  collecting project links")
urls = []
seen = set()
for pg in range(1, PAGES + 1):
    u = BASE + "/en/new-projects" + ("" if pg == 1 else "?page=%d" % pg)
    try:
        html = get(u)
    except Exception as e:
        print("  page %d failed: %s" % (pg, str(e)[:60]))
        continue
    found = re.findall(r'href="(/en/new-projects/[a-z0-9\-]+/[a-z0-9\-]+)"', html)
    new = 0
    for f in found:
        if f not in seen:
            seen.add(f)
            urls.append(BASE + f)
            new += 1
    print("  page %-4d +%-4d total %d" % (pg, new, len(urls)))
    if new == 0 and pg > 2:
        print("  no more results, stopping")
        break
    time.sleep(0.4)

if LIMIT:
    urls = urls[:LIMIT]
print("  -> %d project links\n" % len(urls))
if not urls:
    sys.exit("no links found")

# ───────────────────────── phase 2 ─────────────────────────
print("=" * 55)
print("PHASE 2  reading each project page")
rows = []
fail = 0
for i, u in enumerate(urls, 1):
    try:
        nd = nextdata(get(u))
        if not nd:
            fail += 1
            continue
        pp = nd.get("props", {}).get("pageProps", {})
        pp.pop("_nextI18Next", None)
        fl = flat(pp)

        name = pick(fl, ["project.name", "project.title", ".name"])
        if not name:
            slug = u.rsplit("/", 1)[-1]
            name = slug.replace("-", " ").title()

        allimg = [v for v in pick(fl, ["image", "photo", "gallery", "media"], many=True)
                  if isinstance(v, str) and v.startswith("http")]
        ids = [m.group(1) for m in (re.search(r"/project/([0-9a-f\-]{30,40})/", x) for x in allimg) if m]
        main = Counter(ids).most_common(1)[0][0] if ids else None
        imgs = [x for x in allimg if main and main in x] or allimg[:6]
        pay = []
        for x in pick(fl, ["payment"], many=True):
            t = re.sub(r"^[^\d]*", "", str(x)).strip()
            if PPAT.match(t) and t not in pay:
                pay.append(t)
        amen = pick(fl, ["amenit", "facilit", "feature"], many=True)

        row = {
            "name":         str(name)[:200],
            "developer":    (str(pick(fl, ["developer.name", "developer.title", "developer"]) or "")[:120] or None),
            "location":     (str(pick(fl, ["location.name", "location.path", "community", "subcommunity", "district", "area.name", "address", "location"]) or "")[:250] or None),
            "city":         (str(pick(fl, ["city", "emirate"]) or "")[:80] or None),
            "description":  (str(pick(fl, ["description", "about", "overview"]) or "")[:4000] or None),
            "price_from":   pick(fl, ["pricefrom", "minprice", "price.min", "startingprice", "price"], want_num=True),
            "price_to":     pick(fl, ["priceto", "maxprice", "price.max"], want_num=True),
            "payment_plan": [{"plan": x} for x in pay[:4]] or None,
            "images":       imgs[:12] or None,
            "amenities":    [str(x)[:80] for x in amen[:30]] or None,
            "brochure_url": pick(fl, ["brochure", ".pdf"]),
            "lat":          pick(fl, ["lat"], want_num=False),
            "lng":          pick(fl, ["lng", "lon"], want_num=False),
            "status":       "offplan",
        }
        for k in ("lat", "lng"):
            try:
                row[k] = float(row[k])
            except Exception:
                row[k] = None
        rows.append(row)
    except Exception as e:
        fail += 1
        if fail <= 3:
            print("   ! %s -> %s" % (u.rsplit('/', 1)[-1], str(e)[:60]))
    if i % 25 == 0 or i == len(urls):
        print("  %d/%d  ok=%d fail=%d" % (i, len(urls), len(rows), fail))
    time.sleep(PAUSE)

print("\n" + "=" * 55)
print("SAMPLES")
for r in rows[:3]:
    d = dict(r)
    if d.get("description"):
        d["description"] = d["description"][:120] + "..."
    print(json.dumps(d, ensure_ascii=False, indent=1)[:1400])
    print("-" * 40)

filled = lambda k: sum(1 for r in rows if r.get(k))
print("\nCOVERAGE of %d projects:" % len(rows))
for k in ("developer", "location", "price_from", "payment_plan", "images", "description", "amenities", "lat"):
    print("   %-14s %d" % (k, filled(k)))

# ───────────────────────── phase 3 ─────────────────────────
if not APPLY:
    print("\nDRY RUN — nothing written. Re-run with APPLY=1")
    sys.exit()

print("\n" + "=" * 55)
print("PHASE 3  writing to database")
have = {}
try:
    ex = json.loads(get(PG + "?select=*", 60))
    have = {(x.get("name") or "").strip().lower(): x for x in ex}
except Exception as e:
    print("  could not read existing:", str(e)[:60])
print("  existing: %d" % len(have))

ins = [r for r in rows if r["name"].strip().lower() not in have]
upd = [r for r in rows if r["name"].strip().lower() in have]
print("  new: %d   update: %d" % (len(ins), len(upd)))


def post(batch):
    b = json.dumps(batch, ensure_ascii=False).encode()
    rq = urllib.request.Request(PG, data=b, method="POST",
                                headers={"Content-Type": "application/json",
                                         "Prefer": "return=minimal"})
    urllib.request.urlopen(rq, timeout=90).read()


def patch(cur, r):
    pid = cur["id"]
    body = {k: v for k, v in r.items()
            if v is not None and k != "name" and not cur.get(k)}
    if not body:
        return False
    b = json.dumps(body, ensure_ascii=False).encode()
    rq = urllib.request.Request(PG + "?id=eq." + pid, data=b, method="PATCH",
                                headers={"Content-Type": "application/json",
                                         "Prefer": "return=minimal"})
    urllib.request.urlopen(rq, timeout=45).read()
    return True


done = 0
for i in range(0, len(ins), 40):
    try:
        post(ins[i:i + 40])
        done += len(ins[i:i + 40])
        print("  inserted %d/%d" % (done, len(ins)))
    except Exception as e:
        print("  insert failed:", str(e)[:120])

up = 0
for r in upd:
    try:
        if patch(have[r["name"].strip().lower()], r):
            up += 1
        if up % 50 == 0:
            print("  updated %d/%d" % (up, len(upd)))
    except Exception:
        pass

print("\nDONE  inserted=%d  updated=%d" % (done, up))
