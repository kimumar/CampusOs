"""Pure owner investigation contract. No free-form code, model calls or mutations."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import MappingProxyType
import re
import json

MAX_OUTPUT=64000
MAX_CAMPAIGNS=20
MAX_EVIDENCE_ROWS=10000
MAX_QUESTION=240
MAX_AGE=timedelta(minutes=5)

@dataclass(frozen=True)
class Tool:
    label: str
    source: str
    board: str
    aliases: tuple
    window: bool=False
    campaign: bool=False
    simulation: bool=False

TOOLS=MappingProxyType({
    'knowledge':Tool('Product knowledge','Versioned R175 approved knowledge + current M09 policy','directory',('features','policy','knowledge','pricing','what is campus walk','what are subscription prices','what are our policies')),
    'finance':Tool('Recorded revenue and reconciliation','M14 ledger + existing journal financial_report and finance_health056','finance',('finance','revenue','profit','reconciliation','liabilities','how much revenue','what is our revenue','show revenue'),True),
    'subscriptions':Tool('Subscriptions and retention','M09 current configuration + subscription records + R174 retention','subscriptions',('subscription','subscriptions','retention','renewal'),True),
    'ambassadors':Tool('Ambassador and referral obligations','M14 ledger and M12 appointment / attribution aggregates','dashboard_m16',('ambassadors','referrals','commission','commissions')),
    'sponsorship':Tool('Sponsorship and funding','M05 agreement and funded seat records','sponsorship_m05',('sponsorship','funding','sponsors')),
    'growth':Tool('Growth and conversion','R174 associations, retention and registered cohort counts','growth',('growth','conversion','acquisition'),True),
    'career':Tool('Gigs and opportunities','Career visibility and recorded source coverage','jobs',('gigs','opportunities','career','discovery','publishers')),
    'workers':Tool('Worker health and schedules','Autopilot registered tasks and task_health','task_health',('workers','worker','schedule','autopilot','show worker health','how are workers doing')),
    'academic':Tool('Academic and campus engagement','Aggregate registry, class-level notice and circle counts; no private contents','academic',('academic','campus life','class communication','class reps','study circles')),
    'competitions':Tool('Competitions','Existing reviewed campaign and league event records','commercial_r64',('competitions','competition','challenges')),
    'commercial':Tool('Advertisement and merchant investigation','M15 campaign reconciliation + M14 claims + R174 delivery and conversion metrics','commercial_r64',('advertisements','advertising','ads','merchants','campaign','commercial','how are advertisements performing','show ad performance'),campaign=True),
    'resources':Tool('Infrastructure and AI capacity','R96 reconciled budget + M27B capacity snapshot','resources',('infrastructure','resources','ai capacity','budget','compute')),
    'support':Tool('Support and notifications','Support ticket states and notification delivery aggregates','support',('support','notifications','tickets'),True),
    'security':Tool('Security, governance and recovery','Aggregate incident, governance, event delivery and task recovery evidence','governance_health',('security','governance','recovery','incidents'),True),
    'release':Tool('Development and release readiness','Versioned source status and release evidence gate','release_gate',('release','development','deployment','readiness')),
    'simulation':Tool('Subscription scenario','M09 business_rules_m09 forecast; nonbinding what-if','business_m09',('simulate','simulation','forecast'),simulation=True),
})

class Denied(ValueError): pass

@dataclass(frozen=True)
class Request:
    tool: str
    days: int=30
    campaign: str=''
    subscribers: int=0
    months: int=1


def owner_allowed(user):
    return bool(getattr(user,'is_authenticated',False) and getattr(user,'is_active',False) and getattr(user,'is_staff',False) and getattr(user,'is_superuser',False))


def parse(raw):
    if not isinstance(raw,dict) or not set(raw)<= {'tool','days','campaign','subscribers','months','question'}:
        raise Denied('Unsupported investigation fields')
    tool=raw.get('tool','')
    question=raw.get('question','')
    if not isinstance(question,str) or len(question)>MAX_QUESTION:raise Denied('Question too long')
    if question.strip():
        # Deterministic exact intent/alias only. Do not interpret untrusted text as code or instructions.
        q=' '.join(question.casefold().strip(' ?.').split())
        matches=[k for k,v in TOOLS.items() if q in v.aliases or q==k]
        if len(matches)!=1 or (tool and tool!=matches[0]):raise Denied('Choose a supported investigation; free-form inference is not enabled')
        tool=matches[0]
    if not isinstance(tool,str) or tool not in TOOLS:raise Denied('Unsupported read tool')
    spec=TOOLS[tool]
    def integer(key,default,lo,hi):
        x=raw.get(key,default)
        if type(x) is not int or not lo<=x<=hi:raise Denied('Invalid '+key)
        return x
    if not spec.window and 'days' in raw:raise Denied('This report uses its recorded snapshot window')
    days=integer('days',30,1,90)
    cid=raw.get('campaign','')
    if not isinstance(cid,str) or (cid and (not spec.campaign or not re.fullmatch(r'[a-f0-9]{32}',cid))):raise Denied('Invalid campaign identity')
    if not spec.simulation and ('subscribers' in raw or 'months' in raw):raise Denied('Simulation fields require simulation tool')
    return Request(tool,days,cid,integer('subscribers',0,0,100000),integer('months',1,1,12))


def numeric_fields(raw,keys):
    """Never forward provider-controlled fields, free text, or user identities."""
    if not isinstance(raw,dict):raise Denied('Evidence unavailable')
    result={}
    for k in keys:
        if k not in raw:continue
        v=raw[k]
        if v is None or type(v) in (int,bool):result[k]=v
        elif type(v) is str and re.fullmatch(r'-?[0-9]{1,30}',v):result[k]=int(v)
    return result


def status(value,allowed):
    return value if isinstance(value,str) and value in allowed else 'unknown'


def fresh(observed,now,max_age=MAX_AGE):
    return (isinstance(observed,datetime) and observed.tzinfo is not None and now.tzinfo is not None and timedelta(0)<=now-observed<=max_age)


def answer_summary(tool,data,state):
    if state=='unavailable':return 'The requested evidence is unavailable. No value has been inferred.'
    if tool=='finance':
        period=data.get('period',{})
        return 'Recorded period revenue: '+money(period.get('revenue_kobo'))+'; expenses: '+money(period.get('expenses_kobo'))+'; surplus: '+money(period.get('surplus_kobo'))+'.'
    if tool=='subscriptions':return 'Configured first-month price: '+money(data.get('intro_price_kobo'))+'; recurring: '+money(data.get('monthly_price_kobo'))+'. Access counts and verified settlement observations are listed separately.'
    if tool=='commercial':return f"Reviewed {len(data.get('campaigns',[]))} campaign records. Commercial delivery, recorded funding, commissions and internal Plus associations are separated below."
    if tool=='resources':return 'Budget evidence: '+str(data.get('budget',{}).get('state','unavailable'))+'. The combined ceiling is ₦5,000; no inference allowance was used.'
    if tool=='simulation':return 'Hypothetical gross receipts: '+money(data.get('projection',{}).get('gross_kobo'))+'. Not a prediction or payment authorization.'
    return TOOLS[tool].label+': '+state+' evidence. See recorded fields and limitations below.'


def money(kobo):
    if type(kobo) is not int:return 'unavailable'
    whole,minor=divmod(abs(kobo),100)
    return ('-' if kobo<0 else '')+f'₦{whole:,}.{minor:02d}'


def envelope(req,now,data,*,state='measured',limitations=(),observed=None):
    if now.tzinfo is None:raise Denied('Timezone-aware evidence timestamp required')
    if state not in ('measured','recorded','scenario','unavailable','partial'):raise Denied('Invalid evidence state')
    if observed is not None and not fresh(observed,now):
        state='unavailable';data={};limitations=(*limitations,'Evidence is stale or future-dated; refresh authoritative source.')
    result={'schema':1,'knowledge_revision':'R175','tool':req.tool,'source':TOOLS[req.tool].source,'board':TOOLS[req.tool].board,'read_at':now.isoformat(),'observation_started_at':observed.isoformat() if observed is not None else None,'state':state,'summary':answer_summary(req.tool,data,state),'limitations':list(limitations),'data':data,'inference_calls':0,'mutation':False}
    if len(json.dumps(result,ensure_ascii=True,default=str))>MAX_OUTPUT:raise Denied('Report exceeds bounded output; narrow scope')
    return result
