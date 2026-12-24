"""Security changes that invalidate offline authorization and trusted sessions."""
SESSION_FIELDS=frozenset({'password','email','email_verified','is_active','is_staff','is_superuser'})
ENTITLEMENT_FIELDS=SESSION_FIELDS|frozenset({'paid_until','google_paid_until','sponsored_until','ambassador_until','complimentary_until','complimentary_lifetime','trial_started_at','trial_duration_days','trial_expires_at'})

def changed_fields(before,after,fields=None):
    selected=ENTITLEMENT_FIELDS if fields is None else ENTITLEMENT_FIELDS.intersection(fields)
    return frozenset(k for k in selected if before.get(k)!=after.get(k))

def fresh_pending(pending,*,uid,generation,now):
    return (isinstance(pending,dict) and pending.get('uid')==str(uid) and pending.get('generation')==str(generation)
            and type(pending.get('at')) is int and 0<=now-pending['at']<=300
            and type(pending.get('failures')) is int and 0<=pending['failures']<5)
