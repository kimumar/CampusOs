"""Typed status-only assistant. No question, score, private roster or write access."""
from .assistant_contract_r136 import ContractDenied,validate_tool


def read(name,args,authority,current,*,user):
    validate_tool(name,args,authority,current)
    if name!='competition.status.read' or not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:
        raise ContractDenied('Account changed')
    from accounts.competition_enrollment_r144 import listing
    try:data=listing(user,0,args['limit'],status_only=True)
    except PermissionError:raise ContractDenied('Competition access unavailable') from None
    from accounts.competition_enrollment_rules_r144 import own_status
    return {'kind':'competition_status','generated':False,'competitions':[own_status(row) for row in data['competitions']],
            'more_available':data['next_offset'] is not None,'enabled':data['enabled'],
            'text':'Open Sponsored Challenges to review rules and confirm enrollment. Assessment content and scores are not available here.'}
