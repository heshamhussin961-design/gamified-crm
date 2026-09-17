#!/usr/bin/env python3
"""
مؤشر أسعار السوق من Property Finder → جدول `market_index`.

**ليه:** «لقطة» معناها سعر **أقل من سوق المنطقة** — ومن غير رقم للسوق،
كلمة لقطة رأي مش معلومة. المؤشر ده بيحسب وسيط السعر للقدم المربع لكل
(منطقة × عدد غرف × إيجار/بيع)، فالإعلان بيتقاس عليه.

⚠️ **دي أسعار طلب مش أسعار تعاقد.** السوق بيطلب أعلى مما بيتباع بيه،
فالمقارنة دي بتقول «أرخص من المعروض»، مش «أرخص من المتداول». الفرق ده
لازم يتقال للعميل كده بالظبط.

⚠️ بيتشغّل من جهاز على خط إنترنت عادي — Property Finder بيرد 403 على
عناوين الداتا سنتر.

    python scripts/pf_market_index.py areas.json out.json
    python scripts/pf_market_index.py --sql out.json > market.sql
"""
import gzip
import json
import statistics
import sys
import time
import urllib.request

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
API = ('https://www.propertyfinder.ae/api/pwa/property/search'
       '?sorting.sort=featured&filters.category_id={cat}&filters.furnished=all'
       '&pagination.limit=50&pagination.page={page}&filters.price_type=price_type_any'
       '&filters.utilities_price_type=notSelected&filters.locations_ids={loc}&locale=en')
CATS = {1: 'sale', 2: 'rent'}
PAGES = 6            # ٣٠٠ إعلان للمنطقة الواحدة — كفاية لوسيط مستقر
MIN_SAMPLE = 8       # أقل من كده الوسيط بيبقى ضجيج، فمابنكتبوش


def _get(url):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA, 'Accept': 'application/json',
        'Referer': 'https://www.propertyfinder.ae/'})
    raw = urllib.request.urlopen(req, timeout=40).read()
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    return json.loads(raw.decode('utf-8', 'ignore'))


def pull(loc_id, cat, pages=PAGES):
    rows, total = [], None
    for page in range(1, pages + 1):
        try:
            data = _get(API.format(cat=cat, page=page, loc=loc_id))
        except Exception as e:                      # منطقة واحدة مش لازم توقف الباقي
            print(f'  ⚠️ منطقة {loc_id} فئة {cat} صفحة {page}: {e}', file=sys.stderr)
            break
        items = [x['property'] for x in (data.get('listings') or []) if x.get('property')]
        meta = data.get('meta') or {}
        total = meta.get('total_count')
        rows += items
        if not items or page >= (meta.get('page_count') or 1):
            break
        time.sleep(1.2)
    return rows, total


def summarize(rows):
    """{(beds, ptype): {n, median_ppsf, p25, p75, median_price}}"""
    buckets = {}
    for p in rows:
        size = (p.get('size') or {}).get('value') or 0
        price = (p.get('price') or {}).get('value') or 0
        if (p.get('price') or {}).get('is_hidden') or size < 150 or price <= 0:
            continue
        beds = str(p.get('bedrooms') or '').lower()
        beds = 0 if beds == 'studio' else (int(beds) if beds.isdigit() else None)
        if beds is None:
            continue
        key = (beds, (p.get('property_type') or 'Apartment').lower())
        buckets.setdefault(key, []).append((price / size, price))
    out = {}
    for key, vals in buckets.items():
        if len(vals) < MIN_SAMPLE:
            continue
        ppsf = sorted(v[0] for v in vals)
        prices = sorted(v[1] for v in vals)
        q = statistics.quantiles(ppsf, n=4) if len(ppsf) >= 4 else [ppsf[0], statistics.median(ppsf), ppsf[-1]]
        out[key] = {'n': len(vals), 'median_ppsf': statistics.median(ppsf),
                    'p25_ppsf': q[0], 'p75_ppsf': q[2],
                    'median_price': statistics.median(prices)}
    return out


def build(areas):
    index = []
    for area in areas:
        for cat, kind in CATS.items():
            rows, total = pull(area['id'], cat)
            stats = summarize(rows)
            print(f"  {area['name']} · {kind}: عينة {len(rows)} من {total} → {len(stats)} شريحة",
                  file=sys.stderr)
            for (beds, ptype), s in stats.items():
                index.append({'area_id': area['id'], 'area_name': area['name'],
                              'city': area.get('city', ''), 'listing_type': kind,
                              'bedrooms': beds, 'property_type': ptype,
                              'market_total': total, **s})
            time.sleep(1.0)
    return index


def q(v):
    return 'NULL' if v is None else "'" + str(v).replace("'", "''") + "'"


def to_sql(index):
    out = ['BEGIN;', 'DELETE FROM market_index;']
    for r in index:
        out.append(
            "INSERT INTO market_index (area_id, area_name, city, listing_type, bedrooms, "
            "property_type, sample_size, market_total, median_ppsf, p25_ppsf, p75_ppsf, median_price) "
            f"VALUES ({int(r['area_id'])}, {q(r['area_name'])}, {q(r['city'])}, {q(r['listing_type'])}, "
            f"{int(r['bedrooms'])}, {q(r['property_type'])}, {int(r['n'])}, "
            f"{int(r['market_total'] or 0)}, {r['median_ppsf']:.4f}, {r['p25_ppsf']:.4f}, "
            f"{r['p75_ppsf']:.4f}, {r['median_price']:.2f});")
    out.append('COMMIT;')
    return '\n'.join(out)


def main():
    if sys.argv[1] == '--sql':
        sys.stdout.reconfigure(encoding='utf-8')
        print(to_sql(json.load(open(sys.argv[2], encoding='utf-8'))))
        return
    areas = json.load(open(sys.argv[1], encoding='utf-8'))
    index = build(areas)
    json.dump(index, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'✓ {len(index)} شريحة → {sys.argv[2]}', file=sys.stderr)


if __name__ == '__main__':
    main()
