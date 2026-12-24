"""Typed, local-only evidence guidance. No server access to private study history."""
from .assistant_contract_r136 import ContractDenied, validate_tool


def read(name,args,authority,current,*,user):
    validate_tool(name,args,authority,current)
    if name not in ('forecast.activity.read','forecast.retention.read') or not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:
        raise ContractDenied('Account or tool changed')
    from accounts.revision_web_r146 import forecast_policy
    from django.urls import reverse
    try:
        _, policy=forecast_policy(user)
    except PermissionError:
        raise ContractDenied('Forecast unavailable') from None
    if not policy['preview_allowed']:
        raise ContractDenied('Forecast preview unavailable')
    return {'kind':'local_forecast_preview','generated':False,'local_only':True,
            'section':name.split('.')[1], 'history_days':policy['history_days'],
            'unlimited':policy['unlimited'],
            'url':reverse('cw_student_revision_section_r146',kwargs={'section':'mastery'}),
            'upgrade_url':None if policy['unlimited'] else reverse('cw_billing'),
            'notice':'Evaluate your recorded evidence on this device. No prediction is available to the server; insufficient evidence must withhold an estimate.'}


def enrolled_goals(name,args,authority,current,*,user):
    """Explicitly requested own enrollment metadata, not activity/profile history."""
    validate_tool(name,args,authority,current)
    if name!='forecast.activity.read' or not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:
        raise ContractDenied('Account or tool changed')
    from accounts.academic_workspace_r141 import fresh_user
    from accounts.models import GrowthEnrollmentM03
    from accounts.growth_rules_m03 import SPECS
    from accounts.growth_server_m03 import day
    from django.utils import timezone
    try:
        owner=fresh_user(user,'challenges');today=day(timezone.now())
        # Query only current enrolled goals; do not collect activity or campaign history.
        rows=list(GrowthEnrollmentM03.objects.filter(user=owner,start_day__lte=today,end_day__gte=today,kind__in=tuple(SPECS)).order_by('kind','-start_day','-pk').values('kind','start_day','end_day')[:20])
        fresh_user(owner,'challenges');fresh_user(owner,'academic_report')
    except PermissionError:raise ContractDenied('Study goals unavailable') from None
    labels={'consistency':'Consistency','comeback':'Comeback','hours':'Study hours'};seen=set();lines=[]
    for r in rows:
        kind=r['kind']
        if kind in seen:continue
        seen.add(kind);_,target,unit=SPECS[kind]
        lines.append(f"{labels[kind]}: target {target} {unit}, {r['start_day']} to {r['end_day']} (enrolled goal, not achievement).")
    return {'kind':'local_goal_summary','generated':False,'text':'\n'.join(lines) if lines else 'No current enrolled study challenges are recorded.','notice':'Saved device study-time preferences are separate; no official result or predicted achievement is implied.'}
