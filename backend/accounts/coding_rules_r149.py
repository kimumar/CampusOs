"""Pure coding assessment policy. Source is reviewed as inert text, never executed."""
import hashlib,json
from uuid import UUID
from .business_rules_m09 import integer
from .campaign_rules_r64 import text
from .championship_rules_r101 import deadline

MAX_SOURCE=8192
MAX_OUTPUT=512
LANGUAGES=('python','javascript','java','c','cpp','dart','other')

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()

def plain(value,limit,required=True):
    if not isinstance(value,str) or len(value.encode('utf-8'))>limit or '\x00' in value or (required and not value.strip()):raise ValueError('Invalid bounded text')
    return value.replace('\r\n','\n').replace('\r','\n')

def policy(prompt,language,rubric,outputs,duration,appeal_hours,judges,arbiter,maximum):
    if language not in LANGUAGES:raise ValueError('Unsupported language')
    if not isinstance(rubric,list) or not 1<=len(rubric)<=6 or not isinstance(outputs,list) or len(outputs)>10:raise ValueError('Invalid rubric or output tasks')
    r=[];o=[]
    for item in rubric:
        if not isinstance(item,dict) or set(item)!={'label','points'}:raise ValueError('Invalid rubric')
        r.append({'label':text(item['label'],200),'points':integer(item['points'],1,maximum)})
    if len({v['label'].casefold() for v in r})!=len(r):raise ValueError('Duplicate rubric')
    for item in outputs:
        if not isinstance(item,dict) or set(item)!={'prompt','answer','points'}:raise ValueError('Invalid output task')
        o.append({'prompt':text(item['prompt'],1000),'answer':plain(item['answer'],MAX_OUTPUT,False),'points':integer(item['points'],1,maximum)})
    if sum(x['points'] for x in r+o)!=maximum:raise ValueError('Rubric and output weights must equal competition maximum')
    if not isinstance(judges,list) or len(judges)!=2:raise ValueError('Two assigned judges required')
    judges=[str(UUID(str(x))) for x in judges];arbiter=str(UUID(str(arbiter)))
    if len(set(judges+[arbiter]))!=3:raise ValueError('Distinct reviewers required')
    return dict(prompt=text(prompt,4000),language=language,rubric=r,outputs=o,duration=integer(duration,60,7200),appeal_hours=integer(appeal_hours,24,168),judges=judges,arbiter=arbiter)

def presentation(p):
    return {k:p[k] for k in ('prompt','language','rubric')}|{'outputs':[{'prompt':v['prompt'],'points':v['points']} for v in p['outputs']]}

def submission(p,source,answers):
    source=plain(source,MAX_SOURCE)
    if not isinstance(answers,list) or len(answers)!=len(p['outputs']):raise ValueError('Exact output count required')
    answers=[plain(a,MAX_OUTPUT,False) for a in answers]
    return {'source':source,'answers':answers,'objective':sum(v['points'] for a,v in zip(answers,p['outputs']) if a==v['answer'])}

def rubric_score(p,values):
    if not isinstance(values,list) or len(values)!=len(p['rubric']):raise ValueError('Complete rubric required')
    return [integer(x,0,v['points']) for x,v in zip(values,p['rubric'])]

def reviewer(p,actor,entrant,role):
    if str(actor)==str(entrant) or (role=='judge' and actor not in p['judges']) or (role=='arbiter' and actor!=p['arbiter']) or role not in ('judge','arbiter'):raise PermissionError('Assigned independent reviewer required')

def resolve(p,votes,decision=None):
    if set(votes)!=set(p['judges']):return None
    a,b=[rubric_score(p,votes[i]) for i in p['judges']]
    if a==b:
        if decision is not None:raise ValueError('No disagreement to resolve')
        return a
    return None if decision is None else rubric_score(p,decision)

def receipt_matches(prior,attempt,plan,identity,data,submitted,deadline):
    """Exact existing receipt only; timestamps are authoritative server values."""
    return (prior.get('attempt')==attempt and prior.get('plan')==plan and prior.get('identity')==identity
            and prior.get('digest')==digest(data) and prior.get('data')==data and submitted<deadline)


def appeal_open(reviewed,until,now):
    return reviewed<=now<until
