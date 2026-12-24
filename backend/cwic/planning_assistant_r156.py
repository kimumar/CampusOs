"""Typed handoff to the same local planner. Private plan mutations stay in that client."""
from .assistant_contract_r136 import ContractDenied, validate_tool


def preview(name,args,authority,current,*,user):
    validate_tool(name,args,authority,current)
    if name not in ('study.plan.preview','study.plan.mode.preview') or str(user.pk)!=current.account or not getattr(user,'is_authenticated',False):raise ContractDenied('Account or planning action changed')
    from accounts.planning_web_r156 import context, MODES
    mode=args.get('mode','assistant')
    if mode not in MODES or MODES[mode][0] not in current.features:raise ContractDenied('Planning feature unavailable')
    try:
        _,info=context(user)
        if mode not in info['modes']:raise PermissionError()
    except (PermissionError,ValueError):raise ContractDenied('Planning feature unavailable') from None
    return {'kind':'local_plan_preview','generated':False,'route':'/app/academic/planning/',
            'parameters':{'mode':mode,'minutes':max(15,args['minutes'])},
            'local_action':'study.plan.apply','confirmation_required':True,
            'notice':'Review the actual local plan using available time, timetable, course credits, current revision evidence and optional CGPA goal. No grade is promised; only explicit confirmation saves it. No private plan is sent to Campus AI.'}
