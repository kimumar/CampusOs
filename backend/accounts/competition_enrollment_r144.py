"""Shared enrollment view; no assessment questions, score or private roster transport."""
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from . import group_d_r70 as d, campaigns_r64 as svc, championship_r101 as championship
from .competition_enrollment_rules_r144 import enrollment_open, page, revision, own_status
from .campaign_views_r64 import ERRORS
from .academic_workspace_r141 import fresh_user


def current_user(user):
    return fresh_user(user,'connect')


def funding_current(c,r):
    from .championship_prizes_r100 import configured_cap
    return d.funding(c)>=configured_cap(r.payload)


def options(c,r,m,timed,uid,entry,now,funded,final):
    """Same constraints used by mobile, browser and locked enrollment writer."""
    cid=c.payload['identity'];mode=r.payload['mode'];size=timed.payload['policy']['team_size'] if timed else 0
    qualification=bool(timed and timed.payload.get('qualification'))
    qualified=championship.qualifies(timed,uid,m.unit.university_id)
    rows=list(d.events('entrant',cid).values_list('payload__group',flat=True)[:1001])
    if len(rows)>1000:raise ValueError('Roster exceeds policy bound')
    from collections import Counter
    counts=Counter(rows)
    teams=[]
    if mode=='team':
        for t in d.events('competition_team',cid).order_by('pk')[:1000]:
            key=t.payload['identity']
            if not size or counts[key]<size:teams.append({'id':key,'label':t.payload['label']})
        available=bool(teams)
    elif mode=='department':available=not size or counts[str(m.unit_id)]<size
    elif mode=='university':available=not size or counts[str(m.unit.university_id)]<size
    else:available=True
    from .integrity_r151 import enrollment
    integrity=enrollment(cid)
    return {'integrity':integrity,'qualification_required':qualification,'qualified':qualified,'teams':teams,
            'can_join':enrollment_open(now=now,starts=parse_datetime(c.payload['starts_at']),enabled=d.enabled() and integrity['ready'],accepting=d.accepting(c),funded=funded,final=final,joined=bool(entry),qualified=qualified,count=len(rows),limit=r.payload['limit'],team_available=available)}


def item(user,c):
    cid=c.payload['identity'];r=d.configured(cid);m=d.eligible(user,c);uid=str(user.pk);now=timezone.now()
    start=parse_datetime(c.payload['starts_at']);end=parse_datetime(c.payload['ends_at'])
    entries=list(d.events('entrant',cid).filter(payload__entrant=uid)[:2])
    if len(entries)>1:raise ValueError('Conflicting enrollment history')
    entry=entries[0] if entries else None
    final,held=d.display_final(cid)
    if not entry and not final and not held and (not d.enabled() or not d.accepting(c) or now>=end):return None
    try:funded=funding_current(c,r)
    except ERRORS:funded=False
    if not entry and not final and not held and not funded:return None
    timed=championship.plan(cid)
    from .coding_r149 import plan as coding_plan
    coding=coding_plan(cid)
    # Independently verify the source final before displaying qualification as valid.
    championship.verify_qualification(timed)
    opts=options(c,r,m,timed,uid,entry,now,funded,bool(final or held))
    if coding and uid in coding.payload['policy']['judges']+[coding.payload['policy']['arbiter']]:opts['can_join']=False
    matched=bool(entry and entry.payload['unit']==m.unit_id)
    excluded=bool(entry and d.events('disqualification',cid).filter(payload__entrant=uid).exists())
    state=('cancelled' if final and final.payload.get('cancelled') else 'final' if final else 'integrity_hold' if held else 'disqualified' if excluded else 'membership_changed' if entry and not matched else 'enrolled' if entry else 'enrollment_open' if opts['can_join'] else 'enrollment_closed')
    board=[]
    if final or held:board=(final or held).payload['board']
    elif now>=end and opts['integrity']['protected']:board=d.standings(cid)
    leaderboard=[{k:x[k] for k in ('label','rank','numerator','denominator','members')} for x in board]
    return {'leaderboard':leaderboard,'result_final':bool(final),'integrity_hold':bool(held),'id':cid,'title':c.payload['title'],'kind':r.payload['kind'],'mode':r.payload['mode'],
            'description':c.payload['copy'],'criteria':r.payload['criteria'],'cash_kobo':r.payload['cash'],'noncash':r.payload['noncash'],'position_pools_kobo':r.payload.get('position_pools',[]),'starts_at':start.isoformat(),'ends_at':end.isoformat(),
            'coding_assessment':bool(coding and matched and not excluded),'timed_assessment':bool(timed and matched and not excluded),'joined':bool(entry),'membership_matches':matched,'state':state,'revision':revision(c.pk,r.pk,(timed or coding).pk if (timed or coding) else 0),**opts}


def listing(user,offset=0,limit=10,*,status_only=False):
    page(offset,limit);u=current_user(user)
    candidates=[c for c in svc.rows('campaign',limit=500) if c.payload['terms']['kind']=='challenge']
    result=[];next_offset=None
    # Bound per-request expensive final checks, including sparse pages.
    stop=min(len(candidates),offset+40)
    for i in range(offset,stop):
        try:row=item(u,candidates[i])
        except ERRORS:continue
        if row:result.append(own_status(row) if status_only else row)
        if len(result)>=limit:
            next_offset=i+1 if i+1<len(candidates) else None;break
    else:
        if stop<len(candidates):next_offset=stop
    current_user(u)
    return {'competitions':result,'next_offset':next_offset,'enabled':d.enabled()}
