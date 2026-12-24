"""Read-only Campus Life projection; no paid placement or career catalogue in assistant reads."""
from .remote_enforcement_m11_r36 import permits_feature_content
from cwic.assistant_contract_r136 import ContractDenied, validate_tool

MAX_ASSISTANT_ROWS=10


def permitted(user):
    from .remote_enforcement_m11_r36 import fresh_content_state
    return fresh_content_state(user,'connect') is not None


def notices(user,limit=40):
    from cwic.academic_scope052 import user_audience
    return list(user_audience(user).order_by('-pk').values('pk','title','body','expires_at')[:limit])


def catalogue(user,section,limit=40):
    if not permitted(user):raise PermissionError('Campus Life unavailable')
    if type(limit) is not int or not 1<=limit<=40:raise ValueError('Invalid limit')
    if section=='notices':result={'notices':notices(user,limit)}
    elif section=='events':result={'guidance':'Open Campus Life → Events to request optional reviewed event information. No automatic sponsored content.'}
    elif section=='deals':
        from .commercial_availability_m27c import enabled
        if not enabled('student_deals'):raise PermissionError('Student Deals unavailable')
        from .merchant_directory_r69 import directory
        from .group_d_r70 import offers
        result={'merchants':directory(user,limit=limit),'offers':offers(user,limit=limit)}
    else:raise ValueError('Unknown Campus Life section')
    fresh=user.__class__.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not fresh or not permitted(fresh):raise PermissionError('Campus Life unavailable')
    return result


def assistant_read(name,args,authority,current,*,user):
    validate_tool(name,args,authority,current)
    if name!='campus.life.read' or not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:raise ContractDenied('Account changed')
    fresh=user.__class__.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not fresh:raise ContractDenied('Account unavailable')
    try:
        rows=catalogue(fresh,args['section'],min(args['limit'],MAX_ASSISTANT_ROWS))
    except (PermissionError,ValueError) as exc:raise ContractDenied('Campus Life unavailable') from exc
    return {'kind':'campus_life_results','feature':'connect','results':rows,'generated':False,'notice':'Confirm offers and notices with the relevant merchant or institution.'}
