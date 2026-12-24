"""Manual renewal reminder cadence; never authorizes a payment."""
from datetime import timedelta
from urllib.parse import urlsplit


def reminder_kind(now, paid_until, trial_end, *, academic_access, complimentary):
    from cwic.subscription_rules055i import aware_datetime, latest_expiry
    if complimentary or aware_datetime(now) is None:return None
    paid_until,trial_end=map(aware_datetime,(paid_until,trial_end))
    expiry=latest_expiry(paid_until,trial_end)
    if expiry is None:return None
    if paid_until and paid_until==expiry and now<expiry<=now+timedelta(days=2):return 'upcoming'
    if academic_access or expiry>=now:return None
    days=(now-expiry).days
    if days in (0,1,2,6,13) or (days>=14 and (days-13)%14==0):
        return 'paid_expired' if paid_until==expiry else 'trial_expired'
    return None


def reminder_for_user(user, now):
    # Use one explicit clock and canonical access snapshot at claim/delivery time.
    from cwic.subscription_rules055i import snapshot
    state = snapshot(user, now)
    if state['state'] in ('unverified', 'lifetime', 'complimentary', 'sponsored'):
        return None
    from cwic.subscription_rules055i import current_expiry, trial_expiry
    if current_expiry(getattr(user,'google_paid_until',None),now):return None
    # A valid sponsorship may overlap a personal paid period; do not send renewal marketing.
    if current_expiry(getattr(user,'sponsored_until',None),now):
        if not hasattr(user,'_meta'):
            return None
        from .sponsored_access_r100 import current_end
        if current_expiry(current_end(user,now),now):return None
    personal_end = user.paid_until
    if current_expiry(personal_end, now) and hasattr(user, '_meta'):
        from cwic.entitlement_reconcile056 import current_personal_payment_end
        personal_end = current_personal_payment_end(user, now)
        # Unknown coverage has no trustworthy reminder date. Do not market a
        # raw future expiry after a confirmed refund.
        if personal_end is None:
            return None
    return reminder_kind(now, personal_end, trial_expiry(user),
                         academic_access=state['academic_access'], complimentary=False)


def public_origin(value):
    if not isinstance(value,str) or any(ord(c)<33 or ord(c)==127 for c in value) or '\\' in value:return None
    try:
        u=urlsplit(value)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ('','/') or u.port not in (None,443):return None
        return value.rstrip('/')
    except ValueError:return None


def purchase_provider_ready(paystack_ready, opay_live_ready):
    return paystack_ready is True or opay_live_ready is True

def reminder_purchase_ready(user, quote):
    from .opay_live_m51a import available
    from .commercial_m01 import intro_eligible, pending_checkout
    from .models import CommerceRenewalM01
    # Do not solicit another payment while a reservation or uncertain mandate is open.
    if pending_checkout(user) or CommerceRenewalM01.objects.filter(user=user).exclude(state='cancelled').exclude(state='active',receipt__sandbox=False).exists():
        return False
    amount=quote['intro_ngn'] if intro_eligible(user,policy={'intro_enabled':quote['intro_enabled']}) else quote['monthly_ngn']
    return purchase_provider_ready(quote['paystack_ready'], available(user, amount*100))
