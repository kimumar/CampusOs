"""Deterministic policy and evidence rules. No model, identity or transcript access."""
from datetime import timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo

CAP=500000
CATEGORIES=('payment','privacy','bug','ai_response','general')
DEFAULT={'automated_help':True,'optional_generation':False,'daily_optional_seconds':0,'owner_optional_generation':False,'owner_daily_optional_seconds':0,'attachment_bytes':1048576,'retention_days':30,'reminder_hours':48,'auto_resolve_informational':False,'defect_min_accounts':5,'defect_window_days':7,'defect_cooldown_hours':24,'priority_categories':['privacy','payment'],'templates':{'general':'Describe the issue. You can request human assistance.','payment':'Do not pay again until the recorded transaction has been reviewed.'}}

def validate(p):
    if type(p) is not dict or set(p)!=set(DEFAULT):raise ValueError('Complete support policy required')
    for k in ('automated_help','optional_generation','owner_optional_generation','auto_resolve_informational'):
        if type(p[k]) is not bool:raise ValueError('Explicit boolean required')
    if p['optional_generation'] or p['owner_optional_generation'] or p['auto_resolve_informational']:raise ValueError('Support lifecycle and replacement runtime not accepted')
    for k,lo,hi in [('daily_optional_seconds',0,3600),('owner_daily_optional_seconds',0,3600),('attachment_bytes',65536,2097152),('retention_days',7,90),('reminder_hours',24,168),('defect_min_accounts',5,100),('defect_window_days',1,30),('defect_cooldown_hours',24,168)]:
        if type(p[k]) is not int or not lo<=p[k]<=hi:raise ValueError('Invalid '+k)
    if type(p['priority_categories']) is not list or any(type(x) is not str for x in p['priority_categories']) or not {'payment','privacy'}<=set(p['priority_categories']) or not set(p['priority_categories'])<=set(CATEGORIES) or len(p['priority_categories'])!=len(set(p['priority_categories'])):raise ValueError('Protected escalation required')
    if type(p['templates']) is not dict or not set(p['templates'])<=set(CATEGORIES):raise ValueError('Unknown template category')
    for v in p['templates'].values():
        if type(v) is not str or not 1<=len(v.strip())<=500 or any(ord(c)<32 for c in v) or '<' in v or '>' in v:raise ValueError('Plain bounded support text required')
    return {**p,'priority_categories':list(p['priority_categories']),'templates':dict(p['templates'])}

def budget_status(b,warning,critical):
    if type(warning) is not int or type(critical) is not int or not 1<=warning<critical<=99:raise ValueError('Invalid warning thresholds')
    projected=b.get('projected_kobo');exposure=b.get('exposure_kobo')
    if any(type(x) is not int or x<0 for x in (projected,exposure)) or b.get('admission_allowed') is not True:
        return 'ceiling' if any(type(x) is int and x>=CAP for x in (projected,exposure)) else 'unavailable_or_blocked'
    total=max(projected,exposure)
    return 'ceiling' if total>=CAP else 'critical' if total*100>=CAP*critical else 'warning' if total*100>=CAP*warning else 'within'

def optional_plan(*,accepted,enabled,budget,resource_ok,measured,master,free_used,queue,busy,paid_quiet,amount,free,limit,used,verified_released=0):
    # This is a conservative eligibility preview, never a transport grant.
    if not all(x is True for x in (accepted,enabled,resource_ok,paid_quiet)) or budget!='within' or busy is not False:return False
    if any(type(x) is not int or x<0 for x in (measured,master,free_used,queue,amount,limit,used,verified_released)) or not 1<=measured<=86400 or not 1<=amount<=120 or type(free) is not bool:return False
    # Protect all unused student/discovery reservations. Only capacity explicitly
    # released by the existing allocator can ever become spare.
    return bool(not queue and master+amount<=measured and free_used<=measured//10 and (not free or free_used+amount<=measured//10) and used+amount<=limit and amount<=verified_released<=measured-master)

def period_keys(now):
    if now.utcoffset() is None:raise ValueError('Aware time required')
    day=now.astimezone(ZoneInfo('Africa/Lagos')).date();week=day-timedelta(days=day.weekday())
    return {'daily':day.isoformat(),'weekly':week.isoformat(),'monthly':day.replace(day=1).isoformat()}

def fingerprint(kind,category):
    if kind not in ('support','worker','finance','security','budget') or type(category) is not str or len(category)>80:raise ValueError('Unknown signal')
    return sha256(('r179:'+kind+':'+category).encode()).hexdigest()[:24]

def signals(rows,policy,now,previous):
    p=validate(policy);out=[]
    for row in rows:
        cat=row.get('category');count=row.get('accounts');tickets=row.get('tickets')
        if cat not in CATEGORIES or type(count) is not int or type(tickets) is not int or not p['defect_min_accounts']<=count<=tickets:continue
        key=fingerprint('support',cat)
        if any(x['fingerprint']==key for x in out):continue
        prior=previous.get(key)
        emit=not isinstance(prior,str)
        if not emit:
            from datetime import datetime
            try:emit=now-datetime.fromisoformat(prior)>=timedelta(hours=p['defect_cooldown_hours'])
            except (ValueError,TypeError):emit=False
        out.append({'fingerprint':key,'category':cat,'tickets':tickets,'distinct_accounts':count,'severity':'high' if cat in p['priority_categories'] else 'review','basis':'Repeated category, not confirmed common root cause','new_alert':emit,'last_alert_at':now.isoformat() if emit else prior})
    return out


def operational_signals(observation,policy,now,previous):
    """Fixed evidence classes, no raw log text or automatic actions."""
    p=validate(policy);candidates=[]
    for kind,key in [('worker','worker_failure_records'),('security','open_high_security_signals')]:
        n=observation.get(key)
        if type(n) is int and n>0:candidates.append((kind,key,n))
    finance=observation.get('finance_exceptions') or {}
    for key in ('invalid_journal_entries','payments_with_excess_recorded_reversals','bank_lines_with_conflicting_match_routes','missing_receipt_journal','reversal_conflicting_allocation'):
        n=finance.get(key)
        if type(n) is int and n>0:candidates.append(('finance',key,n))
    resource=observation.get('resource') or {};state=resource.get('budget_state')
    if state in ('warning','critical','ceiling','unavailable_or_blocked'):candidates.append(('budget',state,None))
    if resource.get('resource_state')=='pressure or unknown resource evidence':candidates.append(('worker','resource_pressure_or_unknown',None))
    from datetime import datetime
    out=[]
    for kind,category,count in candidates:
        key=fingerprint(kind,category);prior=previous.get(key);emit=not isinstance(prior,str)
        if not emit:
            try:emit=now-datetime.fromisoformat(prior)>=timedelta(hours=p['defect_cooldown_hours'])
            except (ValueError,TypeError):emit=False
        out.append({'fingerprint':key,'kind':kind,'category':category,'count':count,'new_alert':emit,'last_alert_at':now.isoformat() if emit else prior,'basis':'Recorded or unavailable evidence; review required, not a diagnosis'})
    return out
