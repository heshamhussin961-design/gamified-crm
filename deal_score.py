"""
هل الإعلان ده «لقطة» ولا سعره عادي؟

بيقارن سعر القدم المربع بوسيط السوق لنفس (المنطقة × عدد الغرف × النوع ×
إيجار/بيع) من جدول `market_index` (شوف scripts/pf_market_index.py).

⚠️ **المقارنة مع أسعار الطلب مش أسعار التعاقد.** يعني «أرخص من المعروض
في المنطقة»، مش «أرخص من اللي اتباع فعلاً». الفرق ده بيتقال للعميل
بالنص — الكلمتين مش نفس الحاجة، واللي بيخلطهم بيوعد بحاجة مش مضمونة.

⚠️ وخصم كبير أوي مش دايماً بشارة خير: ممكن يكون الإعلان قديم/سعره غلط،
أو الوحدة فيها مشكلة (دور أرضي على شارع، إطلالة مسدودة، مساحة مكتوبة
غلط). عشان كده تحت −٤٠٪ الوصف بيبقى «يتأكد منه» مش «لقطة».
"""
import logging
import re

logger = logging.getLogger(__name__)

# حدود الوصف — نسبة الفرق عن وسيط السوق
HOT = -25.0       # لقطة
GOOD = -12.0      # أقل من السوق
HIGH = 15.0       # أعلى من السوق
SUSPICIOUS = -40.0
MIN_SAMPLE = 8


def _num(v):
    t = str(v if v is not None else '').strip()
    if not re.fullmatch(r'-?\d+(?:\.\d+)?', t):
        return None
    f = float(t)
    return f if f > 0 else None


def lookup_market(supabase, *, area_name=None, area_id=None, listing_type=None,
                  bedrooms=None, property_type=None):
    """شريحة السوق المطابقة — أو None."""
    if listing_type not in ('sale', 'rent') or bedrooms is None:
        return None
    try:
        q = supabase.table('market_index').select('*').eq('listing_type', listing_type).eq(
            'bedrooms', int(bedrooms))
        if area_id:
            q = q.eq('area_id', int(area_id))
        elif area_name:
            q = q.eq('area_name', area_name)
        else:
            return None
        rows = q.limit(12).execute().data or []
    except Exception:
        logger.warning('قراءة مؤشر السوق فشلت', exc_info=True)
        return None
    if isinstance(rows, dict):
        rows = [rows]
    rows = [r for r in rows if (r.get('sample_size') or 0) >= MIN_SAMPLE]
    if not rows:
        return None
    pt = (property_type or '').strip().lower()
    exact = [r for r in rows if (r.get('property_type') or '').lower() == pt]
    # نفس النوع أولاً؛ وإلا أكبر عينة (أقرب حاجة للسوق العام في المنطقة)
    return (exact or sorted(rows, key=lambda r: -(r.get('sample_size') or 0)))[0]


def score(supabase, listing: dict) -> dict | None:
    """
    {'pct': -23.4, 'label': 'لقطة', 'median_ppsf': 95.2, 'ppsf': 73.0,
     'sample': 28, 'area': 'Al Reem Island'} — أو None لو مفيش مرجع.
    """
    price = _num(listing.get('price'))
    size = _num(listing.get('area_sqft'))
    if not price or not size:
        return None
    beds = listing.get('bedrooms')
    if beds is None:
        return None
    f = listing.get('features') or {}
    row = lookup_market(
        supabase,
        area_id=f.get('pf_area_id'),
        area_name=(listing.get('district') or '').strip() or None,
        listing_type=listing.get('listing_type'),
        bedrooms=beds,
        property_type=listing.get('property_type'))
    if not row:
        return None
    median = _num(row.get('median_ppsf'))
    if not median:
        return None
    ppsf = price / size
    pct = (ppsf - median) / median * 100
    if pct <= SUSPICIOUS:
        label = 'أرخص بكتير من السوق — يتأكد منه'
    elif pct <= HOT:
        label = 'لقطة'
    elif pct <= GOOD:
        label = 'أقل من السوق'
    elif pct >= HIGH:
        label = 'أعلى من السوق'
    else:
        label = 'في حدود السوق'
    return {'pct': round(pct, 1), 'label': label, 'ppsf': round(ppsf, 1),
            'median_ppsf': round(median, 1), 'sample': row.get('sample_size'),
            'area': row.get('area_name'), 'sampled_at': row.get('sampled_at')}


def line(result: dict | None) -> str:
    """سطر جاهز للبوت — فاضي لو مفيش مرجع."""
    if not result:
        return ''
    direction = 'أقل' if result['pct'] < 0 else 'أعلى'
    return (f"مقارنة بالسوق: {result['label']} — السعر للقدم {result['ppsf']:,.0f} درهم، "
            f"و{direction} من وسيط {result['area']} ({result['median_ppsf']:,.0f}) "
            f"بـ{abs(result['pct']):.0f}٪ (عينة {result['sample']} إعلان). "
            f"**دي أسعار معروضة مش أسعار تعاقد — قولها كده ومتوعدش بإن ده أرخص من السوق الحقيقي.**")
