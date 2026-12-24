"""Atomic source-to-journal integration for newly verified payments."""
from django.db import transaction
from .finance_math051 import kobo
from .services import post_journal,record_event

@transaction.atomic
def post_verified_payment(payment):
    from accounts.payment_guard034 import is_opay_reference
    if is_opay_reference(payment.external_reference):
        from accounts.opay_live_m51a import require_live_evidence
        require_live_evidence(payment)
    if not payment.verified or not payment.verified_at:raise ValueError('Payment not verified')
    n=kobo(payment.amount_ngn)
    if n:
        post_journal(reference=f'receipt:{payment.pk}',occurred_at=payment.verified_at,description='Verified subscription; settlement not independently matched',lines=[('provider_clearing',n,0),('deferred_revenue',0,n)])
    from accounts.models import ReferralReward
    for r in ReferralReward.objects.filter(payment=payment,amount_ngn__gt=0):
        n=kobo(r.amount_ngn)
        post_journal(reference=f'reward:{r.pk}',occurred_at=r.created_at,description='Recorded referral commission',lines=[('commission_expense',n,0),('partner_payable',0,n)])

    record_event(key=f'finance:payment_verified:{payment.pk}',kind='finance.payment_verified',payload={'payment_id':payment.pk,'account':str(payment.user_id),'amount_kobo':kobo(payment.amount_ngn)})
