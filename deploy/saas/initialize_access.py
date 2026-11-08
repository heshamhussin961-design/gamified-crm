"""Opt a fresh dedicated installation into an explicit license; never replace one."""
from datetime import datetime,timedelta
import json
import os
import sys
from company_workflow_store import connection


def initialize(body):
    mode=body['mode']
    if mode not in ('owned','rental','evaluation'):raise ValueError('Invalid license mode')
    org=os.environ['DEFAULT_ORG_ID']
    until=datetime.fromisoformat(body['created_at'])+timedelta(days=1) if mode=='evaluation' else None
    with connection() as c,c.cursor() as q:
        q.execute('SELECT id FROM organizations LIMIT 2')
        if [str(r[0]) for r in q.fetchall()]!=[org]:raise ValueError('Dedicated company identity mismatch')
        q.execute('SELECT mode FROM crm_installation_access WHERE organization_id=%s',(org,))
        current=q.fetchone()
        if current:
            if current[0]!=mode:raise ValueError('Existing license is never overwritten during setup')
        else:
            q.execute('INSERT INTO crm_installation_access(organization_id,mode,evaluation_until) VALUES(%s,%s,%s)',(org,mode,until))
    print(json.dumps({'license_mode':mode,'automatic_charge':False}))


if __name__=='__main__':initialize(json.load(sys.stdin))
