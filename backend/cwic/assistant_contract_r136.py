"""Server-owned typed assistant contracts. No dynamic model tools or generic writes.
The caller supplies fresh account-bound authority from its authenticated service.
No client or model output can create an authority or invoke arbitrary handlers.
Guidance and career reads are executable; other adapters have assigned units.
"""
from dataclasses import dataclass
from types import MappingProxyType
import hashlib
import hmac
import json
import secrets

class ContractDenied(ValueError): pass

@dataclass(frozen=True)
class Authority:
    account: str
    revision: str
    features: frozenset

@dataclass(frozen=True)
class Tool:
    fields: tuple
    feature: str
    confirms: bool = False

TOOLS=MappingProxyType({
    'finance.referrals.read':Tool((), 'account'),
    'finance.ambassador.read':Tool((), 'account'),
    'finance.commissions.read':Tool((), 'account'),
    'finance.profit.read':Tool((), 'account'),
    'finance.withdrawals.read':Tool((), 'account'),
    'finance.subscription.read':Tool((), 'account'),
    'forecast.activity.read':Tool((), 'academic_report'),
    'forecast.retention.read':Tool((), 'academic_coach'),
    'assessment.sample.read':Tool((('limit',int,3),),'questions'),
    'revision.recall.read':Tool((('limit',int,40),),'recall'),
    'revision.mastery.read':Tool((('limit',int,40),),'academic_coach'),
    'revision.mistakes.read':Tool((('limit',int,40),),'exam_rescue'),
    'worklife.guidance':Tool((), 'worklife'),
    'study.material.guidance':Tool((), 'smart_notes'),
    'study.material.preview':Tool((('excerpt',str,2400),('consent',bool,1)), 'smart_notes'),
    'app.guidance':Tool((('topic',str,80),),'guidance'),
    'study.plan.preview':Tool((('minutes',int,240),),'study'),
    'study.plan.mode.preview':Tool((('mode',str,20),('minutes',int,240)),'study'),
    'study.plan.apply':Tool((('draft_id',str,80),),'study',True),
    'competition.status.read':Tool((('limit',int,10),),'connect'),
    'campus.life.read':Tool((('section',str,20),('limit',int,10)),'connect'),
    'career.gigs.read':Tool((('query',str,120),),'gigs'),
    'career.opportunities.match':Tool((),'opportunities'),
    'career.opportunities.read':Tool((('query',str,100),),'opportunities'),
    'academic.courses.read':Tool((('limit',int,40),),'courses'),
    'academic.courses.preview':Tool((('draft',str,8192),),'courses'),
    'academic.courses.apply':Tool((('token',str,16000),),'courses',True),
    'academic.timetable.read':Tool((('limit',int,40),),'timetable'),
    'academic.timetable.preview':Tool((('draft',str,8192),),'timetable'),
    'academic.timetable.apply':Tool((('token',str,16000),),'timetable',True),
    'academic.planner.read':Tool((('limit',int,40),),'planner'),
    'academic.planner.preview':Tool((('draft',str,8192),),'planner'),
    'academic.planner.apply':Tool((('token',str,16000),),'planner',True),
    'academic.cgpa.project':Tool((('projection',str,8192),),'cgpa'),
})

def validate_tool(name,args,authority,current):
    if not isinstance(name,str) or name not in TOOLS:raise ContractDenied('Unknown assistant tool')
    if not isinstance(authority,Authority) or not isinstance(current,Authority) or authority!=current or not authority.account or not authority.revision:raise ContractDenied('Account or authority changed')
    spec=TOOLS[name]
    if name.startswith('finance.') and (spec.confirms or not name.endswith('.read')):
        raise ContractDenied('Financial actions are never assistant tools')
    if spec.confirms and name not in ('study.plan.apply','academic.courses.apply','academic.timetable.apply','academic.planner.apply'):
        raise ContractDenied('Unapproved assistant mutation')
    if spec.feature not in current.features:raise ContractDenied('Feature unavailable')
    if not isinstance(args,dict) or set(args)!={k for k,_,_ in spec.fields}:raise ContractDenied('Invalid tool arguments')
    for key,kind,maximum in spec.fields:
        value=args[key]
        if type(value) is not kind or (kind is str and (not value.strip() or len(value)>maximum or any(ord(c)<32 and not (name=='study.material.preview' and key=='excerpt' and c in '\n\r\t') for c in value))) or (kind is int and not 1<=value<=maximum):raise ContractDenied('Invalid tool argument')
    from .generation_safety_r128 import instruction_boundary
    try:
        for key in ('query','topic','excerpt'):
            if key in args:instruction_boundary(args[key])
    except ValueError as exc:raise ContractDenied('Unsafe tool text') from exc
    return spec

