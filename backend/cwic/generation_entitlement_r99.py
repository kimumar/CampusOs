"""Private generation is a separate entitlement, not the ordinary Plus projection.
The only branches are an active, verified account with an existing lifetime grant
or current independently recorded personal payment or funded sponsorship. No network calls here.
"""


def account_eligible(user):
    return bool(user and user.is_authenticated and user.is_active and user.email_verified)


def eligible(user, now=None):
    if not account_eligible(user):
        return False
    from .subscription_rules055i import aware_datetime, current_expiry
    if now is not None and aware_datetime(now) is None:
        return False
    if user.complimentary_lifetime:
        return True
    from django.db.models import F
    from django.utils import timezone
    from accounts.models import CommerceReceiptM01, GoogleOrderM01
    now = timezone.now() if now is None else now
    if aware_datetime(now) is None:
        return False
    from accounts.sponsored_access_r100 import current_end
    if current_end(user, now) is not None:
        return True
    # A paid timestamp is necessary, never proof by itself. Sandbox, courtesy,
    # trial, unmatched legacy rows and refunded periods do not qualify.
    if current_expiry(user.paid_until, now):
        receipts = CommerceReceiptM01.objects.filter(
            user=user, provider__in=('paystack','opay'), sandbox=False, state='verified',
            amount_kobo__gt=0, expires_at__gt=now,
            payment__user=user, payment__verified=True,
            payment__verified_at__isnull=False, payment__verified_at__lte=now,
            payment__amount_ngn__gt=0, payment__service_starts_at__lte=now,
            payment__service_ends_at__gt=now,
            reference=F('payment__external_reference'),
            amount_kobo=F('payment__amount_ngn') * 100,
            expires_at=F('payment__service_ends_at'),
        ).exclude(payment__reversals055k__isnull=False)
        if receipts.filter(provider='paystack').exists():
            return True
        # OPay uses the same canonical personal paid period, but independently
        # verify the live order and success proof before recognizing it. Never
        # infer entitlement from a sandbox, quote, review or paid timestamp.
        candidates=list(receipts.filter(provider='opay',payment__plan='monthly').select_related('payment').order_by('pk')[:2])
        if len(candidates)==1:
            from accounts.opay_live_m51a import require_live_evidence
            try:
                proof=require_live_evidence(candidates[0].payment)
                if proof.pk==candidates[0].pk and proof.state=='verified':return True
            except ValueError:
                pass
    if current_expiry(user.google_paid_until, now):
        return GoogleOrderM01.objects.filter(
            purchase__receipt__user=user, purchase__receipt__provider='google',
            purchase__receipt__sandbox=False,
            purchase__receipt__state__in=('SUBSCRIPTION_STATE_ACTIVE', 'SUBSCRIPTION_STATE_CANCELED', 'SUBSCRIPTION_STATE_IN_GRACE_PERIOD'),
            purchase__receipt__expires_at__gt=now, purchase__superseded_by__isnull=True,
            service_start__lte=now, service_end__gt=now, amount_kobo__gt=0,
            state='PROCESSED', refund_kobo=0,
        ).exists()
    return False
