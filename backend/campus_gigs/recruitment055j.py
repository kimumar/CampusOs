"""Pure bounded recruitment telemetry and fair lead expansion planning."""
from collections import Counter
from datetime import datetime,timezone
from urllib.parse import urlsplit,urlunsplit

REVIEW_STATES={'published','pending','auto_excluded','discarded045','rejected'}

def source_page_key(url):
    try:
        p=urlsplit(url)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.port or p.fragment or p.query or len(url)>800 or any(ord(c)<33 or ord(c)==127 for c in url) or '\\' in url:return None
        return urlunsplit(('https',p.hostname.lower(),p.path or '/','',''))
    except (TypeError,ValueError):return None

def distinct_pages(rows, limit=12):
    if type(limit) is not int or not 1<=limit<=30:raise ValueError('Invalid lead budget')
    chosen=[];seen=set();hosts=set()
    for row in rows:
        key=source_page_key(row['url'])
        if not key or key in seen:continue
        host=urlsplit(key).hostname
        if host in hosts:continue
        chosen.append((row['id'],key));seen.add(key);hosts.add(host)
        if len(chosen)>=limit:break
    return chosen

def recovery_outcomes(candidates,assessed_ids,states):
    """Per committed candidate attempt, never treat selected IDs as recovered."""
    out={};assessed=set(assessed_ids)
    for pk,reason in candidates:
        c=out.setdefault(reason,Counter());c['selected']+=1
        if pk not in assessed:continue
        c['assessed']+=1
        state=states.get(pk)
        bucket={'published':'published','pending':'held','auto_excluded':'excluded','discarded045':'excluded','rejected':'owner_rejected'}.get(state,'unresolved')
        c[bucket]+=1
    return {reason:{k:v for k,v in counts.items()} for reason,counts in out.items()}

def merge_recovery(rows):
    out={}
    for row in rows:
        for reason,counts in row.items():
            current=out.setdefault(reason,Counter())
            for k in ('selected','assessed','published','held','excluded','owner_rejected','unresolved'):
                value=counts.get(k)
                if type(value) is int and value>=0:current[k]+=value
    return {k:dict(v) for k,v in out.items()}

def recovery_priority(reason,base,history):
    # Do not demote unmeasured reasons. Policy-first reasons cannot be displaced.
    rank=base.get(reason,9)
    if rank<=2:return rank
    row=history.get(reason,{})
    n=row.get('assessed',0);published=row.get('published',0)
    if type(n) is not int or type(published) is not int or n<20 or not 0<=published<=n:return rank
    return max(3,rank-1) if published/n>=.25 else rank

def funnel(counts):
    # Each source-cycle's unique IDs can recur across cycles/sources. Not a global distinct funnel.
    keys={'retrieved_rows':'raw','unique_source_ids':'unique_source_candidates','assessed_publish_decisions':'publish','held':'hold','rejected':'reject','committed_publications':'published','primary_publications':'published_primary','experience_publications':'published_experience','new_records':'new_records055j','reactivated_records':'reactivated055j','reverified_records':'reverified055j','duplicate_events':'duplicate','expired_records':'expired','stale_records':'stale_verified','budget_deferred':'deferred_budget','link_unverified':'link_unverified'}
    return {label:counts.get(key) if type(counts.get(key)) is int and counts[key]>=0 else None for label,key in keys.items()}

def progress_state(status,started,last_progress,finished,now,*,stale_seconds=1200):
    if finished:return {'state':status,'age_seconds':None}
    if status!='running':return {'state':status,'age_seconds':None}
    point=last_progress or started
    if not point:return {'state':'unmeasured','age_seconds':None}
    age=max(0,int((now-point).total_seconds()))
    return {'state':'progress_stale' if age>stale_seconds else 'progress_recent','age_seconds':age}
