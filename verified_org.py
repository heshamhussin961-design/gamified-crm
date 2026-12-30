"""Optional strict tenant binding for an already authenticated identity."""
import logging
from uuid import UUID

import db_client

log = logging.getLogger(__name__)


def bind_member(user_id, user, *, configured_org=None):
    """Confirm provider-managed membership under the database policy on every request.

    configured_org is reserved for the server's fixed sales identity. Neither
    organization nor identity is read from request inputs or user_metadata.
    """
    import core

    core.clear_tenant()
    metadata = user.get('app_metadata') if isinstance(user, dict) else getattr(user, 'app_metadata', None)
    claim = metadata.get('organization_id') if isinstance(metadata, dict) else None
    try:
        org = str(UUID(str(configured_org or claim)))
        if configured_org and claim and str(UUID(str(claim))) != org:
            return None
    except (TypeError, ValueError):
        log.debug('Access denied because the organization identifier is missing or malformed')
        return None

    confirmed = False
    try:
        db_client.db.set_org(org)
        rows = (db_client.db.table('employees').select('id,organization_id,is_active,is_locked')
                .eq('id', user_id).eq('organization_id', org).limit(1).execute().data)
        if not rows or str(rows[0].get('id')) != str(user_id) or str(rows[0].get('organization_id')) != org:
            return None
        if rows[0].get('is_active') is not True or rows[0].get('is_locked') is not False:
            return None
        core.set_tenant(org)
        confirmed = True
        return org
    except Exception:
        log.error('Workspace membership verification unavailable')
        return None
    finally:
        if not confirmed:
            core.clear_tenant()
