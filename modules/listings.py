"""
العقارات + فيد Property Finder / Bayut

اتنقل من `app.py` ضمن تقسيم الملف (شوف `docs/SPLITTING_APP.md`).
المسارات **زي ما هي بالحرف** — الـBlueprint مسجّل من غير `url_prefix`،
فأي نداء في الواجهة أو تكامل خارجي مابيتأثرش.
"""
import contextlib
import hmac
import os

from offer_inventory import availability, evidence

from flask import (
    Blueprint,  # noqa: F401
    Response,
    request,
)

from core import (
    _ip_rate_ok,
    audit_log,
    check_role,
    db,
    error_response,
    geocode_location,
    logger,
    or_ilike,
    rate_limit,
    require_auth,
    success_response,
)

bp = Blueprint('listings', __name__)

FEED_TOKEN = os.getenv('FEED_TOKEN', '')

@bp.route('/api/listings', methods=['GET'])
@require_auth
def get_listings():
    args = request.args
    try:
        page = int(args.get('page', 1))
        per_page = min(int(args.get('per_page', 50)), 200)
        rooms = args.get('bedrooms')
        # Accept both the encoded 5+ label and the previous numeric 5 option.
        bedrooms = 5 if rooms == '5+' else int(rooms) if rooms else None
        if page < 1 or per_page < 1 or (bedrooms is not None and bedrooms < 0):
            raise ValueError
    except ValueError:
        return error_response('Invalid listing filters or pagination', 400)

    try:
        for_offer = args.get('offerable') == '1'
        columns = '*, owners(name, phone), agents:employees!listings_agent_id_fkey(full_name), projects(name)'
        if for_offer:
            columns = ('id,title,price,currency,status,project_id,reference_number,location,building_name,'
                       'price_recorded_at,features,updated_at')
        elif args.get('fields') == 'selector':
            columns = 'id,title,reference_number,owner_id,location,price,listing_type,status'

        def filtered_query():
            q = db.table('listings').select(columns, count='exact')
            if for_offer:
                q = q.eq('status', 'available').gt('price', 0)
            for key in ('listing_type', 'property_type', 'status'):
                if args.get(key) and not (for_offer and key == 'status'):
                    q = q.eq(key, args[key])
            if bedrooms is not None:
                q = q.gte('bedrooms', 5) if bedrooms == 5 else q.eq('bedrooms', bedrooms)
            search = args.get('search', '').strip()
            if search:
                q = q.or_(or_ilike(
                    ('title', 'location', 'building_name', 'reference_number'),
                    search))
            return q.order('created_at', desc=True).order('id', desc=True)

        start = (page - 1) * per_page
        try:
            result = filtered_query().range(start, start + per_page - 1).execute()
        except Exception as exc:
            # PostgREST may reject a now-empty last page after a deletion.
            if page == 1 or getattr(exc, 'code', None) != 'PGRST103':
                raise
            result = filtered_query().range(0, 0).execute()
            return success_response({'listings': [], 'total': int(result.count),
                                     'page': page, 'per_page': per_page})
        rows = []
        for item in result.data or []:
            if for_offer and availability(item) != 'available':
                continue
            row = item if not for_offer and args.get('fields') == 'selector' else {**item, **evidence(item)}
            if for_offer:
                row.pop('features', None)
            rows.append(row)
        return success_response({'listings': rows, 'total': int(result.count),
                                 'page': page, 'per_page': per_page})
    except Exception as exc:
        logger.warning('Listing query failed: %s', type(exc).__name__)
        return error_response('تعذر تحميل العقارات', 503)


def _valid_project(value):
    if value is None:
        return True
    if not isinstance(value, str) or not value:
        return False
    rows = db.table('projects').select('id').eq('id', value).limit(1).execute().data or []
    return bool(rows and rows[0]['id'] == value)


