"""Fail-closed public launch profile. Pure configuration checks, not approval."""
from urllib.parse import urlsplit
import ipaddress

REQUIRED_SWITCHES = ('CWIC_CANDIDATE_ENABLED','CW_OPPORTUNITIES_ENABLED','CW_TRUST_ENABLED','CW_TRUST_REQUIRED','CW_REQUEST_PROOF_REQUIRED','CW_OWNER_MFA_REQUIRED','CW_TRIAL_IDENTITY_ENABLED','CW_SUBSCRIPTION_STRICT','CW_SUBSCRIPTION_PROVIDER_ONLY')
DISABLED_SWITCHES = ('CW_PAYMENTS_ENABLED','CW_COMMERCE_SANDBOX','CW_GOOGLE_BILLING_SANDBOX','CW_GOOGLE_RTDN_SANDBOX','CW_SUBSCRIPTION_EXTERNAL_CHECKOUT','CW_PAYSTACK_LIVE_CHECKOUT','CW_PAYSTACK_LIVE_RENEWALS','CW_GOOGLE_BILLING_LIVE','CW_GOOGLE_RTDN_LIVE','CW_GOOGLE_SETTLEMENT_ENABLED','CW_GOOGLE_PROMOTIONS_ENABLED','CW_PAYOUT_BANK_RESOLVE_ENABLED','CW_STUDENT_WITHDRAWALS_ENABLED','CW_M15_COMMERCIAL_POSTING_ENABLED','CW_M10_PROVIDER_WRITES_ENABLED','CW_M15_PROMOTIONS_ENABLED','CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED','CW_M14_FINANCIAL_CORE_ENABLED','CW_M13_PERSONAL_POLICY_ENABLED','CW_SPONSORSHIP_ENABLED','CW_RETENTION_PUSH_ENABLED')

def public_origin(value):
    try:
        u=urlsplit(value)
        if not isinstance(value,str) or u.scheme!='https' or not u.hostname or '.' not in u.hostname or u.username or u.password or u.port not in (None,443) or u.path not in ('','/') or u.query or u.fragment or u.hostname.endswith(('.invalid','.local','.localhost','.test','.example')):return False
        try: return ipaddress.ip_address(u.hostname).is_global
        except ValueError: return True
    except (ValueError,TypeError,AttributeError):return False

def blockers(env):
    errors=[]
    if env.get('CW_LAUNCH_PROFILE')!='free_first':errors.append('CW_LAUNCH_PROFILE must be free_first for this candidate')
    for flag in REQUIRED_SWITCHES:
        if env.get(flag)!='1':errors.append(flag+' must be 1')
    for flag in DISABLED_SWITCHES:
        if env.get(flag,'0')!='0':errors.append(flag+' must remain 0 until separately accepted')
    if env.get('CW_STUDENT_CASH_REFERRALS','disabled')!='disabled':errors.append('Student cash referral activation requires separate approval')
    if env.get('CW_TRUST_DISTRIBUTION','store')!='store':errors.append('Store distribution required for Play launch')
    for key in ('CAMPUS_WALK_PUBLIC_URL','FRONTEND_URL'):
        if not public_origin(env.get(key,'')):errors.append(key+' must be a public HTTPS origin')
    return errors

def validate_launch(env):
    errors=blockers(env)
    if errors:raise ValueError('; '.join(errors))
