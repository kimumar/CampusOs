"""Aggregate event projections, not billing events or inferred causality."""
from collections import Counter
from django.db.models import Count
from cwic.models import DomainEvent
HOUSE_VIEW='campuswalk.internal_plus_viewed_m27c'
HOUSE_CLICK='campuswalk.internal_plus_clicked_m27c'
LIMIT=10000
MIN_COHORT=5

def campaign_metrics(cid):
    from .campaign_delivery_r65 import SERVED,VIEWED,CLICK
    q=DomainEvent.objects.filter(kind=SERVED,payload__campaign=cid)
    count=q.count()
    result={'served_count':count,'viewed_count':DomainEvent.objects.filter(kind=VIEWED,payload__campaign=cid).count(),'click_count':DomainEvent.objects.filter(kind=CLICK,payload__campaign=cid).count(),'reach_measured':None,'reach_complete':False,'placement_counts':[], 'institution_counts':[]}
    result['cta_counts']=[{'field':x['payload__field'],'count':x['n']} for x in DomainEvent.objects.filter(kind='business.campaign_cta_r174',payload__campaign=cid).values('payload__field').annotate(n=Count('pk')).order_by('payload__field')]
    # No stable identity is available for historical records. Never extrapolate daily keys.
    result['placement_counts']=[{'placement':x['payload__placement'],'served':x['n']} for x in q.values('payload__placement').annotate(n=Count('pk')).order_by('payload__placement')]
    if count>LIMIT:return result
    keys=set();missing=False;campuses={};campus_counts=Counter()
    for p in q.values_list('payload',flat=True).iterator(chunk_size=500):
        key=p.get('reach_key')
        if not key:missing=True;continue
        keys.add(key)
        inst=p.get('selected_institution')
        if inst is not None:
            campuses.setdefault(inst,set()).add(key);campus_counts[inst]+=1
    result.update(reach_measured=len(keys),reach_complete=not missing)
    # Small institution cohorts suppressed; self-selected preference, not verified membership.
    result['institution_counts']=[{'institution':i,'served':campus_counts[i],'reach':len(v)} for i,v in sorted(campuses.items()) if len(v)>=MIN_COHORT]
    return result

def internal_metrics(*, read_only=False):
    from .campaign_delivery_r65 import INTERNAL_SERVED
    from .conversion_analytics_r174 import associations,retention
    a=associations(read_only=read_only)
    return {'served':DomainEvent.objects.filter(kind=INTERNAL_SERVED).count(),'viewed':DomainEvent.objects.filter(kind=HOUSE_VIEW).count(),'clicked':DomainEvent.objects.filter(kind=HOUSE_CLICK).count(),'conversion_association':a,'retention':retention(read_only=read_only),'conversion_reason':'Verified introductory settlement associations within 30 days; last touch, not causal. Internal engagement retained for up to 90 days.'}
