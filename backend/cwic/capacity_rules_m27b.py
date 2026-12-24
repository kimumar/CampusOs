"""Pure limits; no provider or user data. One model remains the hard ceiling."""
CHAT_MAX={'core_free':30,'core_plus':150,'plus_daily':10,'plus_monthly':200,'promo_daily':0,'promo_monthly':0,'context_free':1,'context_plus':3,'browser_history_bytes':2*1024*1024,'mobile_history_bytes':6*1024*1024}
DEFAULT={'daily_seconds':86400,'mode':'balanced','shutdown':False,'free_promo':False,'queue_limit':4,'wait_seconds':2,'cooldown_seconds':120,**CHAT_MAX,'archive_days':30}
MODES={'balanced':100,'conserve':50,'essential_only':0}
LANES=('paid_academic','free_promo','career_discovery')

def validated(raw, *, activated=None):
    """Read historical immutable policy rows, projecting current OWNER1 Free limits."""
    if not isinstance(raw,dict) or set(raw)!=set(DEFAULT):raise ValueError('Complete capacity policy required')
    if raw['mode'] not in MODES or any(type(raw[k]) is not bool for k in ('shutdown','free_promo')):raise ValueError('Invalid capacity mode')
    for k,lo,hi in [('daily_seconds',0,86400),('queue_limit',0,8),('wait_seconds',0,3),('cooldown_seconds',30,900)]:
        if type(raw[k]) is not int or not lo<=raw[k]<=hi:raise ValueError('Invalid '+k)
    # Validate old stored 1/day, 3/month rows without rewriting or reactivating them.
    ceilings = {**CHAT_MAX,'promo_daily':1,'promo_monthly':3}
    if activated is not None:
        ceilings.update(activation_limits(activated))
    for k,hi in ceilings.items():
        lo=65536 if k.endswith('_bytes') else 1 if k.startswith('context_') else 0
        if type(raw[k]) is not int or not lo<=raw[k]<=hi:raise ValueError('Invalid '+k)
    if type(raw['archive_days']) is not int or not 1<=raw['archive_days']<=365:raise ValueError('Invalid archive threshold')
    if raw['core_free']>raw['core_plus'] or raw['plus_daily']>raw['plus_monthly'] or raw['promo_daily']>raw['promo_monthly']:raise ValueError('Invalid quota relation')
    return {**raw,'free_promo':False,'promo_daily':0,'promo_monthly':0}

def require_publishable(raw, *, activated=None):
    # Old persisted rows can be read; new owner requests may not revive superseded policy.
    result=validated(raw,activated=activated)
    if raw['free_promo'] is not False or raw['promo_daily']!=0 or raw['promo_monthly']!=0:
        raise ValueError('Free Campus AI is Logical-only under R286-OWNER1')
    return result

def chat_limits(p):
    p=operational(p)
    return {k:p[k] for k in ('archive_days','context_free','context_plus','browser_history_bytes','mobile_history_bytes')}

def effective(measured,policy):
    p=operational(policy)
    if type(measured) is not int or not 0<=measured<=86400:raise ValueError('Invalid measured capacity')
    return 0 if p['shutdown'] else min(measured,p['daily_seconds'])*MODES[p['mode']]//100

def lane_allowed(policy,lane):
    p=operational(policy)
    return lane in LANES and not p['shutdown'] and p['mode']!='essential_only' and p['daily_seconds']>0 and lane!='free_promo'

def queue_slot(expiries,now,limit):
    if type(limit) is not int or not 0<=limit<=8 or len(expiries)!=8:raise ValueError('Invalid queue state')
    if any(type(x) is not int or x<0 for x in expiries):raise ValueError('Invalid queue lease')
    if sum(x>now for x in expiries)>=limit:return None
    return next((i for i,x in enumerate(expiries) if x<=now),None)


def reserve_lanes(safe,used,master,lane,amount):
    from .ai_quota_rules_m25b import lane_allocation
    if lane not in LANES or set(used)!=set(LANES) or any(type(x) is not int or x<0 for x in [master,*used.values(),amount,safe]) or not 1<=safe<=86400 or amount<1:raise ValueError('Invalid reservation state')
    if sum(used.values())>master:raise ValueError('Master under-reports lanes')
    legacy=master-sum(used.values())
    allocation=safe-used['free_promo']-used['career_discovery'] if lane=='paid_academic' else lane_allocation(safe,lane)
    consumed=used[lane]+(legacy if lane=='paid_academic' else 0)
    if master+amount>safe or consumed+amount>allocation:return None
    return allocation,master+amount,used[lane]+amount

# M35C: targets are deliberately separate from the operational quota object.
# Publishing targets is not permission to activate them. Existing callers and
# offline signed grants still receive the exact operational schema above.
TARGET_REVISION='R247-INT1-M50C'
TARGET_DEFAULT={'core_plus':500,'plus_daily':5,'plus_monthly':100,
                'profile_seconds':{'simple':5,'standard':15,'advanced':30,'complex':60}}