@bp.route('/api/listings', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_listing():
    try:
        body = request.get_json()
        if not body or not body.get('title'):
            return error_response('Title is required')
        if not _valid_project(body.get('project_id')):
            return error_response('المشروع غير موجود', 404)
        # Auto-geocode
        _loc = body.get('location') or body.get('district') or ''
        _lat = body.get('lat'); _lng = body.get('lng')
        if _loc and not _lat:
            _lat, _lng = geocode_location(_loc, body.get('city', 'Dubai'))

        row = {
            'title':         body['title'],
            'description':   body.get('description'),
            'property_type': body.get('property_type', 'apartment'),
            'listing_type':  body.get('listing_type', 'sale'),
            'price':         body.get('price'),
            'area_sqft':     body.get('area_sqft'),
            'bedrooms':      body.get('bedrooms'),
            'bathrooms':     body.get('bathrooms'),
            'location':      body.get('location'),
            'lat':           _lat,
            'lng':           _lng,
            'building_name': body.get('building_name'),
            'owner_id':      body.get('owner_id'),
            'project_id':    body.get('project_id'),
            'agent_id':      request.user_id,
            'permit_number': body.get('permit_number'),
            'images':        body.get('images'),
            'city':          body.get('city'),
            'status':        body.get('status', 'available'),
            'features':      body.get('features') or [],
            'reference_number': body.get('reference_number'),
            'floor_number':  body.get('floor_number'),
            'parking_spots': body.get('parking_spots'),
            'video_url':     body.get('video_url'),
        }
        data = db.table('listings').insert(row).execute()
        return success_response({'listing': data.data[0] if data.data else {}}, 'Listing created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/listings/<listing_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
def update_listing(listing_id):
    try:
        body = request.get_json()
        allowed = ['title', 'description', 'property_type', 'listing_type', 'price',
                   'area_sqft', 'bedrooms', 'bathrooms', 'location', 'building_name', 'city',
                   'owner_id', 'status', 'permit_number', 'lat', 'lng', 'features', 'images', 'video_url',
                   'reference_number', 'floor_number', 'parking_spots', 'project_id']
        if not _valid_project(body.get('project_id')):
            return error_response('المشروع غير موجود', 404)
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('listings').update(updates).eq('id', listing_id).execute()
        return success_response({'listing': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@bp.route('/api/listings/<listing_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('listing_delete', target_type='listing')
def delete_listing(listing_id):
    """
    حذف عقار.

    ⚠️ المسار ده **مكانش موجود خالص**. `/api/listings` كان فيه
    GET وPOST وPATCH وبس — يعني عقار اتضاف بالغلط مفيش طريقة
    تشيله من الواجهة. الليدز عندها حذف والمشاريع عندها حذف،
    العقارات لأ. (اكتشفناها لما احتجنا نمسح عقار اختبار
    واضطرينا ننزل على قاعدة البيانات مباشرةً.)

    ⚠️ **مش حذف أعمى.** جدولين بيشاوروا على العقار:
        transactions.listing_id   — معاملة مالية
        offer_items.listing_id    — بند في عرض مبعوت للعميل

    حذف عقار وراه معاملة معناه سجل مالي بيشاور على حاجة مش
    موجودة — وده أسوأ من إن العقار يفضل. فبنرفض ونقول السبب،
    والمستخدم يقرر: يمسح المعاملة الأول، أو يغيّر حالة العقار
    لـ`sold`/`archived` بدل الحذف.
    """
    try:
        cur = db.table('listings').select('id, title').eq(
            'id', listing_id).limit(1).execute()
        if not cur.data:
            return error_response('العقار غير موجود', 404)

        blockers = []
        for table, label in (('transactions', 'معاملة'), ('offer_items', 'بند في عروض')):
            result = db.table(table).select('id', count='exact').eq(
                'listing_id', listing_id).limit(0).execute()
            n = result.count
            if n is None:
                return error_response('تعذر التحقق من بيانات العرض', 503)
            if n:
                blockers.append(f'{n} {label}')

        if blockers:
            return error_response(
                'مينفعش تمسح العقار ده — مرتبط بـ' + ' و'.join(blockers) +
                '. امسحهم الأول، أو غيّر حالة العقار بدل ما تمسحه.', 409)

        db.table('listings').delete().eq('id', listing_id).execute()
        return success_response(
            {'deleted': listing_id}, 'تم حذف العقار ✅')
    except Exception as e:
        logger.exception('حذف العقار %s فشل', listing_id)
        return error_response(f'خطأ في الحذف: {e}', 500)


def scrape_listing_from_url(url):
    """
    Scrapes listing data from a public URL (Property Finder, Bayut, etc.).
    Extracts structured schema data or falls back to OG tags and regex.
    """
    import json
    import re

    import requests

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Referer': 'https://www.google.com/'
    }

    try:
        resp = requests.get(url, headers=headers, timeout=15)
        if resp.status_code != 200:
            raise Exception(f"خطأ في الاتصال بالرابط: كود {resp.status_code}")
        html = resp.text
    except Exception as e:
        raise Exception(f"لم نتمكن من جلب صفحة العقار: {str(e)}") from e

    scraped = {
        'title': '',
        'description': '',
        'property_type': 'apartment',
        'listing_type': 'sale',
        'price': None,
        'currency': 'AED',
        'area_sqft': None,
        'bedrooms': None,
        'bathrooms': None,
        'location': '',
        'building_name': '',
        'lat': None,
        'lng': None,
        'images': [],
        'permit_number': '',
        'reference_number': ''
    }

    # Detect listing type from URL or content
    url_lower = url.lower()
    if 'rent' in url_lower or 'lease' in url_lower:
        scraped['listing_type'] = 'rent'
    elif 'buy' in url_lower or 'sale' in url_lower:
        scraped['listing_type'] = 'sale'

    # Detect property type from URL
    for pt in ['apartment', 'villa', 'townhouse', 'penthouse', 'duplex', 'loft', 'land', 'office', 'retail']:
        if pt in url_lower:
            scraped['property_type'] = pt
            break

    # Parse application/ld+json script tags
    ld_jsons = re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.DOTALL)
    for ld_text in ld_jsons:
        try:
            data = json.loads(ld_text.strip())
            items = []
            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                items = data.get('@graph', [data])

            for item in items:
                if not isinstance(item, dict):
                    continue
                itype = item.get('@type', '')
                if isinstance(itype, list):
                    itype = itype[0] if itype else ''

                is_listing = any(t in str(itype).lower() for t in ['residence', 'apartment', 'house', 'accommodation', 'product', 'place', 'listing'])
                if is_listing or not scraped['title']:
                    if item.get('name') and not scraped['title']:
                        scraped['title'] = item.get('name')
                    if item.get('description') and not scraped['description']:
                        scraped['description'] = item.get('description')

                    offers = item.get('offers')
                    if offers:
                        if isinstance(offers, list):
                            offers = offers[0]
                        if isinstance(offers, dict):
                            price = offers.get('price')
                            if price:
                                with contextlib.suppress(ValueError):
                                    scraped['price'] = float(re.sub(r'[^\d.]', '', str(price)))
                            if offers.get('priceCurrency'):
                                scraped['currency'] = offers.get('priceCurrency')

                    floor_size = item.get('floorSize')
                    if floor_size:
                        if isinstance(floor_size, dict):
                            val = floor_size.get('value')
                            if val:
                                with contextlib.suppress(ValueError):
                                    scraped['area_sqft'] = float(re.sub(r'[^\d.]', '', str(val)))
                        else:
                            with contextlib.suppress(ValueError):
                                scraped['area_sqft'] = float(re.sub(r'[^\d.]', '', str(floor_size)))

                    for bed_key in ['numberOfRooms', 'bedrooms', 'numBedrooms']:
                        if item.get(bed_key):
                            with contextlib.suppress(ValueError):
                                scraped['bedrooms'] = int(item.get(bed_key))
                    for bath_key in ['numberOfBathroomsTotal', 'bathrooms', 'numBathrooms']:
                        if item.get(bath_key):
                            with contextlib.suppress(ValueError):
                                scraped['bathrooms'] = int(item.get(bath_key))

                    address = item.get('address')
                    if address:
                        if isinstance(address, dict):
                            parts = []
                            for k in ['streetAddress', 'addressLocality', 'addressRegion', 'addressCountry']:
                                if address.get(k):
                                    parts.append(address.get(k))
                            if parts:
                                scraped['location'] = ', '.join(parts)
                        elif isinstance(address, str):
                            scraped['location'] = address

                    geo = item.get('geo')
                    if geo and isinstance(geo, dict):
                        lat = geo.get('latitude') or geo.get('lat')
                        lng = geo.get('longitude') or geo.get('lng')
                        if lat and lng:
                            try:
                                scraped['lat'] = float(lat)
                                scraped['lng'] = float(lng)
                            except ValueError:
                                logger.debug('عطل مكتوم في app.py:5358', exc_info=True)

                    images = item.get('image')
                    if images:
                        if isinstance(images, list):
                            scraped['images'] = [img.get('contentUrl') if isinstance(img, dict) else img for img in images if img]
                        elif isinstance(images, dict):
                            scraped['images'] = [images.get('contentUrl') or images.get('url')]
                        elif isinstance(images, str):
                            scraped['images'] = [images]
        except Exception:
            logger.debug('عطل مكتوم في app.py:5369', exc_info=True)

    if scraped['description']:
        scraped['description'] = re.sub(r'<[^>]*>', '', scraped['description']).strip()

    # Fallbacks
    if not scraped['title']:
        title_m = re.search(r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if title_m:
            scraped['title'] = title_m.group(1).strip()
        else:
            title_m = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE)
            if title_m:
                scraped['title'] = title_m.group(1).strip()

    if not scraped['description']:
        desc_m = re.search(r'<meta[^>]*property=["\']og:description["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if desc_m:
            scraped['description'] = desc_m.group(1).strip()

    if not scraped['images']:
        img_m = re.findall(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if img_m:
            scraped['images'] = [img.strip() for img in img_m if img]

    if not scraped['price']:
        price_m = re.search(r'(?:AED|USD|EGP|Price)\s*[:]?\s*([\d,]+)', html, re.IGNORECASE)
        if price_m:
            with contextlib.suppress(ValueError):
                scraped['price'] = float(price_m.group(1).replace(',', ''))

    if not scraped['bedrooms']:
        bed_m = re.search(r'(\d+)\s*(?:bed|bedroom|bd|غرفة|غرف)', html, re.IGNORECASE)
        if bed_m:
            with contextlib.suppress(ValueError):
                scraped['bedrooms'] = int(bed_m.group(1))

    if not scraped['bathrooms']:
        bath_m = re.search(r'(\d+)\s*(?:bath|bathroom|ba|حمام|حمامات)', html, re.IGNORECASE)
        if bath_m:
            with contextlib.suppress(ValueError):
                scraped['bathrooms'] = int(bath_m.group(1))

    if not scraped['area_sqft']:
        area_m = re.search(r'(\d+[\d,]*)\s*(?:sqft|sq\.?\s*ft\.?|متر|م٢|متر مربع)', html, re.IGNORECASE)
        if area_m:
            with contextlib.suppress(ValueError):
                scraped['area_sqft'] = float(area_m.group(1).replace(',', ''))

    permit_m = re.search(r'(?:permit number|permit|رقم التصريح|license)\s*(?::|is)?\s*([a-zA-Z0-9-]+)', html, re.IGNORECASE)
    if permit_m:
        scraped['permit_number'] = permit_m.group(1).strip()

    ref_m = re.search(r'(?:reference number|reference|ref|المرجع|مرجع)\s*(?::|is)?\s*([a-zA-Z0-9-]+)', html, re.IGNORECASE)
    if ref_m:
        scraped['reference_number'] = ref_m.group(1).strip()

    if not scraped['title']:
        scraped['title'] = "Imported Listing"

    # Clean up duplicate/empty images
    if scraped['images']:
        seen = set()
        clean_imgs = []
        for img in scraped['images']:
            if img and img.startswith('http') and img not in seen:
                seen.add(img)
                clean_imgs.append(img)
        scraped['images'] = clean_imgs
    else:
        scraped['images'] = []

    return scraped


@bp.route('/api/listings/import-url', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@rate_limit('listing_import_url', max_per_min=10)
def import_listing_from_url():
    """Import property listing from a public URL."""
    try:
        body = request.get_json()
        if not body or not body.get('url'):
            return error_response('الرابط مطلوب للبدء بالاستيراد')

        url = body['url'].strip()
        # ⚠️ إعلان Property Finder متزامن عندنا أصلاً؟ رجّعه بدل ما نكرّره.
        # ولو مش موجود، Property Finder بيرد 403 على عناوين الداتا سنتر
        # (شوف pf_link.py) — فالرسالة لازم تقول كده بدل «كود 403» الخام.
        import pf_link
        _pf = pf_link.find(url)
        if _pf:
            existing = pf_link.lookup(db, _pf)
            if existing:
                return success_response(
                    {'listing': existing, 'already': True},
                    'العقار ده موجود بالفعل في النظام (متزامن من Property Finder) ✅')
        try:
            scraped = scrape_listing_from_url(url)
        except Exception as e:
            if _pf and '403' in str(e):
                logger.warning('استيراد إعلان Property Finder اتمنع (403): %s', url)
                return error_response(
                    'Property Finder مابيسمحش بسحب الإعلان من السيرفر مباشرة. '
                    'إعلانات الشركة بتتزامن مع النظام من حسابها على Property Finder — '
                    'لو ده إعلان جديد ولسه ماظهرش، ضيفه من «عقار جديد» أو كلّم الدعم يعمل مزامنة.', 422)
            raise

        row = {
            'title': scraped['title'],
            'description': scraped['description'],
            'property_type': scraped['property_type'],
            'listing_type': scraped['listing_type'],
            'price': scraped['price'],
            'currency': scraped['currency'],
            'area_sqft': scraped['area_sqft'],
            'bedrooms': scraped['bedrooms'],
            'bathrooms': scraped['bathrooms'],
            'location': scraped['location'] or scraped['building_name'] or 'Dubai',
            'building_name': scraped['building_name'] or None,
            'lat': scraped['lat'],
            'lng': scraped['lng'],
            'images': scraped['images'],
            'permit_number': scraped['permit_number'] or None,
            'reference_number': scraped['reference_number'] or None,
            'agent_id': request.user_id,
            'status': 'available'
        }

        data = db.table('listings').insert(row).execute()

        if not data.data:
            return error_response('فشل حفظ العقار في قاعدة البيانات')

        return success_response({'listing': data.data[0]}, 'تم استيراد العقار بنجاح وبدون إعلانات!', 201)
    except Exception as e:
        return error_response(f'حدث خطأ أثناء الاستيراد: {str(e)}', 500)


def generate_pf_xml(listings):
    import json

    # XML Header
    xml_str = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml_str += '<list>\n'

    def get_offering_type(l_type, p_type):
        is_comm = str(p_type).lower() in ['office', 'retail', 'warehouse', 'commercial', 'land']
        if str(l_type).lower() == 'rent':
            return 'CR' if is_comm else 'RR'
        return 'CS' if is_comm else 'RS'

    def get_pf_property_type(p_type):
        mapping = {
            'apartment': 'AP',
            'villa': 'VH',
            'townhouse': 'TH',
            'penthouse': 'PH',
            'duplex': 'DP',
            'loft': 'LO',
            'office': 'OF',
            'retail': 'RE',
            'land': 'LA',
            'warehouse': 'WH'
        }
        return mapping.get(str(p_type).lower(), 'AP')

    # ═══════════════════════════════════════════════════════════
    #  تهريب قيم الـXML
    # ═══════════════════════════════════════════════════════════
    #  ⚠️ عيبين كانوا هنا:
    #
    #  ١. حقول كتير كانت بتتشابك **خام** من غير `cdata` ولا تهريب:
    #     `reference_number` و`permit_number` (اللي الموظف بيكتبهم
    #     بإيده) وإيميل وتليفون المندوب. قيمة فيها `</permit_number>`
    #     بتكسر الـXML كله — والتغذية دي بتروح لبروبرتي فايندر
    #     وبيوت، فعقار واحد بقيمة مشوّهة بيوقّع **كل** المخزون
    #     عندهم، مش صف واحد.
    #
    #  ٢. `cdata` كانت بتشيل `]]>` **مرة واحدة**. النص `]]]]>>`
    #     بعد الاستبدال بيبقى `]]>` — يعني الاستبدال نفسه بيرجّع
    #     المُنهي للحياة. لازم تكرار لحد ما تستقر.
    from xml.sax.saxutils import escape as _xml_escape

    def esc(value):
        """قيمة آمنة لعنصر XML عادي (& < > بيتحوّلوا لكيانات)."""
        if value is None:
            return ''
        return _xml_escape(str(value))

    def cdata(text):
        if not text:
            return ""
        clean_text = str(text).replace("<![CDATA[", "")
        # التكرار مقصود: استبدال واحد ممكن يكوّن `]]>` جديدة
        while "]]>" in clean_text:
            clean_text = clean_text.replace("]]>", "")
        return f"<![CDATA[{clean_text}]]>"

    for lst in listings:
        ref_num = lst.get('reference_number') or f"ALS-{lst.get('id')[:8].upper()}"
        xml_str += '  <property>\n'
        xml_str += f'    <reference_number>{esc(ref_num)}</reference_number>\n'
        xml_str += f'    <permit_number>{esc(lst.get("permit_number") or "")}</permit_number>\n'
        xml_str += f'    <offering_type>{get_offering_type(lst.get("listing_type"), lst.get("property_type"))}</offering_type>\n'
        xml_str += f'    <property_type>{get_pf_property_type(lst.get("property_type"))}</property_type>\n'
        xml_str += f'    <title>{cdata(lst.get("title"))}</title>\n'
        xml_str += f'    <description>{cdata(lst.get("description"))}</description>\n'
        xml_str += f'    <price>{esc(lst.get("price") or "")}</price>\n'
        xml_str += f'    <currency>{esc(lst.get("currency") or "AED")}</currency>\n'
        xml_str += f'    <size>{esc(lst.get("area_sqft") or "")}</size>\n'
        xml_str += f'    <bedroom>{esc(lst.get("bedrooms") or "0")}</bedroom>\n'
        xml_str += f'    <bathroom>{esc(lst.get("bathrooms") or "0")}</bathroom>\n'

        city = lst.get('city') or 'Dubai'
        district = lst.get('district') or lst.get('location') or 'Dubai'
        xml_str += f'    <city>{cdata(city)}</city>\n'
        xml_str += f'    <community>{cdata(district)}</community>\n'
        if lst.get('building_name'):
            xml_str += f'    <property_name>{cdata(lst.get("building_name"))}</property_name>\n'

        if lst.get('lat') is not None and lst.get('lng') is not None:
            xml_str += f'    <latitude>{esc(lst.get("lat"))}</latitude>\n'
            xml_str += f'    <longitude>{esc(lst.get("lng"))}</longitude>\n'

        furn_val = str(lst.get('furnished')).lower()
        furn_code = "0"
        if 'unfurnished' in furn_val:
            furn_code = "0"
        elif 'partly' in furn_val:
            furn_code = "2"
        elif 'furnished' in furn_val:
            furn_code = "1"
        xml_str += f'    <furnished>{furn_code}</furnished>\n'

        xml_str += f'    <parking>{esc(lst.get("parking_spots") or "0")}</parking>\n'

        agent = lst.get('agents') or {}
        agent_name = agent.get('full_name') or 'Al Saeb Real Estate'
        agent_email = agent.get('email') or 'info@al-saeb.ae'
        agent_phone = agent.get('phone') or '+97140000000'
        xml_str += '    <agent>\n'
        xml_str += f'      <name>{cdata(agent_name)}</name>\n'
        xml_str += f'      <email>{esc(agent_email)}</email>\n'
        xml_str += f'      <phone>{esc(agent_phone)}</phone>\n'
        xml_str += '    </agent>\n'

        xml_str += '    <images>\n'
        images = lst.get('images') or []
        if isinstance(images, str):
            try:
                images = json.loads(images)
            except Exception:
                images = []
        for img in images:
            if img:
                xml_str += f'      <image>{cdata(img)}</image>\n'
        xml_str += '    </images>\n'

        xml_str += '  </property>\n'

    xml_str += '</list>'
    return xml_str


def _feed_denied():
    """
    تغذيات البوابات بترجّع كل الإعلانات ومعاها أسماء وإيميلات
    الموظفين. من غير توكن أي حد يقدر يسحب مخزونك وفريقك كامل.

    التحقق فاشل-مغلق عن قصد: لو FEED_TOKEN مش متظبط، التغذية
    بتتقفل بدل ما تفضل مكشوفة.
    """
    if not FEED_TOKEN:
        logger.error('FEED_TOKEN مش متظبط — تغذيات البوابات مقفولة')
        return Response('<error>feed disabled</error>', status=503,
                        mimetype='application/xml')
    token = request.args.get('token', '')
    if not hmac.compare_digest(token, FEED_TOKEN):
        return Response('<error>forbidden</error>', status=403,
                        mimetype='application/xml')
    if not _ip_rate_ok('feeds', max_per_min=12):
        return Response('<error>too many requests</error>', status=429,
                        mimetype='application/xml')
    return None


def _render_listings_feed():
    """الاتنين بيستخدموا نفس المولّد — الفرق في الاسم بس."""
    denied = _feed_denied()
    if denied is not None:
        return denied
    try:
        data = db.table('listings')\
            .select('*, agents:employees!listings_agent_id_fkey(full_name, email)')\
            .eq('status', 'available')\
            .execute()
        return Response(generate_pf_xml(data.data or []), mimetype='application/xml')
    except Exception:
        # التفاصيل تروح للّوج مش للعميل — كانت بتسرّب بنية القاعدة
        logger.exception('feed generation failed')
        return Response('<error>feed unavailable</error>', status=500,
                        mimetype='application/xml')


@bp.route('/api/feeds/propertyfinder', methods=['GET'])
def feed_propertyfinder():
    """Property Finder XML Feed. محتاج ?token=FEED_TOKEN"""
    return _render_listings_feed()


@bp.route('/api/feeds/bayut', methods=['GET'])
def feed_bayut():
    """Bayut XML Feed. محتاج ?token=FEED_TOKEN"""
    return _render_listings_feed()
