"""Bounded, read-only assistant adapters. No model, discovery, writes, or catalogue counts."""
from .assistant_contract_r136 import ContractDenied, validate_tool

MAX_RESULTS=10


def _fresh_user(user,authority,feature):
    from accounts.remote_enforcement_m11_r36 import permits_feature_content
    if not getattr(user,'is_authenticated',False) or str(user.pk)!=authority.account:
        raise ContractDenied('Account changed')
    current=user.__class__.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not current or not permits_feature_content(current,feature):
        raise ContractDenied('Feature unavailable')
    return current


def read_career(name,args,authority,current,*,user):
    spec=validate_tool(name,args,authority,current)
    if name not in ('career.gigs.read','career.opportunities.read','career.opportunities.match') or spec.confirms:
        raise ContractDenied('Unsupported career read')
    user=_fresh_user(user,current,spec.feature)
    if name=='career.opportunities.match':
        from .ecosystem055n import recommendation_rows
        try: result=recommendation_rows(user)
        except PermissionError as exc:raise ContractDenied('Plus required') from exc
        _fresh_user(user,current,spec.feature)
        return {'kind':'career_results','feature':spec.feature,'results':result['results'][:MAX_RESULTS],'generated':False,'notice':result['notice']}
    from django.utils import timezone
    now=timezone.now();query=' '.join(args['query'].split())
    if not query:raise ContractDenied('Invalid search')
    if name=='career.opportunities.read':
        from .career_pipeline_m04 import catalogue_filters
        from .career_visibility056 import visible
        from .views import opportunity_payload
        query,_=catalogue_filters(query,'')
        rows=[opportunity_payload(o,now) for o in visible(now,user=user).filter(title__icontains=query).select_related('assessment__source').order_by('-pk')[:MAX_RESULTS]]
    else:
        from types import SimpleNamespace
        from campus_gigs.views import catalogue
        response=catalogue(SimpleNamespace(user=user,query_params={'section':'recommended','q':query}),assistant_limit=MAX_RESULTS)
        if response.status_code!=200:raise ContractDenied('Career search unavailable or invalid; review search preferences')
        fields=('id','title','employer','arrangement','nigeria_eligibility_status','payment_status','compensation','deadline','application_url','source','last_verified','location_notice','experience_notice','payment_disclaimer','recommendation_reasons','match_checks','matched_skills','unconfirmed_required_skills')
        rows=[{k:v for k,v in row.items() if k in fields} for row in response.data['results'][:MAX_RESULTS]]
    # Recheck current entitlement before releasing data. No stale Free answer.
    _fresh_user(user,current,spec.feature)
    return {'kind':'career_results','feature':spec.feature,'results':rows,'generated':False,'notice':response.data.get('refresh_notice') if name=='career.gigs.read' else 'Check current official requirements. Individual eligibility is not guaranteed.'}