def validated_targets(raw):
    from .adaptive_compute_rules_m35a import PROFILES,FALLBACK
    if type(raw) is not dict or set(raw)!=set(TARGET_DEFAULT):raise ValueError('Complete proposed capacity targets required')
    for key,minimum in (('core_plus',150),('plus_daily',0),('plus_monthly',0)):
        if type(raw[key]) is not int or not minimum<=raw[key]<=TARGET_DEFAULT[key]:raise ValueError('Invalid proposed '+key)
    if raw['plus_daily']>raw['plus_monthly']:raise ValueError('Invalid proposed allowance relation')
    profiles=raw['profile_seconds']
    if type(profiles) is not dict or set(profiles)!=set(PROFILES):raise ValueError('Complete reservation profiles required')
    if any(type(v) is not int or not (PROFILES[k][0]<=v<=PROFILES[k][1] or v==FALLBACK) for k,v in profiles.items()):raise ValueError('Invalid reservation profile')
    ordered=[profiles[k] for k in PROFILES]
    if ordered!=sorted(ordered):raise ValueError('Reservation profiles must be monotonic')
    return {**raw,'profile_seconds':dict(profiles)}


def stored_targets(raw, revision=None):
    """Supersede historical proposed allowances, retaining valid profile tuning.
    No active policy or historical event is changed. New writes carry a version;
    missing/unknown versions never activate a target.
    """
    if revision == TARGET_REVISION:
        return validated_targets(raw)
    if revision is not None:
        raise ValueError('Unknown proposed allowance revision')
    if raw is None:
        return validated_targets(TARGET_DEFAULT)
    if type(raw) is not dict or set(raw)!=set(TARGET_DEFAULT):
        raise ValueError('Invalid historical targets')
    # Old proposal was 300/25/500. Keep only its independent calibrated profiles.
    return validated_targets({**TARGET_DEFAULT,'profile_seconds':raw['profile_seconds']})


def conservative_profile(profile,calibrated,targets):
    """Owner may reserve MORE, never undercut independently accepted evidence."""
    from .adaptive_compute_rules_m35a import PROFILES,FALLBACK
    targets=validated_targets(targets)
    if profile not in PROFILES:raise ValueError('Unknown reservation profile')
    if calibrated is None:return FALLBACK
    if type(calibrated) is not int or not (PROFILES[profile][0]<=calibrated<=PROFILES[profile][1] or calibrated==FALLBACK):raise ValueError('Invalid calibrated profile')
    return max(calibrated,targets['profile_seconds'][profile])


def activation_limits(raw):
    """Validate only the explicit activated ceilings, not a proposed policy."""
    if type(raw) is not dict or set(raw)!={'core_plus','plus_daily','plus_monthly'}:
        raise ValueError('Invalid activated allowance ceilings')
    limits=validated_targets({**TARGET_DEFAULT,**raw})
    return {k:limits[k] for k in raw}


def operational(raw):
    # Read-only helpers consume already-authorized DB policy; this validation
    # never authorizes publishing a raised quota. Historic 10/200 remains valid.
    if type(raw) is dict and type(raw.get('core_plus')) is int and raw['core_plus']>CHAT_MAX['core_plus']:
        return validated(raw,activated={k:TARGET_DEFAULT[k] for k in ('core_plus','plus_daily','plus_monthly')})
    return validated(raw)


def activated_policy(active, targets):
    targets=validated_targets(targets)
    ceilings={k:targets[k] for k in ('core_plus','plus_daily','plus_monthly')}
    return validated({**operational(active),**ceilings},activated=ceilings),ceilings


def validate_activation_attestation(record, *, commit, target_hash, calibration_hash, review_hash, now):
    from datetime import datetime,timedelta
    if type(record) is not dict or set(record)!={'schema','commit','unit','source_closed','owner_authorized','target_sha256','calibration_sha256','model_review_sha256','reviewed_at','expires_at'}:
        raise ValueError('Complete protected M50C activation evidence required')
    if type(record['schema']) is not int or record['schema']!=1 or record['unit']!='M50C' or record['source_closed'] is not True or record['owner_authorized'] is not True:
        raise ValueError('M50C source closure and owner approval required')
    if (record['commit'],record['target_sha256'],record['calibration_sha256'],record['model_review_sha256'])!=(commit,target_hash,calibration_hash,review_hash):
        raise ValueError('Activation evidence no longer matches the reviewed release')
    if any(type(v) is not str or not __import__('re').fullmatch(r'[0-9a-f]{64}',v) for v in (target_hash,calibration_hash,review_hash)) or not __import__('re').fullmatch(r'[0-9a-f]{40}',commit or ''):
        raise ValueError('Invalid evidence identity')
    if any(type(record[k]) is not str for k in ('reviewed_at','expires_at')):raise ValueError('Invalid activation review dates')
    start=datetime.fromisoformat(record['reviewed_at'].replace('Z','+00:00'))
    end=datetime.fromisoformat(record['expires_at'].replace('Z','+00:00'))
    if start.utcoffset() is None or end.utcoffset() is None or not start<=now<end<=start+timedelta(days=7):
        raise ValueError('Activation evidence expired or invalid')
    return True


def offline_core_lane(certificate):
    # Attribution only: caller has already verified the device/session and read
    # the existing server-issued certificate from the locked grant row.
    import json,base64
    try:
        if not isinstance(certificate,str) or len(certificate)>8192:return None
        encoded=certificate.split('.')[0]
        scope=json.loads(base64.urlsafe_b64decode(encoded+'='*(-len(encoded)%4)))['scope']
        if not isinstance(scope,list) or 'quota:ai_core' not in scope:return None
        tiers=[x for x in scope if isinstance(x,str) and x.startswith('quota-tier:')]
        return {'quota-tier:plus':'paid_academic','quota-tier:free':'free_promo'}.get(tiers[0]) if len(tiers)==1 else None
    except (ValueError,TypeError,KeyError,IndexError):return None
