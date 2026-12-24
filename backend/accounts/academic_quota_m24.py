"""Account-serialized metering of server-backed academic operations."""
import hashlib,json
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .academic_quota_rules_m24 import CATALOGUE, defaults, validate, window, permits, personal_challenge_cutoff
from .models import AcademicQuotaPolicyM24, AcademicUsageM24, StudentUser, CampusBusinessSettings

class QuotaExceeded(ValueError):pass
class QuotaWindowChanged(ValueError):pass

def current():
    row=AcademicQuotaPolicyM24.objects.order_by('-pk').first()
    return (row.pk,validate(row.configuration)) if row else (0,defaults())

def snapshot():
    revision,config=current()
    return {'revision':revision,'limits':config,'periods':{k:v[1] for k,v in CATALOGUE.items()}}

@transaction.atomic
def publish(actor, expected, values, reason):
    if not actor.is_active or not actor.is_staff or not actor.is_superuser:raise PermissionError('Owner required')
    values=validate(values)
    if type(expected) is not int or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Invalid publication')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    revision,_=current()
    if revision!=expected:raise ValueError('Quota policy changed; reload first')
    return AcademicQuotaPolicyM24.objects.create(configuration=values,actor=actor,reason=reason.strip())

@transaction.atomic
def consume(user, feature, payload, amount=1, now=None, required_feature=None, expected_window=None):
    if type(amount) is not int or amount<1:raise ValueError('Invalid usage amount')
    locked=StudentUser.objects.select_for_update().get(pk=user.pk)
    now=now or timezone.now()
    start,end=window(feature,now)
    if expected_window is not None and str(start)!=expected_window:raise QuotaWindowChanged('Allowance window reset')
    from cwic.access056 import decisions
    state=decisions(locked,now)
    if not state['features'].get('academics'):raise PermissionError('Academic access unavailable')
    if required_feature:
        from cwic.access056 import allowed
        from .remote_enforcement_m11_r36 import pending_required
        if not allowed(locked,required_feature,now) or pending_required(locked,{'terms','privacy'}):raise PermissionError('Academic access unavailable')
    if state['paid_access']:return {'limited':False,'remaining':None}
    _,config=current();limit=config[feature]
    # Content-keyed idempotency scoped to this quota window. A repeated identical
    # successful calculation returns the same allowance without charging again.
    operation=hashlib.sha256(json.dumps([str(start),feature,payload],sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
    records=AcademicUsageM24.objects.filter(user=locked,feature=feature,window_start=start)
    used=records.aggregate(n=Sum('amount'))['n'] or 0
    prior=records.filter(operation=operation).first()
    if prior:
        if prior.amount!=amount:raise ValueError('Operation amount changed')
        return {'limited':True,'remaining':max(0,limit-used),'reset_date':str(end)}
    if not permits(limit,used,amount):raise QuotaExceeded(f'Your Free allowance has been used. Resets {end} (Lagos time). Existing work remains available.')
    AcademicUsageM24.objects.create(user=locked,feature=feature,window_start=start,operation=operation,amount=amount)
    return {'limited':True,'remaining':limit-used-amount,'reset_date':str(end)}

# Active objects use the existing account-serialized usage table with a
# separate non-periodic namespace. No academic content is uploaded.
from datetime import date, timedelta
ACTIVE_WINDOW = date(1970, 1, 1)
CHALLENGE_DAYS = {'consistency': 7, 'comeback': 30, 'hours': 90}

@transaction.atomic
def active_slot(user, feature, identifier, *, release=False, now=None):
    if feature not in {'saved_cgpa_scenarios', 'active_challenges'}:
        raise ValueError('Invalid active allowance')
    if feature == 'active_challenges' and identifier not in CHALLENGE_DAYS:
        raise ValueError('Unknown personal challenge')
    locked = StudentUser.objects.select_for_update().get(pk=user.pk)
    now = now or timezone.now()
    operation = hashlib.sha256(identifier.encode()).hexdigest()
    rows = AcademicUsageM24.objects.filter(user=locked, feature=feature, window_start=ACTIVE_WINDOW)
    if release:
        if feature == 'active_challenges':
            # Personal challenge completion has no cash or entitlement effect.
            # Keep a closed marker until the original time window ends.
            rows.filter(operation=operation).update(amount=0)
        else:
            rows.filter(operation=operation).delete()
        return {'released': True}
    from cwic.access056 import decisions
    state = decisions(locked, now)
    from cwic.access056 import allowed
    from .remote_enforcement_m11_r36 import pending_required
    if not state['features'].get('academics') or not allowed(locked,'challenges' if feature=='active_challenges' else 'cgpa',now) or pending_required(locked,{'terms','privacy'}):
        raise PermissionError('Academic access unavailable')
    if feature == 'active_challenges':
        for name, duration in CHALLENGE_DAYS.items():
            key = hashlib.sha256(name.encode()).hexdigest()
            rows.filter(operation=key, created_at__lt=personal_challenge_cutoff(now,duration)).delete()
    prior = rows.filter(operation=operation).first()
    if prior:
        return {'reserved': True, 'created_at': prior.created_at.isoformat(), 'closed': prior.amount==0}
    _, config = current()
    if not state['paid_access'] and rows.filter(amount__gt=0).count() >= config[feature]:
        raise QuotaExceeded('Your Free active allowance is full. Existing records remain available.')
    row = AcademicUsageM24.objects.create(user=locked, feature=feature, window_start=ACTIVE_WINDOW, operation=operation, amount=1)
    return {'reserved': True, 'created_at': row.created_at.isoformat()}


@transaction.atomic
def release_saved_reservation(user, handle):
    """Release an account-owned saved-item slot, not a time-based offline pack.

    A lost device may retain a private historical copy. Releasing its slot
    never deletes that copy, refunds consumed units or grants paid access.
    """
    if not isinstance(handle, str) or len(handle) != 64 or any(c not in '0123456789abcdef' for c in handle):
        raise ValueError('Invalid reservation')
    locked = StudentUser.objects.select_for_update().get(pk=user.pk)
    AcademicUsageM24.objects.filter(user=locked, feature='saved_cgpa_scenarios',
        window_start=ACTIVE_WINDOW, operation=handle).delete()
    return {'released': True}


@transaction.atomic
def reconcile_personal_challenges(user, starts, now=None):
    """Import still-active legacy personal challenges once, preserving original dates.

    Client-provided dates are only private goal metadata; they never qualify
    for rewards, institutional evidence, membership or monetary benefits.
    Existing server records always win. Expired/overflow history remains local.
    """
    from datetime import datetime, time
    from zoneinfo import ZoneInfo
    now = now or timezone.now()
    local_day = now.astimezone(ZoneInfo('Africa/Lagos')).date()
    if not isinstance(starts, dict) or set(starts) - set(CHALLENGE_DAYS):
        raise ValueError('Invalid personal challenges')
    parsed = {}
    for key, value in starts.items():
        if not isinstance(value, str):
            raise ValueError('Invalid start date')
        begin = date.fromisoformat(value)
        if begin.isoformat() != value or begin > local_day:
            raise ValueError('Invalid start date')
        parsed[key] = begin
    locked = StudentUser.objects.select_for_update().get(pk=user.pk)
    from cwic.access056 import decisions
    state = decisions(locked, now)
    if not state['features'].get('academics'):
        raise PermissionError('Academic access unavailable')
    rows = AcademicUsageM24.objects.filter(user=locked, feature='active_challenges', window_start=ACTIVE_WINDOW)
    keys = {name: hashlib.sha256(name.encode()).hexdigest() for name in CHALLENGE_DAYS}
    # Expired markers do not count; they are removed only by canonical cleanup.
    for name, duration in CHALLENGE_DAYS.items():
        rows.filter(operation=keys[name], created_at__lt=personal_challenge_cutoff(now,duration)).delete()
    existing = {row.operation:row for row in rows}
    count = sum(row.amount > 0 for row in existing.values())
    _, config = current()
    result = {}
    for name in sorted(parsed, key=lambda name:(parsed[name], name)):
        begin = parsed[name]
        if keys[name] in existing:
            continue
        if local_day >= begin+timedelta(days=CHALLENGE_DAYS[name]):
            result[name] = {'status':'history'}
            continue
        active = state['paid_access'] or count < config['active_challenges']
        row = AcademicUsageM24.objects.create(user=locked,feature='active_challenges',window_start=ACTIVE_WINDOW,operation=keys[name],amount=int(active))
        original = datetime.combine(begin,time.min,tzinfo=ZoneInfo('Africa/Lagos'))
        AcademicUsageM24.objects.filter(pk=row.pk).update(created_at=original)
        row.created_at=original
        existing[keys[name]]=row
        count+=int(active)
    for name, key in keys.items():
        row=existing.get(key)
        if row is not None:
            result[name]={'status':'active' if row.amount>0 else 'closed','created_at':row.created_at.isoformat()}
    return {'challenges':result}


def inspect_saved_scenarios(user, identifiers):
    """Return only the caller's currently registered opaque scenario IDs."""
    if not isinstance(identifiers,list) or len(identifiers)>1000:
        raise ValueError('Invalid saved records')
    import uuid
    if any(not isinstance(x,str) or str(uuid.UUID(x))!=x for x in identifiers):
        raise ValueError('Invalid saved record')
    keys={hashlib.sha256(x.encode()).hexdigest():x for x in identifiers}
    found=AcademicUsageM24.objects.filter(user=user,feature='saved_cgpa_scenarios',window_start=ACTIVE_WINDOW,amount__gt=0,operation__in=keys).values_list('operation',flat=True)
    return {'active':[keys[key] for key in found]}


def usage_snapshot(user, now=None):
    now = now or timezone.now()
    from cwic.access056 import decisions
    state = decisions(user, now)
    revision, config = current()
    data = {}
    for feature, (_, period) in CATALOGUE.items():
        if period not in {'day','week','month'}:
            continue
        start, end = window(feature, now)
        used = AcademicUsageM24.objects.filter(user=user, feature=feature, window_start=start).aggregate(n=Sum('amount'))['n'] or 0
        data[feature] = {'used': used, 'limit': None if state['paid_access'] else config[feature], 'remaining': None if state['paid_access'] else max(0, config[feature]-used), 'reset_date': str(end), 'window_start': str(start)}
    slots = AcademicUsageM24.objects.filter(user=user, feature='saved_cgpa_scenarios', window_start=ACTIVE_WINDOW, amount__gt=0).order_by('created_at','pk')
    from cwic.collaboration import session_quota
    collaboration=session_quota(user,now)
    data['collaboration']={**collaboration,'reset_date':None,'window_start':None,'period':'rolling_week'}
    data['saved_cgpa_scenarios']={'used':slots.count(),'limit':None if state['paid_access'] else config['saved_cgpa_scenarios'],'remaining':None if state['paid_access'] else max(0,config['saved_cgpa_scenarios']-slots.count()),'period':'active'}
    challenge_rows=AcademicUsageM24.objects.filter(user=user,feature='active_challenges',window_start=ACTIVE_WINDOW,amount__gt=0)
    count=sum(challenge_rows.filter(operation=hashlib.sha256(name.encode()).hexdigest(),created_at__gte=personal_challenge_cutoff(now,duration)).count() for name,duration in CHALLENGE_DAYS.items())
    data['active_challenges']={'used':count,'limit':None if state['paid_access'] else config['active_challenges'],'remaining':None if state['paid_access'] else max(0,config['active_challenges']-count),'period':'active'}
    for key in ('collaboration_minutes','insight_history_days','study_templates'):
        data[key]={'limit':None if state['paid_access'] else config[key],'period':CATALOGUE[key][1]}
    return {'revision':revision, 'unlimited':state['paid_access'], 'features':data,
            'saved_scenarios': [{'handle':row.operation,'created_at':row.created_at.isoformat()} for row in slots],
            'saved_scenario_limit': None if state['paid_access'] else config['saved_cgpa_scenarios']}
