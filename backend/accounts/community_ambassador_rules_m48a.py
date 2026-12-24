"""Approved non-financial community membership; no appointment or grant logic."""
from hashlib import sha256

CONSENT_VERSION='AMB1-community-v1'
CONSENT_TEXT=('Community ambassador membership is free and voluntary. It is not a founding appointment, paid subscription, '
              'commission entitlement or promise of earnings. Use truthful product claims, obtain consent for outreach, '
              'avoid spam and protect personal information. Membership can be ended voluntarily and is subject to current institution and programme eligibility.')
CONSENT_SHA256=sha256(CONSENT_TEXT.encode()).hexdigest()

def validate_cohort(region,capacity,enabled,reason):
    if not isinstance(region,str) or not 1<=len(region.strip())<=100 or type(capacity) is not int or not 1<=capacity<=10000 or type(enabled) is not bool:
        raise ValueError('Valid region, capacity and explicit cohort state required')
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Change reason required')
    return region.strip(),capacity,enabled,reason.strip()

def validate_consent(version,digest,accepted):
    if version!=CONSENT_VERSION or digest!=CONSENT_SHA256 or accepted is not True:raise ValueError('Review and accept the exact current community code of conduct')

def membership_action(*,same_institution,enabled,state,count,capacity):
    if not same_institution or not enabled:raise ValueError('Current institution or cohort is unavailable')
    if state=='suspended':raise ValueError('Owner review required')
    if state=='active':return 'existing'
    if state is not None:raise ValueError('Invalid current membership state')
    if type(count) is not int or type(capacity) is not int or not 0<=count<capacity:raise ValueError('Community cohort capacity reached')
    return 'join'


COMMUNITY_ROLES=('lead','growth','media','partnerships','community')

def validate_lifecycle(state,action,revision,expected_revision,reason,role='',scope='',eligible=False):
    if type(expected_revision) is not int or expected_revision!=revision:raise ValueError('Membership changed; refresh')
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Reason required')
    if action=='assign':
        if state!='active' or not eligible or role not in COMMUNITY_ROLES or scope not in ('campus','department'):raise ValueError('Current eligible membership and valid role required')
        return state,role,scope
    if role or scope:raise ValueError('Unexpected role fields')
    if action=='clear' and state=='active':return state,'',''
    if action=='reinstate' and state=='suspended' and eligible:return 'active','',''
    if action=='alumni' and state in ('active','suspended'):return 'alumni','',''
    if action=='close' and state=='suspended':return 'withdrawn','',''
    raise ValueError('Invalid membership transition')


def professional_routes(state):
    """Use the existing canonical access projection; never grant a new entitlement."""
    from .closure_rules_r40 import feature_allowed
    from .remote_enforcement_rules_r36 import ACADEMIC_SWITCHES
    return {key:bool(feature_allowed(state,'account',ACADEMIC_SWITCHES) and feature_allowed(state,key,ACADEMIC_SWITCHES)) for key in ('cv','gigs','opportunities','circles')}
