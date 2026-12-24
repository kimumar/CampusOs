"""Explicit service transitions; no monetary entitlement is inferred."""
from datetime import timedelta

TRANSITIONS={'activate':{'accepted'},'suspend':{'active'},'reinstate':{'suspended'},'renew':{'active'},'end':{'invited','accepted','active','suspended','ended'}}

def next_state(state,action,now,until=None):
    if action not in TRANSITIONS or state not in TRANSITIONS[action]:raise ValueError('Invalid appointment transition')
    if action in ('activate','reinstate','renew'):
        if until is None or until.utcoffset() is None or now.utcoffset() is None or not now<until<=now+timedelta(days=365):raise ValueError('Select a service expiry within the next 365 days')
        return 'active'
    if until is not None:raise ValueError('Expiry not applicable')
    return 'suspended' if action=='suspend' else 'ended'
