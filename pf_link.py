"""
لينكات Property Finder في رسايل العملاء → الإعلان الحقيقي من قاعدتنا.

⚠️ **ليه مابنفتحش اللينك لايف:** Property Finder بيرد 403 على عناوين
الداتا سنتر (اتجرّب ١٧ سبتمبر ٢٠٢٦ من السيرفر، حتى مع انتحال بصمة
متصفح حقيقي). أي بوت بيعتمد على فتح الصفحة هيفشل عند أول عميل. فبدل
كده إعلانات الشركة نفسها متخزّنة عندنا (`listings`)، والرسالة بتتطابق
عليها برقم الإعلان.

الأشكال اللي بتوصل فعلاً:

1. **الرسالة الجاهزة من زرار واتساب في Property Finder** (متقرية من
   الموقع نفسه):

       Hello,
       I would like to get more information about this property:
       Reference: 4Z898PE8SZPQKBTC046M88Y3YW
       Type: Apartment
       Price: 127,000 AED/year
       Location: Al Rayyana
       Link: https://www.propertyfinder.ae/to/144617102/en

2. لينك الصفحة الكامل:
   ``https://www.propertyfinder.ae/en/plp/rent/apartment-for-rent-abu-dhabi-...-144617102.html``

3. اللينك القصير لوحده: ``propertyfinder.ae/to/144617102``

لو الإعلان مش عندنا (اتأجر، اتشال، أو إعلان شركة تانية)، بنرجع اللي
نقدر نفهمه من اللينك نفسه (إيجار/بيع، النوع، المنطقة) — **من غير سعر**،
عشان البوت مايخترعش رقم.
"""
import logging
import re

logger = logging.getLogger(__name__)

_DOMAIN = r'(?:https?://)?(?:www\.)?propertyfinder\.ae'
# /en/plp/rent/apartment-for-rent-abu-dhabi-al-reem-island-marina-rise-tower-144603174.html
_PLP = re.compile(_DOMAIN + r'/(?:en|ar)/plp/([a-z\-]+)/([a-z0-9\-]+?)-(\d{5,})\.html', re.I)
# /to/144617102 أو /to/144617102/en
_SHORT = re.compile(_DOMAIN + r'/to/(\d{5,})', re.I)
# Reference: 4Z898PE8SZPQKBTC046M88Y3YW
_REF = re.compile(r'\bRef(?:erence)?(?:\s*(?:no\.?|number|#))?\s*[:：]\s*([A-Z0-9][A-Z0-9\-_/]{3,40})', re.I)

_KIND = {'rent': 'rent', 'buy': 'sale', 'commercial-rent': 'rent', 'commercial-buy': 'sale'}


def find(text: str) -> dict | None:
    """
    بيرجّع أول إعلان Property Finder في الرسالة، أو None.

    {'pf_id': '144617102', 'reference': '4Z89…', 'listing_type': 'rent'|'sale'|None,
     'slug': 'apartment-for-rent-abu-dhabi-…', 'url': '…'}
    """
    t = str(text or '')
    if 'propertyfinder' not in t.lower() and not _REF.search(t):
        return None
    out = {'pf_id': None, 'reference': None, 'listing_type': None, 'slug': None, 'url': None}
    m = _PLP.search(t)
    if m:
        out.update(pf_id=m.group(3), listing_type=_KIND.get(m.group(1).lower()),
                   slug=m.group(2).lower(), url=m.group(0))
    s = _SHORT.search(t)
    if s and not out['pf_id']:
        out.update(pf_id=s.group(1), url=s.group(0))
    r = _REF.search(t)
    # «Reference:» لوحدها من غير أي أثر لـ Property Finder ممكن تكون
    # رقم فاتورة أو طلب — مابنعتبرهاش غير لو الرسالة فيها الموقع.
    if r and 'propertyfinder' in t.lower():
        out['reference'] = r.group(1).strip()
    if not (out['pf_id'] or out['reference']):
        return None
    if not out['listing_type'] and re.search(r'/\s*year|yearly|/\s*month|monthly', t, re.I):
        out['listing_type'] = 'rent'
    return out


def lookup(supabase, hit: dict) -> dict | None:
    """الإعلان من `listings` برقم Property Finder أو بالمرجع. None لو مش موجود."""
    if not hit:
        return None
    cols = ('id, title, property_type, listing_type, price, currency, area_sqft, bedrooms, '
            'bathrooms, location, district, building_name, status, furnished, '
            'reference_number, permit_number, features, agent_id')
    tries = []
    if hit.get('pf_id'):
        tries.append(('features->>pf_id', hit['pf_id']))
    if hit.get('reference'):
        tries.append(('reference_number', hit['reference']))
    for col, val in tries:
        try:
            rows = supabase.table('listings').select(cols).eq(col, val).limit(1).execute().data or []
        except Exception:
            logger.warning('بحث إعلان Property Finder فشل (%s=%s)', col, val, exc_info=True)
            continue
        if isinstance(rows, dict):
            rows = [rows]
        if rows:
            return rows[0]
    return None


