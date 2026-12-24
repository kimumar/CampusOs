"""Consistent visibility for all student opportunity surfaces; preserve owner editorial review."""
from datetime import timedelta
from django.db.models import Q,F
from django.utils import timezone
from .models import Opportunity


def visible(now=None, *, user=None):
    now=now or timezone.now()
    from .autonomous_opportunities056 import policies
    from .opportunity_bootstrap056aa import MARKER, REVIEWED, fresh_records
    try:digests=[p['digest'] for p in policies(now) if p['domain']=='opportunities']
    except (ValueError,TypeError,KeyError):digests=[]
    # Exact bundled editorial records have a fixed review window. Do not extend it
    # by changing a timestamp. Independent requalification can supersede it.
    from datetime import datetime
    editorial=Q(pk__in=[])
    for title,url,deadline,funding,note,label in fresh_records(now):
        editorial |= Q(title=title,source_url=url,deadline=datetime.fromisoformat(deadline),evidence=MARKER+note,verified_at__gte=REVIEWED,assessment__isnull=True)
    manual=Q(assessment__isnull=True,verified_at__gte=now-timedelta(days=7))&~Q(evidence__startswith=MARKER)&~Q(evidence='')
    assessed=Q(assessment__status='confirmed',assessment__source__approved=True,assessment__source__owner_blocked=False,assessment__checked_at__gte=now-timedelta(days=7),assessment__checked_at__lte=now)&(Q(deadline__isnull=False)|Q(assessment__checked_at__gte=now-timedelta(days=2)))
    assessed &= (Q(assessment__source__auto_managed=False)|Q(assessment__source__auto_managed=True,assessment__source__permission_expires__gt=now,assessment__source__permission_digest__in=digests,assessment__verified_permission_digest=F('assessment__source__permission_digest')))
    from .career_pipeline_m04 import CONFIGURED_FEED_ORIGIN,current_configured_feeds
    configured=~Q(assessment__source__lead_origin=CONFIGURED_FEED_ORIGIN)
    for url,hosts in current_configured_feeds().items():
        configured |= Q(assessment__source__lead_origin=CONFIGURED_FEED_ORIGIN,assessment__source__feed_url=url,assessment__source__allowed_hosts=hosts)
    assessed &= configured
    qs=Opportunity.objects.filter(published=True,owner_blocked_r137=False,verified_at__lte=now,source_url__startswith='https://').filter(Q(deadline__isnull=True)|Q(deadline__gt=now)).filter(manual|editorial|assessed)
    if user is not None:
        from .institution_targeting_r174 import matches_selection
        qs=matches_selection(qs,user)
    return qs


def funding_data(item,now):
    from .opportunity_bootstrap056aa import editorial_data
    evidence=getattr(item,'assessment',None)
    editorial=editorial_data(item,now) if not evidence else None
    if editorial:return editorial
    from .autonomous_opportunities056 import current
    if not evidence or evidence.status!='confirmed' or not current(evidence.source,item.source_url,now) or (evidence.source.auto_managed and evidence.verified_permission_digest!=evidence.source.permission_digest) or not now-timedelta(days=7)<=evidence.checked_at<=now:return {'funding_status':'unknown','funding_excerpt':'','deadline_excerpt':''}
    data={'funding_status':evidence.funding_status,'funding_excerpt':evidence.funding_excerpt,'deadline_excerpt':evidence.deadline_excerpt}
    if evidence.source.auto_managed:
        from .autonomous_opportunities056 import policy_for
        p=policy_for(evidence.source.feed_url,now=now)
        if p and p.get('exact_url_r82'):
            data.update(funding_excerpt='',deadline_excerpt='',source_attribution=p['host']+' · '+p['license_url_r82']+' · factual metadata extracted; no endorsement.')
            return data
    if evidence.source.auto_managed and evidence.source.allowed_hosts==['erc.europa.eu']:
        data['source_attribution']='European Research Council / EU · CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Extracted metadata and selected evidence, not endorsement.'
    return data
