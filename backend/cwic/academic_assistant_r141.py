"""Typed deterministic academic adapters, never raw model tools or arbitrary writes."""
from .assistant_contract_r136 import ContractDenied, validate_tool

KINDS={'courses':'course','timetable':'lecture','planner':'task'}


def _scope(authority):return 'assistant:'+authority.revision


def _account(user,current,feature):
    from accounts.academic_workspace_r141 import fresh_user
    if not getattr(user,'is_authenticated',False) or str(user.pk)!=current.account:raise ContractDenied('Account changed')
    try:return fresh_user(user,feature)
    except PermissionError:raise ContractDenied('Feature unavailable') from None


def read_or_preview(name,args,authority,current,*,user):
    from accounts.academic_workspace_r141 import list_records, preview, grade_projection, Conflict
    from accounts.academic_workspace_rules_r141 import parse_object
    spec=validate_tool(name,args,authority,current)
    owner=_account(user,current,spec.feature)
    try:
        if name=='academic.cgpa.project':
            result=grade_projection(owner,parse_object(args['projection']))
            return {'kind':'projection','generated':False,'result':result,'notice':'Projection only; not official grades.'}
        kind=KINDS[spec.feature]
        if name.endswith('.read'):
            result=list_records(owner,kind,limit=args['limit'])
            return {'kind':'academic_records','generated':False,'feature':spec.feature,'records':result['records'],'more':result['next'] is not None,'notice':'Only explicitly synchronized records are available.'}
        if name.endswith('.preview'):
            reviewed=preview(owner,kind,parse_object(args['draft']),_scope(current))
            return {'kind':'confirmation_required','generated':False,**reviewed}
    except (ValueError,PermissionError,KeyError,TypeError,OverflowError) as exc:raise ContractDenied(str(exc)) from None
    raise ContractDenied('Unsupported academic action')


def execute_confirmed(name,args,authority,current,*,user,explicit_confirmation=False):
    """Only an authenticated UI/service may provide explicit_confirmation.
    The token binds account, current authority revision, proposed payload and
    exact record/course revisions. The atomic CAS consumes it by advancing the
    record revision; there is no separately replayable write or nonce store.
    """
    from accounts.academic_workspace_r141 import apply
    spec=validate_tool(name,args,authority,current)
    if explicit_confirmation is not True or not spec.confirms or not name.startswith('academic.') or not name.endswith('.apply'):raise ContractDenied('Explicit confirmation required')
    owner=_account(user,current,spec.feature)
    try:result=apply(owner,KINDS[spec.feature],args['token'],_scope(current))
    except (ValueError,PermissionError,KeyError,TypeError,OverflowError) as exc:raise ContractDenied(str(exc)) from None
    return {'kind':'academic_saved','generated':False,'record':result}


def scoped_record_read(name,args,authority,current,*,user,selector,assessment_only=False):
    """Only the existing owned, opted-in metadata. Do not broaden a failed
    exact match, use names as ownership, or fetch private bodies for inference."""
    from accounts.academic_workspace_r141 import fresh_user, own_query, own_snapshot
    from accounts.academic_sync_r98 import snapshot
    from django.db.models import Q
    import re
    spec=validate_tool(name,args,authority,current)
    owner=_account(user,current,spec.feature)
    if name not in ('academic.courses.read','academic.timetable.read','academic.planner.read'):
        raise ContractDenied('Unsupported scoped read')
    kind=KINDS[spec.feature]
    def empty():return {'kind':'academic_records','generated':False,'feature':spec.feature,'records':[],'more':False,'notice':'No unambiguous current synced match. Review your device records.'}
    if selector is not None:
        typ,value=selector
        if typ=='ambiguous':return empty()
        try:fresh_user(owner,'courses')
        except PermissionError:raise ContractDenied('Course access unavailable') from None
        if typ=='code':
            spaced=re.sub(r'(?<=[A-Z])(?=\d)',' ',value,count=1)
            match=Q(payload__code__iexact=value)|Q(payload__code__iexact=spaced)
        elif typ=='title':match=Q(payload__title__iexact=value)
        else:raise ContractDenied('Invalid selector')
        candidates=list(own_query(owner,'course').filter(is_deleted=False).filter(match).order_by('pk')[:2])
        if len(candidates)>1:return empty()
        witness=None
        if candidates:
            witness=snapshot(candidates[0])
            if witness.get('deleted') or witness.get('review_required'):return empty()
        if not witness and (kind!='lecture' or typ!='code'):return empty()
        qs=own_query(owner,kind).filter(is_deleted=False)
        if witness:
            qs=qs.filter(record_id=witness['id']) if kind=='course' else qs.filter(payload__course_id=witness['id'])
        else:
            # Independent timetable entries are not registered course records.
            qs=qs.filter(payload__course_id='').filter(Q(payload__manual_course_code__iexact=value)|Q(payload__manual_course_code__iexact=spaced))
    else:
        witness=None;qs=own_query(owner,kind).filter(is_deleted=False)
    if assessment_only and kind=='task':qs=qs.filter(payload__kind__in=('exam','test'))
    limit=args['limit'];raw=list(qs.order_by('pk')[:limit+1]);items=[]
    for r in raw[:limit]:
        item=snapshot(r)
        if item.get('deleted') or item.get('review_required'):continue
        items.append(item)
    fresh_user(owner,spec.feature)
    if selector is not None:
        fresh_user(owner,'courses')
        if witness:
            latest=own_snapshot(owner,'course',witness['id'])
            if latest!=witness:raise ContractDenied('Course changed; review again')
    # Recheck source revisions before publishing; this cannot broaden a result.
    if any(own_snapshot(owner,kind,item['id'])!=item for item in items):raise ContractDenied('Academic records changed; review again')
    return {'kind':'academic_records','generated':False,'feature':spec.feature,'records':items,'more':len(raw)>limit,'notice':'Only matching explicitly synchronized records are available.'}
