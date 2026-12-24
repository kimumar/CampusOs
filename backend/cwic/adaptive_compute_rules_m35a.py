"""Pure conservative compute/queue rules; never grant transport authority."""
import math
from datetime import datetime

FALLBACK=120

class InferenceQueueError(RuntimeError):
    def __init__(self,message,code='inference_busy',retry=3):
        super().__init__(message);self.code=code;self.retry=retry

    @property
    def public_detail(self):
        if self.code=='inference_cancelled_or_expired':return 'Your request was cancelled or expired. You can try again.'
        if self.code=='inference_already_pending':return 'You already have a request in progress.'
        return 'Campus AI is busy right now. Please try again shortly.'

PROFILES={'simple':(5,15),'standard':(15,30),'advanced':(30,60),'complex':(60,120)}


def workload(payload,maximum,*,vision=False):
    """Server-owned coarse workload classifier, not a client duration claim."""
    import json
    if not isinstance(payload,dict) or type(maximum) is not int or not 1<=maximum<=3 or vision:
        return 'complex'
    size=len(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
    mode=payload.get('mode')
    if mode in ('practice','visual','mock','reconstruct_image') or size>1800:return 'complex'
    if size>900:return 'advanced'
    # Moderation and final validation still count. A short prompt is not proof
    # of a simple answer; accepted profile must include all permitted stages.
    return 'standard' if maximum>1 or size>300 else 'simple'



def validate_stage_plan(stages):
    return (isinstance(stages,tuple) and len(stages)==3 and
            tuple(s[0] if isinstance(s,tuple) and len(s)==3 else None for s in stages)==('moderation_in','draft','moderation_out') and
            all(type(i) is int and type(o) is int and i>=1 and o>=1 and i+o<=4096 for _,i,o in stages))


def classify_stages(stages, *, vision=False):
    """Classify actual server-built input/output ceilings including both safety passes.

    Each entry is (kind, conservative input tokens, reserved output tokens).
    The final moderation input is a ceiling because the draft does not exist yet.
    A missing/malformed plan, vision or additional stages is always complex.
    """
    if vision or not validate_stage_plan(stages):return 'complex'
    _,i,o=stages[1]
    total=sum(a+b for _,a,b in stages)
    if total>10000 or i>3000:return 'complex'
    if i>1800 or o>300 or total>7500:return 'advanced'
    if i>900 or o>160 or total>5000:return 'standard'
    return 'simple'


def calibrated_seconds(profile,record,policy,host,now):
    """Return None for absent/stale/mismatched evidence; 120 is a valid reviewed profile."""
    try:
        if profile not in PROFILES or not isinstance(host,str) or not host or not isinstance(record,dict):return None
        if set(record)!={'schema','owner_reviewed','model_digest','acceptance_sha256','runtime_version','host_identity','release_commit','expires_at','whole_workflow_seconds','m47b_reviewed','m47c_reviewed'}:return None
        if type(record['schema']) is not int or record['schema']!=1 or record['owner_reviewed'] is not True or record['m47b_reviewed'] is not True or record['m47c_reviewed'] is not True:return None
        if any(record[k]!=policy[p] for k,p in [('model_digest','digest'),('acceptance_sha256','evidence_sha256'),('runtime_version','runtime_version'),('release_commit','release_commit')]) or record['host_identity']!=host:return None
        expiry=datetime.fromisoformat(record['expires_at'].replace('Z','+00:00'))
        policy_expiry=datetime.fromisoformat(policy['expires_at'].replace('Z','+00:00'))
        if not now<expiry<=policy_expiry:return None
        limits=record['whole_workflow_seconds']
        if set(limits)!=set(PROFILES) or any(type(v) is not int or not (PROFILES[k][0]<=v<=PROFILES[k][1] or v==FALLBACK) for k,v in limits.items()):return None
        if list(limits[k] for k in PROFILES)!=sorted(limits.values()):return None
        return limits[profile]
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return None


def initial_seconds(profile,record,policy,host,now):
    seconds=calibrated_seconds(profile,record,policy,host,now)
    return FALLBACK if seconds is None else seconds


def settlement_delta(held,elapsed,*,confirmed,day,current_day):
    """Reconcile upward-rounded occupancy only, never a different UTC window."""
    if type(held) is not int or not 1<=held<=FALLBACK:raise ValueError('Invalid hold')
    if confirmed is not True or day!=current_day or type(elapsed) not in (int,float) or not math.isfinite(elapsed) or elapsed<0:return 0
    return max(0,held-max(1,math.ceil(elapsed)))


def extension_amount(held,required):
    if type(held) is not int or not 1<=held<=FALLBACK or type(required) is not int or not 1<=required<=FALLBACK:raise ValueError('Workflow exceeds permitted compute cap')
    return max(0,required-held)


def _live_queue(rows,now):
    if len(rows)!=8 or type(now) is not int or now<0:raise ValueError('Invalid queue state')
    live=[];orders=set();accounts=set()
    for i,(expiry,meta) in enumerate(rows):
        if type(expiry) is not int or expiry<0 or not isinstance(meta,dict):raise ValueError('Invalid queue slot')
        if expiry<=now:continue
        # An active legacy slot cannot be taken over until it expires. Treat
        # incomplete metadata as a conservative unavailable queue, not free.
        if (set(meta)!={'account','request','lane','order','state'} or meta['lane'] not in ('paid_academic','free_promo') or meta['state'] not in ('queued','running','cancelled') or type(meta['order']) is not int or meta['order']<1 or not all(isinstance(meta[k],str) and len(meta[k])==64 for k in ('account','request')) or meta['order'] in orders or meta['account'] in accounts):
            raise InferenceQueueError('Inference waiting room state requires review.')
        orders.add(meta['order']);accounts.add(meta['account']);live.append((i,meta))
    return live


def queue_choice(rows,now,limit,account,lane):
    """Fixed eight slots, one live request per account, no optional waiting."""
    if type(limit) is not int or not 0<=limit<=8:raise ValueError('Invalid queue capacity')
    live=_live_queue(rows,now)
    if any(meta['account']==account for _,meta in live):raise InferenceQueueError('An inference request is already pending for this account.','inference_already_pending')
    if lane!='paid_academic' and live:raise InferenceQueueError('Paid student demand has priority.')
    if len(live)>=max(1,limit):raise InferenceQueueError('Shared inference waiting room full.')
    return next((i for i,r in enumerate(rows) if r[0]<=now),None)


def queue_head(rows,now):
    queued=[(i,m) for i,m in _live_queue(rows,now) if m['state']=='queued']
    return min(queued,key=lambda x:(x[1]['lane']!='paid_academic',x[1]['order'],x[0]))[0] if queued else None
