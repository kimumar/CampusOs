"""Campus AI action bridge over the existing signed workspace CAS writer.
No new persistence, arbitrary functions, model-supplied actions or quota refunds.
"""
import json
from .assistant_contract_r136 import ContractDenied,validate_tool
from .action_rules_m36b import FEATURES


def _scope(current,session_marker):
    if not isinstance(session_marker,str) or len(session_marker)!=64 or any(c not in '0123456789abcdef' for c in session_marker):raise ContractDenied('Browser session changed')
    return 'assistant:m36b:'+current.revision+':'+session_marker


def _ready(user,auth,current,feature):
    from .chat_service_r161 import authority,owner
    u=owner(user)
    if not auth==current==authority(u) or str(u.pk)!=auth.account or feature not in auth.features:raise PermissionError('Action access changed')
    return u


def prepare(user,action,auth,current,session_marker):
    expected={'task_complete':{'kind','title'},'task_reschedule':{'kind','title','due_at'},'lecture_move':{'kind','code','old_day','day','start_minute','end_minute'},'notes_find':{'kind','query'},'recall_find':{'kind','query'}}
    if type(action) is not dict or type(action.get('kind')) is not str or action['kind'] not in expected or set(action)!=expected[action['kind']]:raise ContractDenied('Unsupported typed action')
    kind=action['kind'];feature=FEATURES[kind];u=_ready(user,auth,current,feature)
    if kind in ('notes_find','recall_find'):return {'local_action':action}
    if session_marker is None:return {'local_action':action}  # Android local source of truth.
    from accounts.academic_workspace_r141 import own_query,own_snapshot,preview
    from accounts.academic_sync_r98 import snapshot
    from accounts.academic_workspace_rules_r141 import FIELDS
    from django.db.models import Q
    if kind=='lecture_move':
        if 'courses' not in auth.features:raise PermissionError('Course access unavailable')
        import re
        code=action['code'];spaced=re.sub(r'(?<=[A-Z])(?=\d)',' ',code,count=1)
        courses=list(own_query(u,'course').filter(is_deleted=False).filter(Q(payload__code__iexact=code)|Q(payload__code__iexact=spaced)).order_by('pk')[:2])
        if len(courses)>1:return None
        witness=snapshot(courses[0]) if courses else None
        if witness and (witness.get('review_required') or witness.get('deleted')):return None
        query=own_query(u,'lecture').filter(is_deleted=False,payload__day=action['old_day'])
        query=query.filter(payload__course_id=witness['id']) if witness else query.filter(payload__course_id='').filter(Q(payload__manual_course_code__iexact=code)|Q(payload__manual_course_code__iexact=spaced))
        record_kind='lecture';label=code+' lecture'
    else:
        record_kind='task';witness=None;label=action['title'];query=own_query(u,'task').filter(is_deleted=False,payload__title__iexact=label)
    rows=list(query.order_by('pk')[:2])
    if len(rows)!=1:return None
    row=snapshot(rows[0]);p=row['payload']
    if row.get('deleted') or row.get('review_required') or row['revision']<=0:return None
    fields={key:p[key] for key in FIELDS[record_kind]}
    if kind=='task_complete':fields['done']=True
    elif kind=='task_reschedule':
        from datetime import datetime
        if datetime.fromisoformat(p['due_at'].replace('Z','+00:00'))==datetime.fromisoformat(action['due_at']):return {'already_current':True}
        fields['due_at']=action['due_at']
    else:fields.update(day=action['day'],start_minute=action['start_minute'],end_minute=action['end_minute'])
    if all(fields[k]==p[k] for k in fields):return {'already_current':True}
    draft={'action':'edit','id':row['id'],'revision':row['revision'],'digest':row['digest'],'fields':fields}
    validate_tool('academic.'+feature+'.preview',{'draft':json.dumps(draft,ensure_ascii=True)},auth,current)
    result=preview(u,record_kind,draft,_scope(current,session_marker))
    if own_snapshot(u,record_kind,row['id'])!=row or witness and own_snapshot(u,'course',witness['id'])!=witness:raise ContractDenied('Record changed; review again')
    _ready(u,auth,current,feature)
    # Render only the exact user-visible change; the existing token binds full CAS.
    proposed=result['change']['payload']
    if kind=='task_complete':summary=f'Mark “{p["title"]}” (due {p["due_at"]}) complete?'
    elif kind=='task_reschedule':summary=f'Reschedule “{p["title"]}” from {p["due_at"]} to {proposed["due_at"]}? Times include timezone.'
    else:
        def clock(m):return f'{m//60:02}:{m%60:02}'
        days=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')
        summary=f'Move {label} from {days[p["day"]-1]} {clock(p["start_minute"])}–{clock(p["end_minute"])} to {days[proposed["day"]-1]} {clock(proposed["start_minute"])}–{clock(proposed["end_minute"])}? This changes the recurring timetable.'
    return {'confirmation':{'kind':record_kind,'token':result['token'],'summary':summary}}


def execute(user,data,authorize,session_marker):
    from django.db import transaction
    from accounts.academic_workspace_r141 import apply
    from .chat_service_r161 import authority,owner
    if type(data) is not dict or set(data)!={'action','kind','token','confirmed'} or data['action']!='confirm_action' or data['confirmed'] is not True or type(data['kind']) is not str or data['kind'] not in ('task','lecture'):raise ContractDenied('Explicit typed confirmation required')
    if not authorize():raise PermissionError('Account changed')
    feature={'task':'planner','lecture':'timetable'}[data['kind']];u=owner(user);auth=authority(u)
    validate_tool('academic.'+feature+'.apply',{'token':data['token']},auth,auth)
    with transaction.atomic():
        _ready(u,auth,auth,feature)
        if not authorize():raise PermissionError('Account changed')
        saved=apply(u,data['kind'],data['token'],_scope(auth,session_marker))
        _ready(u,auth,auth,feature)
        if not authorize():raise PermissionError('Account changed')
        if not isinstance(saved,dict) or type(saved.get('revision')) is not int or saved['revision']<=0:raise ContractDenied('Action result unavailable')
    return {'saved':True,'answer':'Your academic record was updated.','generated':False}
