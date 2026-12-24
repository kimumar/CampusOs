"""Personal paid access must be backed by a current live provider record.
Do not infer personally paid membership from a complimentary, trial or sponsor grant.
"""
from django.utils import timezone
from django.db.models import F
from django.core.exceptions import ObjectDoesNotExist
from .models import CommerceReceiptM01, GoogleOrderM01
from cwic.models import PaymentReversal055k


def personally_paid(user, now=None):
    now=now or timezone.now()
    if not user.is_active or not user.email_verified or user.is_staff or user.is_superuser:
        return False
    if user.paid_until and user.paid_until>now:
        receipts=CommerceReceiptM01.objects.filter(user=user,provider='paystack',sandbox=False,state='verified',expires_at__gt=now,
            payment__user=user,payment__verified=True,payment__plan='monthly',payment__service_starts_at__lte=now,
            payment__service_ends_at__gt=now,payment__external_reference=F('reference'),amount_kobo=F('payment__amount_ngn')*100).select_related('payment')
        for receipt in receipts[:20]:
            if not PaymentReversal055k.objects.filter(payment=receipt.payment).exists():
                return True
    if user.google_paid_until and user.google_paid_until>now:
        orders=GoogleOrderM01.objects.filter(purchase__receipt__user=user,purchase__receipt__sandbox=False,
            purchase__receipt__provider='google',state='PROCESSED',refund_kobo=0,amount_kobo__gt=0,
            service_start__lte=now,service_end__gt=now,reconciled_at__isnull=False)
        from .google_promotion_r45 import funded_for
        for order in orders[:20]:
            try:
                if not funded_for(order):return True
            except (ValueError, ObjectDoesNotExist):
                continue
    return False


def qualifying_referrer(user, binding, mode):
    """Legacy all-mode is only a development fixture; live ordinary referrals
    require a personally paid membership in both historical enabled modes.
    Frozen ambassador bindings retain the separate complimentary benefit.
    """
    from django.conf import settings
    if mode not in ('all','plus') or not user.is_active or not user.email_verified or user.is_staff or user.is_superuser:
        return False
    if mode=='all' and settings.DEBUG:return True
    if binding and binding.kind=='ambassador' and user.has_complimentary_access:return True
    return personally_paid(user)
