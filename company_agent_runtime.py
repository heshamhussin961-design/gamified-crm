"""OpenAI-only company runtime and atomic, bounded estimated-usage accounting."""
import os
from datetime import datetime,timedelta,timezone
from flask import has_request_context, request
import core

def dubai_day():
    return (datetime.now(timezone.utc)+timedelta(hours=4)).strftime('%Y%m%d')

def _today_key(day=None):
    return 'company_agents_spend_'+(day or dubai_day())

def spend_policy_key(org):
    return 'company_agents_spend_policy_' + str(org)

def unlimited_spend():
    org = core.get_tenant()
    if not org and has_request_context():
        actor = getattr(request, 'user_id', None)
        if actor:
            org = core._org_for_user(actor)
    return bool(org and core.get_setting(spend_policy_key(org), fresh=True) == 'unlimited')

def daily_cap():
    if unlimited_spend():
        return None
    value=core.get_setting('company_agents_daily_usd',fresh=True)
    return max(0,min(50,float(value if value is not None else os.getenv('COMPANY_AGENTS_DAILY_USD','1'))))

def spent_today(day=None,fresh=True):
    return float(core.get_setting(_today_key(day),0,fresh=fresh) or 0)

def budget_ok():
    from rental_access import enforced,status
    if enforced() and not status(core.get_tenant() or os.getenv('DEFAULT_ORG_ID'))['active']:
        return False
    cap = daily_cap()
    return cap is None or spent_today() < cap

def _add_spend(amount):
    core.update_setting(_today_key(),lambda old:round(float(old or 0)+float(amount),6),default=0)

def add_usage(agent,usd=0,tin=0,tout=0,images=0,model=None,cache_read=0):
    def update(old):
        row=old.setdefault(agent,{'cost_usd':0,'input_tokens':0,'output_tokens':0,'images':0,'cached_tokens':0})
        for key,value in [('cost_usd',usd),('input_tokens',tin),('output_tokens',tout),('images',images),('cached_tokens',cache_read)]:
            row[key]=round(float(row.get(key,0))+float(value),6)
        row['model']=model
        return old
    core.update_setting('company_agents_usage_'+dubai_day(),update,default={})

def run(*args,**kwargs):
    from openai_company_agents import run as invoke
    return invoke(*args,**kwargs)

def session_files(*args,**kwargs):
    from openai_company_agents import session_files as retrieve
    return retrieve(*args,**kwargs)

def last_run_meta():
    from openai_company_agents import last_run_meta as read
    return read()
