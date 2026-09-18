#!/usr/bin/env python3
"""
JSON إعلانات Property Finder (من `pf_broker_export.js`) → SQL لجدول `listings`.

بيحدّث الموجود برقم الإعلان (`features->>'pf_id'`)، ويضيف الجديد، واللي
اتشال من Property Finder بيتعلّم `off_market` — **مابيتمسحش**، عشان
ليد قديم مربوط بيه مايفقدش الوحدة اللي سأل عليها.

    python scripts/pf_listings_sql.py listings.json > load.sql
    docker exec -i <postgres> psql -U <user> -d <db> -v ON_ERROR_STOP=1 < load.sql
"""
import json
import re
import sys

AMENITY_AR = {
    'AC': 'تكييف مركزي', 'BA': 'بلكونة', 'BW': 'دواليب مدمجة', 'CP': 'موقف مغطى',
    'SP': 'حمام سباحة مشترك', 'PP': 'حمام سباحة خاص', 'SY': 'جيم مشترك', 'PY': 'جيم خاص',
    'SE': 'أمن', 'CS': 'كونسيرج', 'PA': 'مسموح بالحيوانات', 'PR': 'حديقة أطفال',
    'VW': 'إطلالة مائية', 'BL': 'إطلالة على معلم', 'MR': 'غرفة خادمة', 'ST': 'غرفة تخزين',
    'WC': 'غرفة ملابس', 'BK': 'مطبخ مجهز', 'LB': 'لوبي', 'SS': 'سبا مشترك',
    'CO': 'منطقة أطفال', 'BR': 'شواء', 'PG': 'حديقة خاصة', 'VC': 'غرفة غسيل', 'PJ': 'جاكوزي خاص',
}
FURNISHED = {'YES': 'furnished', 'NO': 'unfurnished', 'PARTLY': 'semi-furnished'}


def q(v):
    if v is None:
        return 'NULL'
    return "'" + str(v).replace("'", "''") + "'"


def num(v):
    t = str(v if v is not None else '').strip()
    return t if re.fullmatch(r'-?\d+(?:\.\d+)?', t) else 'NULL'


def row(p):
    loc = p.get('location') or {}
    coords = loc.get('coordinates') or {}
    price = p.get('price') or {}
    size = p.get('size') or {}
    beds = str(p.get('bedrooms') or '').lower()
    ptype = (p.get('property_type') or 'apartment').lower()
    if beds == 'studio':
        bedrooms = 0
        ptype = 'studio' if ptype == 'apartment' else ptype
    else:
        bedrooms = int(beds) if beds.isdigit() else None
    path_name = (loc.get('path_name') or '').split(',')
    images = [i.get('medium') or i.get('small') for i in (p.get('images') or []) if i]
    amen = p.get('amenities') or []
    path = (loc.get('path') or '').split('.')
    features = {
        'pf_id': str(p.get('id')),
        # رقم المنطقة عند Property Finder — بيربط الإعلان بمؤشر السوق
        'pf_area_id': int(path[1]) if len(path) > 1 and path[1].isdigit() else None,
        'pf_city_id': int(path[0]) if path and path[0].isdigit() else None,
        'pf_url': p.get('share_url'),
        'price_period': price.get('period'),
        'amenities': amen,
        'amenities_ar': [AMENITY_AR[a] for a in amen if a in AMENITY_AR],
        'pf_agent': (p.get('agent') or {}).get('name'),
        'listed_date': p.get('listed_date'),
        'source': 'propertyfinder',
        # النسخة العربية الرسمية من Property Finder (`locale=ar`). الإنجليزي
        # بيفضل في الأعمدة الأساسية لأن البوت ومطابقة اللينكات شغّالين
        # عليه؛ الواجهة بتعرض العربي لما اللغة عربي.
        'title_ar': ((p.get('_ar') or {}).get('title') or None),
        'location_ar': ((p.get('_ar') or {}).get('location') or None),
        'description_ar': (((p.get('_ar') or {}).get('description') or '')[:6000] or None),
    }
    return {
        'pf_id': str(p.get('id')),
        'title': p.get('title') or 'وحدة',
        'description': (p.get('description') or '')[:6000],
        'property_type': ptype,
        'listing_type': p.get('_listing_type') or ('rent' if price.get('period') in ('yearly', 'monthly') else 'sale'),
        'price': None if price.get('is_hidden') else price.get('value'),
        'currency': price.get('currency') or 'AED',
        'area_sqft': size.get('value') if (size.get('unit') or 'sqft') == 'sqft' else None,
        'bedrooms': bedrooms,
        'bathrooms': p.get('bathrooms_value') or p.get('bathrooms'),
        'location': loc.get('full_name'),
        'city': (path_name[0].strip() if path_name and path_name[0] else 'Abu Dhabi'),
        'district': (path_name[1].strip() if len(path_name) > 1 else loc.get('name')),
        'building_name': loc.get('name'),
        'lat': coords.get('lat'), 'lng': coords.get('lon'),
        'images': images[:12],
        'features': features,
        'permit_number': p.get('rera'),
        'reference_number': p.get('reference'),
        'furnished': FURNISHED.get(str(p.get('furnished') or '').upper(), 'unfurnished'),
    }


def main():
    data = json.load(open(sys.argv[1], encoding='utf-8'))
    rows = [row(p) for p in data['listings']]
    out = ['BEGIN;']
    for r in rows:
        cols = {
            'title': q(r['title']), 'description': q(r['description']),
            'property_type': q(r['property_type']), 'listing_type': q(r['listing_type']),
            'price': num(r['price']), 'currency': q(r['currency']), 'area_sqft': num(r['area_sqft']),
            'bedrooms': ('NULL' if r['bedrooms'] is None else str(int(r['bedrooms']))),
            'bathrooms': ('NULL' if not str(r['bathrooms'] or '').isdigit() else str(int(r['bathrooms']))),
            'location': q(r['location']), 'city': q(r['city']), 'district': q(r['district']),
            'building_name': q(r['building_name']), 'lat': num(r['lat']), 'lng': num(r['lng']),
            'images': q(json.dumps(r['images'], ensure_ascii=False)) + '::jsonb',
            'features': q(json.dumps(r['features'], ensure_ascii=False)) + '::jsonb',
            'permit_number': q(r['permit_number']), 'reference_number': q(r['reference_number']),
            'furnished': q(r['furnished']), 'status': "'available'",
        }
        sets = ', '.join(f'{k} = {v}' for k, v in cols.items())
        pid = q(r['pf_id'])
        out.append(f"UPDATE listings SET {sets}, updated_at = now() WHERE features->>'pf_id' = {pid};")
        out.append(
            f"INSERT INTO listings ({', '.join(cols)}) SELECT {', '.join(cols.values())} "
            f"WHERE NOT EXISTS (SELECT 1 FROM listings WHERE features->>'pf_id' = {pid});")
    ids = ', '.join(q(r['pf_id']) for r in rows)
    if ids:
        out.append("UPDATE listings SET status = 'off_market', updated_at = now() "
                   f"WHERE features->>'source' = 'propertyfinder' AND features->>'pf_id' NOT IN ({ids}) "
                   "AND status = 'available';")
    out.append('COMMIT;')
    sys.stdout.reconfigure(encoding='utf-8')
    print('\n'.join(out))


if __name__ == '__main__':
    main()
