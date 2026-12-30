"""Shared price and availability rules for selectors, quotations and old public links."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import logging

logger = logging.getLogger(__name__)
DUBAI = timezone(timedelta(hours=4))
SOURCES = frozenset({'propertyfinder', 'inventory', 'project', 'reelly'})
DATE_KINDS = frozenset({'source', 'recorded', 'captured'})


def expired(offer):
    if offer.get('status') == 'expired':
        return True
    until = offer.get('valid_until')
    if not until:
        return False
    try:
        return date.fromisoformat(str(until)) < datetime.now(DUBAI).date()
    except ValueError:
        logger.warning('Treating an invalid offer deadline as expired')
        return True


def amount(value):
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        logger.debug('Inventory amount is not numeric')
        return None
    return result if result.is_finite() else None


def _stamp(value):
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(timezone.utc).isoformat() if stamp <= datetime.now(timezone.utc) else None
    except (OverflowError, ValueError):
        logger.debug('Unusable inventory date, falling back to the saved quote date')
        return None


def evidence(row, project=False):
    """Use provider timestamps when present. Never invent a historical price change."""
    features = row.get('features')
    pf = isinstance(features, dict) and features.get('source') == 'propertyfinder' and features.get('pf_id')
    if project:
        source = 'reelly' if row.get('source') in ('reelly_chrome', 'reelly_clients_v2') else 'project'
    else:
        source = 'propertyfinder' if pf else 'inventory'
    for kind, value in (('source', row.get('source_updated_at')),
                        ('recorded', row.get('price_recorded_at')),
                        ('captured', row.get('source_synced_at'))):
        if stamp := _stamp(value):
            return {'price_source': source, 'price_date_kind': kind, 'price_as_of': stamp}
    return {'price_source': source, 'price_date_kind': 'captured',
            'price_as_of': datetime.now(timezone.utc).isoformat()}


def quote_evidence(snapshot, project, created_at):
    """Legacy quotes know when they were saved, never backfill from today's live price."""
    source = snapshot.get('price_source')
    if not isinstance(source, str) or source not in SOURCES:
        source = 'project' if project else 'inventory'
    stamp = _stamp(snapshot.get('price_as_of'))
    kind = snapshot.get('price_date_kind')
    if not stamp or not isinstance(kind, str) or kind not in DATE_KINDS:
        stamp, kind = _stamp(created_at), 'captured'
    return {'price_source': source, 'price_date_kind': kind, 'price_as_of': stamp}


def availability(row, project=False, snapshot=None):
    """Only positive, verified prices can be quoted. IDs come from live FKs, never JSON."""
    if not row:
        return 'unverified'
    if row.get('status') != ('active' if project else 'available'):
        return 'unavailable' if row.get('status') else 'unverified'
    if project:
        sale = row.get('source_sale_status')
        if sale and sale not in ('on_sale', 'start_of_sales'):
            return 'unavailable'
        total = amount(row.get('total_units') or 0)
        sold = amount(row.get('sold_units') or 0)
        if total is None or sold is None or min(total, sold) < 0:
            return 'unverified'
        if total and sold >= total:
            return 'unavailable'
        if not sale and (row.get('source') or not total):
            return 'unverified'
    key = 'price_from' if project else 'price'
    price = amount(row.get(key))
    if price is None or price <= 0:
        return 'unverified'
    if snapshot is not None:
        if not snapshot or (snapshot.get('id') and snapshot['id'] != row['id']):
            return 'unverified'
        if (price != amount(snapshot.get(key))
                or (row.get('currency') or 'AED') != (snapshot.get('currency') or 'AED')):
            return 'price_changed'
        if any(snapshot.get(k) and snapshot[k] != row.get(k)
               for k in ('reference_number', 'project_id', 'listing_type')):
            return 'unverified'
    return 'available'