def _canonical(payload):return json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def _sign(secret,payload):
    if not isinstance(secret,bytes) or len(secret)<32:raise ContractDenied('Invalid server signing key')
    return hmac.new(secret,b'cw-assistant-confirm-r136\0'+_canonical(payload),hashlib.sha256).hexdigest()

def issue_confirmation(name,args,authority,current,*,secret,now):
    if not validate_tool(name,args,authority,current).confirms:raise ContractDenied('Not a confirmable action')
    if type(now) is not int or now<0:raise ContractDenied('Invalid time')
    payload={'account':current.account,'revision':current.revision,'tool':name,'args':dict(args),'expires':now+300,'nonce':secrets.token_hex(16)}
    return {'payload':payload,'signature':_sign(secret,payload)}

def confirm(token,name,args,authority,current,*,secret,now,consume):
    """Consume must be atomic/durable and paired with the future action transaction.
    No write handler is exposed here. Fail closed on missing/failed reservation.
    """
    if not validate_tool(name,args,authority,current).confirms:raise ContractDenied('Not a confirmable action')
    if type(now) is not int or now<0 or not isinstance(token,dict) or set(token)!={'payload','signature'}:raise ContractDenied('Invalid confirmation')
    p=token['payload'];sig=token['signature']
    if not isinstance(p,dict) or set(p)!={'account','revision','tool','args','expires','nonce'} or not isinstance(sig,str) or len(sig)!=64:raise ContractDenied('Invalid confirmation')
    if p['account']!=current.account or p['revision']!=current.revision or p['tool']!=name or p['args']!=args or type(p['expires']) is not int or not now<p['expires']<=now+300 or not isinstance(p['nonce'],str) or len(p['nonce'])!=32:raise ContractDenied('Confirmation changed or expired')
    if not hmac.compare_digest(_sign(secret,p),sig):raise ContractDenied('Invalid confirmation signature')
    if not callable(consume) or consume(current.account,p['nonce'],p['expires']) is not True:raise ContractDenied('Confirmation already used or unavailable')
    return dict(args)

GUIDANCE=MappingProxyType({'timetable':'Open your timetable to view or update lecture times.','cgpa':'Open the CGPA simulator to enter grades and credit units.','study':'Open your study tools to review your next study task.'})
def deterministic(name,args,authority,current,*,user=None):
    from .feature_gateway_r158 import typed_route
    route=typed_route(name,args,authority,current)
    if user is not None and getattr(user,'is_authenticated',False):
        if str(user.pk)!=current.account:raise ContractDenied('Account changed')
        if name!='competition.status.read':
            from accounts.assessment_guard_r147 import active
            if active(user):raise ContractDenied('Assistant unavailable during timed assessment')
    result=({'kind':'unavailable','text':'Open the authorized feature directly.','generated':False} if route=='confirmation' else _deterministic_read(name,args,authority,current,user=user))
    if user is not None and getattr(user,'is_authenticated',False) and name!='competition.status.read':
        if active(user):raise ContractDenied('Assistant unavailable during timed assessment')
    return result


def _deterministic_read(name,args,authority,current,*,user=None):
    if name in ('study.plan.preview','study.plan.mode.preview') and user is not None and getattr(user,'is_authenticated',False):
        from .planning_assistant_r156 import preview
        return preview(name,args,authority,current,user=user)
    if name.startswith('finance.'):
        from .financial_assistant_r167 import read
        return read(name,args,authority,current,user=user)
    if name.startswith('forecast.'):
        from .forecast_assistant_r150 import read
        return read(name,args,authority,current,user=user)
    if name=='assessment.sample.read':
        from .assessment_assistant_r147 import read
        return read(name,args,authority,current,user=user)
    if name in ('career.gigs.read','career.opportunities.read','career.opportunities.match'):
        from .career_assistant_r137 import read_career
        return read_career(name,args,authority,current,user=user)
    if name in ('worklife.guidance','study.material.guidance','study.material.preview'):
        from .study_material_assistant_r143 import read
        return read(name,args,authority,current,user=user)
    if name.startswith('revision.'):
        from .revision_assistant_r146 import read
        return read(name,args,authority,current,user=user)
    if name=='competition.status.read':
        from .competition_assistant_r144 import read
        return read(name,args,authority,current,user=user)
    if name=='campus.life.read':
        from accounts.campus_life_r142 import assistant_read
        return assistant_read(name,args,authority,current,user=user)
    if name.startswith('academic.') and not TOOLS[name].confirms:
        from .academic_assistant_r141 import read_or_preview
        return read_or_preview(name,args,authority,current,user=user)
    if name=='app.guidance':return {'kind':'guidance','text':GUIDANCE.get(args['topic'].casefold(),'Open the relevant Campus Walk feature for guidance.'),'generated':False}
    return {'kind':'unavailable','text':'Open the authorized feature directly.','generated':False}
