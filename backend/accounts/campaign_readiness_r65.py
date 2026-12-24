"""Read-only financial activation diagnostics. Never expose secrets or enable gates."""
from django.conf import settings
from .business_m09 import current
from .financial_core_m14 import PROGRAMMES
from .policy_invalidation_m09_r33 import programme_ready
from .personal_policy_m13 import available,latest
from .withdrawals_m01 import enabled as withdrawal_enabled
from .sponsorship_m05 import enabled as sponsor_enabled


def readiness():
    from .campaign_checkout_r66 import enabled as commercial_checkout_enabled
    from .group_f_r75 import activation_ready
    policy,_=current();personal=latest()
    security=not settings.DEBUG and all(getattr(settings,k,False) for k in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED'))
    rows=[('Group F exact release acceptance',activation_ready()),('Effective business policy',bool(policy)),('Security prerequisites',security),('Personally paid referral gate',security and getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled') in ('all','plus')),
        ('Personal commission policy',bool(available() and personal and policy and personal.policy_id==policy.pk)),('Financial core gate',security and getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False)),('Withdrawal safeguards',bool(withdrawal_enabled())),('Sponsored memberships',bool(sponsor_enabled())),('Commercial posting',security and getattr(settings,'CW_M15_COMMERCIAL_POSTING_ENABLED',False)),('Provider configuration writes',security and getattr(settings,'CW_M10_PROVIDER_WRITES_ENABLED',False))]
    rows.extend([
        ('Paystack live checkout configured',bool(security and getattr(settings,'CW_PAYSTACK_LIVE_CHECKOUT',False) and getattr(settings,'CW_PAYSTACK_MONTHLY_LIVE_PLAN','') and getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'))),
        ('Commercial Paystack checkout configured',commercial_checkout_enabled()),
        ('Paystack live renewal configured',bool(security and getattr(settings,'CW_PAYSTACK_LIVE_RENEWALS',False))),
        ('Google live billing and settlement configured',bool(security and getattr(settings,'CW_GOOGLE_BILLING_LIVE',False) and getattr(settings,'CW_GOOGLE_RTDN_LIVE',False) and getattr(settings,'CW_GOOGLE_SETTLEMENT_ENABLED',False))),
        ('Sponsorship installments configured',bool(sponsor_enabled() and getattr(settings,'CW_M15_SPONSOR_INSTALLMENTS_ENABLED',False))),
    ])
    rows.extend((name.replace('_',' ').capitalize()+' activation',bool(security and getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False) and programme_ready(name))) for name in sorted(PROGRAMMES))
    return [{'name':name,'ready':ready} for name,ready in rows]