def resolve(supabase, hit: dict) -> tuple[dict | None, bool]:
    """
    (الإعلان، هل هو من إعلاناتنا؟)

    القاعدة الأول — إعلاناتنا متزامنة وبتتقرا فورًا ومابتستهلكش باقة
    البروكسي. اللينك اللي بره إعلاناتنا بيتفتح لايف عبر البروكسي
    (`pf_fetch`) لو متظبط، وإلا بنرجّع (None, False).
    """
    ours = lookup(supabase, hit)
    if ours:
        return ours, True
    url = hit.get('url') or ''
    if url and not url.startswith('http'):
        url = 'https://' + url
    if not url and hit.get('pf_id'):
        url = f"https://www.propertyfinder.ae/to/{hit['pf_id']}/en"
    if not url:
        return None, False
    try:
        import pf_fetch
        if not pf_fetch.is_enabled():
            return None, False
        return pf_fetch.fetch_listing(url), False
    except Exception:
        logger.warning('فتح لينك Property Finder لايف فشل', exc_info=True)
        return None, False


def _money(v):
    t = str(v if v is not None else '').strip()
    if not re.fullmatch(r'\d+(?:\.\d+)?', t):
        return ''
    return f'{int(float(t)):,}'


def describe(listing: dict | None, hit: dict, supabase=None, ours: bool = True) -> str:
    """سطور سياق للبوت. من غير الإعلان: اللي في اللينك بس، ومن غير سعر."""
    if listing:
        f = listing.get('features') or {}
        kind = 'إيجار' if listing.get('listing_type') == 'rent' else 'بيع'
        period = f.get('price_period')
        per = {'yearly': ' في السنة', 'monthly': ' في الشهر'}.get(period, '')
        price = _money(listing.get('price'))
        bits = [
            f"النوع: {listing.get('property_type') or ''} — {kind}",
            f"المكان: {listing.get('location') or listing.get('district') or ''}",
            (f"السعر: {price} {listing.get('currency') or 'AED'}{per}" if price else 'السعر: عند الطلب'),
        ]
        if listing.get('bedrooms') is not None:
            beds = listing.get('bedrooms')
            bits.append('غرف النوم: استوديو' if beds == 0 else f'غرف النوم: {beds}')
        if listing.get('bathrooms'):
            bits.append(f"الحمامات: {listing['bathrooms']}")
        if listing.get('area_sqft'):
            bits.append(f"المساحة: {_money(listing['area_sqft'])} قدم²")
        if listing.get('furnished'):
            bits.append(f"الفرش: {listing['furnished']}")
        am = f.get('amenities_ar') or f.get('amenities') or []
        if am:
            bits.append('المميزات: ' + '، '.join(map(str, am[:6])))
        status = listing.get('status') or 'available'
        avail = ('متاح' if status == 'available'
                 else 'مش متاح دلوقتي (' + status + ') — قوله بصراحة واعرض عليه بدائل')
        bits.append(f'الحالة: {avail}')
        # مقارنة بالسوق — «لقطة» بتبقى رقم مش رأي (شوف deal_score.py)
        if supabase is not None:
            try:
                import deal_score
                deal_line = deal_score.line(deal_score.score(supabase, listing))
                if deal_line:
                    bits.append(deal_line)
            except Exception:
                logger.warning('حساب مقارنة السوق فشل', exc_info=True)
        head = ('**العميل بعت إعلان من إعلاناتنا على Property Finder — دي بياناته الحقيقية '
                '(اتكلم عنها بالتحديد، ومتخترعش أي تفصيلة مش مكتوبة هنا):**') if ours else (
            '**العميل بعت إعلان على Property Finder **مش من إعلاناتنا** (معروض من: '
            + str((listing.get('features') or {}).get('broker') or 'وسيط تاني')
            + '). اقرا بياناته واتكلم عنها بصدق، بس **متقولش إنه عندنا** ولا توعد بمعاينة — '
            'لو العميل عايزه، حوّل لزميلك يشوف إمكانية الترتيب:**')
        return (head + '\n- '
                + '\n- '.join(bits)
                + f"\n- رقم الإعلان: {(f.get('pf_id') or hit.get('pf_id') or '')}")
    # مش لاقيينه عندنا
    guess = []
    if hit.get('listing_type'):
        guess.append('إيجار' if hit['listing_type'] == 'rent' else 'بيع')
    if hit.get('slug'):
        words = re.sub(r'-(for-rent|for-sale)-', ' | ', hit['slug']).replace('-', ' ')
        guess.append(words)
    g = (' — من اللينك: ' + ' / '.join(guess)) if guess else ''
    return ('**العميل بعت لينك إعلان من Property Finder مش موجود في إعلاناتنا الحالية'
            f'{g}.** ممكن يكون اتأجر/اتباع أو اتشال. **متقولش سعر ولا تفاصيل من دماغك.** '
            'قوله إنك هتتأكد من حالته، واسأله عن اللي عاجبه فيه (المنطقة، عدد الغرف، '
            'الميزانية) عشان تعرض عليه المتاح، وحوّل لزميلك.')
