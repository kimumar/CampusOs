"""Immutable ordinary-order price evidence. Settlement still needs bank matching.
Existing verified launch-price orders remain readable; no unverified amount is
inferred from a current catalogue or from an untrusted client.
"""
from datetime import timezone
from .pricing_m09_r30 import standard_paid_amount

KIND='business.google_order_price_authorized_r34'
BASES=('frozen_quote','verified_replacement','renewal_cohort','promotion_quote','historical_review','proration_review')


def order_identity(order):
    return {'order':order.pk,'purchase':order.purchase_id,'order_id':order.order_id,
        'amount_kobo':order.amount_kobo,'intro':order.intro,
        'service_start':order.service_start.astimezone(timezone.utc).isoformat(),'service_end':order.service_end.astimezone(timezone.utc).isoformat()}


def record_price_authorization(order,basis,*,policy_id=None,reservation_id=None,previous_order_id=None,readback_sha256=''):
    from cwic.services import record_event
    if basis not in BASES:raise ValueError('Unknown price evidence basis')
    if basis in ('frozen_quote','promotion_quote') and not reservation_id:raise ValueError('Frozen reservation required')
    if basis=='renewal_cohort' and not previous_order_id:raise ValueError('Prior paid order required')
    if basis in ('verified_replacement','promotion_quote','historical_review','proration_review') and not readback_sha256:raise ValueError('Provider readback required')
    return record_event(key=f'm10-google-price:{order.pk}',kind=KIND,payload={**order_identity(order),
        'basis':basis,'policy':policy_id,'reservation':reservation_id,'previous_order':previous_order_id,'readback_sha256':readback_sha256})


def price_authorized(order):
    from cwic.models import DomainEvent
    from .models import GooglePurchaseReservationM01,GoogleOrderM01
    event=DomainEvent.objects.filter(key=f'm10-google-price:{order.pk}').first()
    if event is None:
        # Compatibility for already recorded, previously verified ordinary orders.
        # The settlement caller independently refreshes this exact order first.
        return standard_paid_amount(order.amount_kobo,intro=order.intro)
    p=event.payload
    if event.kind!=KIND or any(p.get(k)!=v for k,v in order_identity(order).items()):return False
    basis=p.get('basis')
    if basis=='frozen_quote':
        q=GooglePurchaseReservationM01.objects.filter(pk=p.get('reservation'),user_id=order.purchase.receipt.user_id,
            purchase_digest=order.purchase.receipt.reference).first()
        return bool(q and q.policy_id==p.get('policy') and q.provider_readback_sha256==p.get('readback_sha256') and
            order.amount_kobo==(q.intro_price_kobo if order.intro else q.monthly_price_kobo))
    if basis=='promotion_quote':
        from .google_promotion_r45 import funded_for
        quote=funded_for(order)
        return bool(quote and quote.payload['reservation']==p.get('reservation') and quote.payload['policy']==p.get('policy') and quote.payload['catalogue_sha256']==p.get('readback_sha256') and order.amount_kobo==quote.payload['charged_kobo'] and not order.intro)
    if basis=='renewal_cohort':
        old=GoogleOrderM01.objects.filter(pk=p.get('previous_order'),purchase_id=order.purchase_id).first()
        cohort=DomainEvent.objects.filter(key='m10-google-renewal:'+order.order_id,kind='business.google_renewal_cohort_r34').first()
        return bool(old and old.service_end<=order.service_start and not order.intro and cohort and
            cohort.payload.get('previous_order')==old.pk and cohort.payload.get('purchase')==order.purchase_id and
            cohort.payload.get('amount_kobo')==order.amount_kobo and cohort.payload.get('policy')==p.get('policy'))
    if basis=='proration_review':
        from .google_proration_review_r47 import authorized
        return authorized(order,p)
    if basis=='historical_review':
        from .google_history_assisted_r46 import authorized
        return authorized(order,p)
    if basis=='verified_replacement':
        return bool(not order.intro and isinstance(p.get('readback_sha256'),str) and len(p['readback_sha256'])==64)
    return False
