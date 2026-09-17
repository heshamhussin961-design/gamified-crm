"""
فتح صفحة إعلان على Property Finder **من السيرفر** عبر بروكسي منزلي.

⚠️ **ليه البروكسي:** Property Finder بيرد 403 على عناوين الداتا سنتر
(اتجرّب من السيرفر، وحتى مع انتحال بصمة متصفح). البروكسي المنزلي
(`PF_PROXY_URL` في `.env`) بيخلّي الطلب يخرج من خط إنترنت عادي.

⚠️ **ده للينكات اللي بره إعلاناتنا بس.** إعلانات الشركة نفسها متزامنة
في `listings` وبتتقرا من القاعدة — أسرع وأضمن ومابتستهلكش باقة
البروكسي. `pf_link.resolve` بيجرّب القاعدة الأول دايماً.

⚠️ **مفيش بروكسي = مفيش فتح.** الدالة بترجّع None بهدوء، والبوت بيكمّل
باللي قدره يفهمه من اللينك نفسه — **من غير ما يخترع سعر**.
"""
import gzip
import json
import logging
import os
import re
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
TIMEOUT = float(os.getenv('PF_FETCH_TIMEOUT', '25'))
_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def proxy_url() -> str:
    return (os.getenv('PF_PROXY_URL') or '').strip()


def is_enabled() -> bool:
    return bool(proxy_url())


def _open(url: str) -> str | None:
    px = proxy_url()
    if not px:
        return None
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({'http': px, 'https': px}))
    req = urllib.request.Request(url, headers={
        'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml',
        'Accept-Language': 'en-US,en;q=0.9'})
    try:
        raw = opener.open(req, timeout=TIMEOUT).read()
    except urllib.error.HTTPError as e:
        logger.warning('Property Finder رد %s على %s', e.code, url)
        return None
    except Exception:
        logger.warning('فتح %s عبر البروكسي فشل', url, exc_info=True)
        return None
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    return raw.decode('utf-8', 'ignore')


def _pick(data: dict) -> dict | None:
    """صفحة الإعلان بتحط البيانات في مفاتيح مختلفة حسب النسخة."""
    pp = (data.get('props') or {}).get('pageProps') or {}
    for path in (('propertyResult', 'property'), ('property',), ('listing', 'property')):
        node = pp
        for key in path:
            node = (node or {}).get(key) if isinstance(node, dict) else None
        if isinstance(node, dict) and node.get('id'):
            return node
    return None


def fetch_listing(url: str) -> dict | None:
    """
    بيرجّع صف على شكل `listings` (عشان نفس الكود يوصفه ويقارنه بالسوق)،
    أو None لو مفيش بروكسي/الصفحة مااتفتحتش.
    """
    html = _open(url)
    if not html:
        return None
    m = _NEXT.search(html)
    if not m:
        logger.warning('صفحة Property Finder من غير __NEXT_DATA__ — %s', url)
        return None
    try:
        p = _pick(json.loads(m.group(1)))
    except ValueError:
        logger.warning('JSON مكسور في صفحة %s', url, exc_info=True)
        return None
    if not p:
        return None
    loc = p.get('location') or {}
    path = (loc.get('path') or '').split('.')
    price = p.get('price') or {}
    size = p.get('size') or {}
    beds = str(p.get('bedrooms') or '').lower()
    name = (loc.get('path_name') or '').split(',')
    return {
        'title': p.get('title') or '',
        'property_type': (p.get('property_type') or 'apartment').lower(),
        'listing_type': 'rent' if price.get('period') in ('yearly', 'monthly', 'weekly', 'daily')
                        else 'sale',
        'price': None if price.get('is_hidden') else price.get('value'),
        'currency': price.get('currency') or 'AED',
        'area_sqft': size.get('value') if (size.get('unit') or 'sqft') == 'sqft' else None,
        'bedrooms': 0 if beds == 'studio' else (int(beds) if beds.isdigit() else None),
        'bathrooms': p.get('bathrooms_value') or p.get('bathrooms'),
        'location': loc.get('full_name'),
        'district': (name[1].strip() if len(name) > 1 else loc.get('name')),
        'building_name': loc.get('name'),
        'status': 'available' if p.get('is_available', True) else 'off_market',
        'furnished': (p.get('furnished') or '').lower(),
        'reference_number': p.get('reference'),
        'permit_number': p.get('rera'),
        # ⚠️ **مش إعلاننا** — اللي بيستخدم الصف ده لازم يقول كده للعميل.
        'features': {
            'pf_id': str(p.get('id')),
            'pf_url': p.get('share_url') or url,
            'pf_area_id': int(path[1]) if len(path) > 1 and path[1].isdigit() else None,
            'price_period': price.get('period'),
            'source': 'propertyfinder_live',
            'broker': (p.get('broker') or {}).get('name'),
        },
    }
