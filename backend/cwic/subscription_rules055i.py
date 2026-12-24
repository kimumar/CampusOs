"""Deterministic subscription decisions shared by Trust, billing and access APIs."""
from datetime import datetime, timedelta
from .feature_catalogue056 import tier_features
from accounts.pricing_m09_r30 import INTRO_KOBO, MONTHLY_KOBO
FREE=tier_features('free')
PREMIUM=tier_features('academic')
PAID_ONLY=tier_features('paid')
FEATURES=FREE|PREMIUM|PAID_ONLY
APPROVED={'monthly_intro_price_ngn':INTRO_KOBO//100,'monthly_price_ngn':MONTHLY_KOBO//100,'quarterly_price_ngn':3000,'trial_days':3,'offline_hours':48}

def aware_datetime(value):
    """Treat malformed or naive entitlement timestamps as absent, not valid grants."""
    if not isinstance(value, datetime):
        return None
    try:
        return value if value.utcoffset() is not None else None
    except (ValueError, TypeError, OverflowError):
        return None


def current_expiry(value, now):
    value, now = aware_datetime(value), aware_datetime(now)
    return bool(value is not None and now is not None and value > now)


def trial_expiry(user):
    explicit = getattr(user, 'trial_expires_at', None)
    if explicit is not None:
        return aware_datetime(explicit)
    start = aware_datetime(getattr(user, 'trial_started_at', None))
    days = getattr(user, 'trial_duration_days', None)
    if start is None or type(days) is not int or days < 1:
        return None
    try:
        return start + timedelta(days=days)
    except OverflowError:
        return None


def latest_expiry(*values):
    return max((d for d in map(aware_datetime, values) if d is not None), default=None)


def snapshot(user,now):
    verified=bool(user and user.is_authenticated and user.is_active and user.email_verified and aware_datetime(now) is not None)
    if not verified:
        return {'state':'unverified','paid_access':False,'academic_access':False,'expires_at':None,'paid_expires_at':None,'lifetime':False,'features':{f:False for f in sorted(FEATURES)}}
    lifetime=bool(user.complimentary_lifetime)
    personal_end=aware_datetime(user.paid_until)
    if current_expiry(personal_end,now) and hasattr(user,'_meta'):
        from .entitlement_reconcile056 import current_personal_payment_end
        personal_end=current_personal_payment_end(user,now)
    paid_until=latest_expiry(personal_end,getattr(user,'google_paid_until',None))
    paid=current_expiry(paid_until,now)
    courtesy_end=latest_expiry(user.complimentary_until,getattr(user,'ambassador_until',None))
    courtesy=current_expiry(courtesy_end,now)
    trial_end=trial_expiry(user)
    raw_start=getattr(user,'trial_started_at',None)
    start=aware_datetime(raw_start)
    trial=bool(current_expiry(trial_end,now) and (raw_start is None or (start is not None and start<=now)))
    sponsor_end=aware_datetime(getattr(user,'sponsored_until',None))
    if current_expiry(sponsor_end,now) and hasattr(user, '_meta'):
        from accounts.sponsored_access_r100 import current_end
        sponsor_end=aware_datetime(current_end(user, now))
    sponsored=current_expiry(sponsor_end,now)
    full=lifetime or paid or courtesy or sponsored
    ends=[d for d,active in ((paid_until,paid),(courtesy_end,courtesy),(trial_end,trial),(sponsor_end,sponsored)) if active]
    paid_ends=[d for d,active in ((paid_until,paid),(courtesy_end,courtesy),(sponsor_end,sponsored)) if active]
    state='lifetime' if lifetime else 'complimentary' if courtesy else 'paid' if paid else 'sponsored' if sponsored else 'trial' if trial else 'expired' if (paid_until or aware_datetime(user.paid_until) or courtesy_end or trial_end or sponsor_end) else 'no_trial'
    return {'state':state,'paid_access':full,'academic_access':full or trial,'expires_at':None if lifetime else max(ends,default=None),'paid_expires_at':None if lifetime else max(paid_ends,default=None),'lifetime':lifetime,'features':{f:f in FREE or (f in PREMIUM and (full or trial)) or (f in PAID_ONLY and full) for f in sorted(FEATURES)}}

def access(user,feature,now):
    return snapshot(user,now)['features'].get(feature,False)

def offline_hours(configured,*,signed):
    cap=48 if signed else 24
    if type(configured) is not int or configured<1:return 0
    return min(configured,cap)

def validate_policy(values):
    if set(values)!=set(APPROVED):raise ValueError('Complete subscription policy required')
    for field in ('monthly_intro_price_ngn','monthly_price_ngn','quarterly_price_ngn'):
        if type(values[field]) is not int or not 1<=values[field]<=1000000:raise ValueError('Invalid price')
    if type(values['trial_days']) is not int or not 1<=values['trial_days']<=30:raise ValueError('Invalid trial duration')
    if type(values['offline_hours']) is not int or not 1<=values['offline_hours']<=48:raise ValueError('Invalid offline duration')
    return dict(values)
