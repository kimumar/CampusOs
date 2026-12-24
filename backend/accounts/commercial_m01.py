"""Account-scoped introduction eligibility. Never trust the client for pricing."""
from .models import SubscriptionPayment
from .commercial_rules_m01 import eligible_for_intro


def prior_paid(user):
    # Historical paid-until is evidence of earlier access even when a legacy
    # payment record is missing. Expiry does not restore introductory eligibility.
    from .models import GoogleOrderM01
    return user.paid_until is not None or getattr(user,'google_paid_until',None) is not None or SubscriptionPayment.objects.filter(user=user, verified=True).exists() or GoogleOrderM01.objects.filter(purchase__receipt__user=user,purchase__receipt__sandbox=False).exclude(state__in=['PENDING','CANCELED']).exists()


def intro_eligible(user,*,policy=None):
    if policy is None:
        from .business_m09 import current
        _,policy=current()
    if not policy['intro_enabled']:return False
    return eligible_for_intro(active=user.is_active, verified=user.email_verified,
                              complimentary=user.has_complimentary_access, prior_paid=prior_paid(user))


def pending_intro(user):
    # Unresolved older provider quotes also may represent an actual paid period.
    # Never assume failure based on timeout; require provider reconciliation.
    return SubscriptionPayment.objects.filter(user=user, verified=False, quoted_amount_ngn__isnull=False).exclude(pricing_basis='standard').exclude(checkout_resolution__in=['retryable','settled']).exists()


def unresolved_unlinked_opay(user):
    from .models import CommerceReceiptM01
    from cwic.models import DomainEvent
    from .campaign_checkout_r66 import INTENT as COMMERCIAL
    from .opay_checkout_rules_m51a import non_subscription_order_binding
    # Commercial and sponsorship receipts have no subscription payment. Do
    # not let their null expiry block unrelated student renewals forever.
    # Missing or conflicting reservations remain blocking.
    rows=list(CommerceReceiptM01.objects.filter(user=user,provider='opay',sandbox=False,payment__isnull=True).order_by('pk')[:501])
    if len(rows)>500:return True
    if not rows:return False
    events=list(DomainEvent.objects.filter(kind__in=(COMMERCIAL,'finance.opay_sponsor_intent_m51a'),payload__reference__in=[r.reference for r in rows])[:501])
    if len(events)>500:return True
    by_reference={}
    for event in events:by_reference.setdefault(event.payload['reference'],[]).append(event.payload)
    for r in rows:
        matches=by_reference.get(r.reference,[])
        if len(matches)!=1 or not non_subscription_order_binding(matches[0],reference=r.reference,account=user.pk,amount_kobo=r.amount_kobo):return True
    return False


def pending_checkout(user):
    from .checkout_reconcile_m01 import unresolved_quotes
    from .opay_checkout_m51a import pending
    return unresolved_quotes(user).filter(plan='monthly').exists() or pending_intro(user) or pending(user) or unresolved_unlinked_opay(user)


def competing_subscription(user, *, provider, own_renewal_id=None):
    """Conservative read guard; call under account lock before creating a reservation.
    Does not replace durable purchase reservations for a store-side payment.
    Unknown or cancelling recurring subscriptions are deliberately blocking.
    """
    from django.utils import timezone
    from .models import CommerceReceiptM01,CommerceRenewalM01
    from django.db.models import Q
    if provider not in ('paystack','google','opay'):raise ValueError('Unknown payment provider')
    from .sponsored_access_r100 import current_end
    now=timezone.now()
    sponsored=current_end(user,now)
    ambassador=getattr(user,'ambassador_until',None)
    if any(d and d>now for d in (sponsored,ambassador)) and own_renewal_id is None:return True
    from .opay_checkout_m51a import pending as opay_pending
    if unresolved_unlinked_opay(user) or (provider!='opay' and opay_pending(user)):return True
    agreements=CommerceRenewalM01.objects.filter(user=user).exclude(state='cancelled')
    if provider=='paystack' and own_renewal_id is not None:agreements=agreements.exclude(pk=own_renewal_id,receipt__sandbox=False)
    if agreements.exists():return True
    # A paid-but-unposted recurring invoice must not permit a switch merely
    # because its provider agreement has been cancelled.
    from .models import PaystackRenewalInvoiceM01
    unsettled=PaystackRenewalInvoiceM01.objects.filter(renewal__user=user,renewal__receipt__sandbox=False).exclude(state='posted')
    if own_renewal_id is not None:unsettled=unsettled.exclude(renewal_id=own_renewal_id)
    if unsettled.exists():return True
    from .models import GooglePurchaseReservationM01
    if provider in ('paystack','opay') and GooglePurchaseReservationM01.objects.filter(user=user,state='open').exists():return True
    if provider in ('paystack','opay') and CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=False).exclude(state__in=['SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED','SUPERSEDED']).exists():return True
    return CommerceReceiptM01.objects.filter(user=user,sandbox=False).exclude(provider='opay',payment__isnull=True).exclude(provider=provider).exclude(state__in=['SUPERSEDED','SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED']).filter(Q(expires_at__gt=timezone.now())|Q(expires_at__isnull=True)).exists()


def provider_switch_status(user):
    """Informational only: neither closes reservations nor creates a charge."""
    from django.utils import timezone
    from .models import CommerceRenewalM01,GooglePurchaseReservationM01,CommerceReceiptM01
    from .commerce_closure_rules_m01 import switching_state
    now=timezone.now()
    ps=bool(user.paid_until and user.paid_until>now)
    gp=bool(user.google_paid_until and user.google_paid_until>now)
    agreements=CommerceRenewalM01.objects.filter(user=user,receipt__sandbox=False).exclude(state='cancelled')
    uncertain=pending_checkout(user) or agreements.exclude(state='active').exists()
    store_open=GooglePurchaseReservationM01.objects.filter(user=user,state='open').exists()
    store_uncertain=CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=False).exclude(state__in=['SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED','SUPERSEDED']).exists()
    from .sponsored_access_r100 import current_end
    return switching_state(active=ps or gp or agreements.exists() or user.has_complimentary_access or bool(current_end(user,now)),uncertain=uncertain or (store_uncertain and not gp),open_reservation=store_open,settled_conflict=ps and gp)
