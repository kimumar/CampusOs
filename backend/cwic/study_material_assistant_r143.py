"""Typed, non-generative material guidance. Local documents cannot be fetched.
A UI may explicitly pass a small selected excerpt for a deterministic review;
private inference remains in the existing admitted generation route (M24D UI).
"""
from .assistant_contract_r136 import ContractDenied, validate_tool


def selected_excerpt(text, consent):
    if consent is not True or not isinstance(text,str) or not 40<=len(text.strip())<=2400 or len(text.encode('utf-8'))>9600:
        raise ContractDenied('Select a bounded excerpt and explicitly consent.')
    if any(ord(c)<32 and c not in '\n\r\t' for c in text):raise ContractDenied('Invalid excerpt.')
    return text.strip()


def read(name,args,authority,current,*,user):
    spec=validate_tool(name,args,authority,current)
    if not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:
        raise ContractDenied('Account changed')
    from accounts.academic_workspace_r141 import fresh_user
    try:
        owner=fresh_user(user,spec.feature)
        if name!='worklife.guidance':
            fresh_user(owner,'smart_notes'); fresh_user(owner,'study')
    except PermissionError:raise ContractDenied('Feature unavailable') from None
    if name=='worklife.guidance':
        return {'kind':'guidance','generated':False,'text':'Open WorkLife Tools for free everyday utilities. No account or notes are transferred.','url':'https://worklife-tools.online/'}
    if name=='study.material.guidance':
        return {'kind':'guidance','generated':False,'text':'Open Smart Notes or My Documents, or Start Studying. Use the shared local library; review and prepare your academic material on this device. Choose a short excerpt and explicitly consent before any optional online AI processing.','local_only':True}
    if name=='study.material.preview':
        text=selected_excerpt(args['excerpt'],args['consent'])
        return {'kind':'study_material_preview','generated':False,'characters':len(text),'text':'Selected excerpt is within the consented limit. No inference was requested.','local_only':False}
    raise ContractDenied('Unknown study operation')
