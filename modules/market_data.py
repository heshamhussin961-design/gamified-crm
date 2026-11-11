"""Market data reads are scoped to the authenticated company and real-estate roles."""
import logging
from flask import Blueprint, request
import core
import market_data

bp = Blueprint('market_data',__name__)
ROLES = ['owner','admin','manager','sales_agent','telesales']


def organization():
    org = core.get_tenant() or core._org_for_user(request.user_id)
    if not org: raise PermissionError('Company is required')
    return str(org)


@bp.route('/api/market-data/status',methods=['GET'])
@core.check_role(ROLES)
def market_status():
    try:
        org=organization();result=market_data.status(org)
        result['refresh']=core.get_setting('market_refresh_schedule:'+org,None,fresh=True)
        result['last_refresh']=core.get_setting('market_refresh_last_run:'+org,None,fresh=True)
        result['server_refresh']=core.get_setting('source_refresh_server:'+org,None,fresh=True)
        return core.success_response(market_data.json_safe(result))
    except Exception:
        logging.getLogger(__name__).exception('Market status unavailable')
        return core.error_response('تعذر قراءة بيانات السوق',503)


@bp.route('/api/market-data/sales',methods=['GET'])
@core.check_role(ROLES)
def market_sales():
    try: return core.success_response(market_data.json_safe(market_data.search(organization(),request.args)))
    except (ValueError,TypeError): return core.error_response('قيم البحث غير صالحة',400)
    except Exception:
        logging.getLogger(__name__).exception('Market sales unavailable')
        return core.error_response('تعذر قراءة بيانات السوق',503)


@bp.route('/api/market-data/choices',methods=['GET'])
@core.check_role(ROLES)
def market_choices():
    try: return core.success_response(market_data.choices(organization()))
    except Exception:
        logging.getLogger(__name__).exception('Market choices unavailable')
        return core.error_response('تعذر قراءة بيانات السوق',503)
