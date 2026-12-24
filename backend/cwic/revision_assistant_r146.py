"""Read-only guidance; the private record projection executes on the device."""
from .assistant_contract_r136 import ContractDenied, validate_tool

SECTIONS={'revision.recall.read':'recall','revision.mastery.read':'mastery','revision.mistakes.read':'mistakes'}


def read(name,args,authority,current,*,user):
    validate_tool(name,args,authority,current)
    if name not in SECTIONS or not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:
        raise ContractDenied('Account or tool changed')
    from accounts.revision_web_r146 import revision_policy
    from django.urls import reverse
    section=SECTIONS[name]
    try:
        _, policy=revision_policy(user,section)
    except PermissionError:
        raise ContractDenied('Revision feature unavailable') from None
    if not policy.get('preview_allowed',False):raise ContractDenied('Revision preview unavailable')
    limit=min(args['limit'],40 if policy['unlimited'] else 3)
    return {'kind':'local_revision_preview','generated':False,'section':section,
            'local_only':True,'limit':limit,
            'history_days':policy['history_days'],'unlimited':policy['unlimited'],
            'url':reverse('cw_student_revision_section_r146',kwargs={'section':section})+'?preview_limit='+str(limit),
            'upgrade_url':None if policy['unlimited'] else reverse('cw_billing'),
            'notice':'Unlock your device-local revision records to view the preview. No private records are read by this server.'}
