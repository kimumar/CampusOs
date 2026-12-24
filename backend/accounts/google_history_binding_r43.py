"""Recover terminal historical Google orders using original checkout evidence.
No acknowledgement, payment initiation, entitlement projection, or bank posting.
Provider identities and original quotes must agree; absent history stays review-only.
"""
import hmac
import re
from urllib.parse import quote
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from .models import CampusBusinessSettings, CommerceReceiptM01, GooglePurchaseM01, GooglePurchaseReservationM01, GoogleOrderM01
from .commerce_rules_m01 import parse_google, token_digest, INTRO_OFFER
from .google_order_rules_m01 import observe_order, assert_frozen_price
from .google_billing_m01 import binding, publisher
from .google_live_m01 import configured
from .rtdn_queue_rules_m01 import seal
from .google_price_evidence_r34 import record_price_authorization
from cwic.services import record_event

MAX_CANDIDATES=500
FUNDED={'PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND'}


def _candidate_quotes(digest,evidence,promotion_offer=None):
    """Bound digest takes priority; otherwise consider only still-open quotes."""
    base=GooglePurchaseReservationM01.objects.filter(created_at__lte=evidence['service_start']).select_related('user')
    bound=list(base.filter(purchase_digest=digest).order_by('pk')[:2])
    if bound:
        if len(bound)!=1:raise ValueError('Conflicting historical quote identities')
        return bound
    candidates=base.filter(state='open',purchase_digest='')
    if promotion_offer:
        candidates=candidates.filter(offer=promotion_offer)
    elif evidence['intro']:
        candidates=candidates.filter(offer=INTRO_OFFER,intro_price_kobo=evidence['amount_kobo'])
    else:
        # A standard charge cannot retroactively consume an introductory quote.
        candidates=candidates.filter(offer='',monthly_price_kobo=evidence['amount_kobo'])
    rows=list(candidates.order_by('pk')[:MAX_CANDIDATES+1])
    if len(rows)>MAX_CANDIDATES:raise ValueError('Historical quote inventory requires bounded assisted review')
    return rows


def _check_quote(row,digest,evidence,subscription,now,oid,promotion_offer=None):
    if row.state not in ('open','consumed') or row.purchase_digest not in ('',digest) or (row.state=='consumed' and not row.purchase_digest):
        raise ValueError('Historical checkout quote is unavailable')
    if row.created_at>evidence['service_start'] or not re.fullmatch(r'[a-f0-9]{64}',row.provider_readback_sha256 or ''):
        raise ValueError('Original provider-confirmed checkout quote required')
    if row.user.is_staff or row.user.is_superuser or not row.user.email_verified:
        raise ValueError('Historical student ownership cannot be established')
    from .google_promotion_r45 import quote_for
    promotion=quote_for(row)
    if promotion_offer:
        if promotion is None or promotion.payload['offer']!=promotion_offer or promotion.payload['charged_kobo']!=evidence['amount_kobo'] or evidence['intro']:
            raise ValueError('Historical promotion lacks exact frozen terms')
        if subscription['lineItems'][0].get('offerDetails',{}).get('offerId')!=promotion_offer:raise ValueError('Historical promotion provider offer mismatch')
    else:
        if promotion is not None:raise ValueError('Historical promotion base period requires existing funded order')
        assert_frozen_price(evidence,quote=row)
    result=parse_google(subscription,binding(row.user),intro_allowed=row.offer==INTRO_OFFER,now=now,promotion_offer=promotion_offer)
    if not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',result['order']):raise ValueError('Verified latest provider order required')
    if result['test'] or result['access'] or result['state']!='SUBSCRIPTION_STATE_EXPIRED' or result['expiry'] is None or result['expiry']>now or not result['order'] or (result['order']!=oid and row.purchase_digest!=digest):
        raise ValueError('Terminal latest order or previously bound historical digest required')
    if evidence['event_at']>now or evidence['service_end']>now or evidence['service_end']>result['expiry'] or evidence['state'] not in FUNDED:
        raise ValueError('Historical funded period is not terminal or is inconsistent')
    if not row.purchase_digest and ((row.offer==INTRO_OFFER)!=evidence['intro'] or result['intro']!=evidence['intro']):
        raise ValueError('Unbound quote does not match the initial paid phase')
    return result


def recover_terminal_unbound(oid,data):
    if not configured():raise ValueError('Live history recovery unavailable')
    if not isinstance(data,dict) or data.get('orderId')!=oid:raise ValueError('Order identity conflict')
    token=data.get('purchaseToken');digest=token_digest(token)
    from .google_promotion_rules_r45 import offer_id
    from .google_order_rules_m01 import observe_promotion_order,money
    details=data['lineItems'][0]['subscriptionDetails'];offer=details.get('offerId')
    promotion_offer=None
    if offer not in (None,'',INTRO_OFFER):
        promotion_offer=offer_id(offer)
        evidence,discounted=observe_promotion_order(data,order_id=oid,digest=digest,quote={'offer':offer,'charged_kobo':money(data['total'])})
        if not discounted:raise ValueError('Unbound promotional renewal requires original funded period')
    else:evidence=observe_order(data,order_id=oid,digest=digest)
    now=timezone.now()
    if evidence['state'] not in FUNDED or evidence['service_end']>now:raise ValueError('Historical order is not terminal')
    subscription=publisher('GET','/purchases/subscriptionsv2/tokens/'+quote(token,safe=''))
    if not isinstance(subscription,dict) or subscription.get('linkedPurchaseToken') or subscription.get('outOfAppPurchaseContext'):
        raise ValueError('Linked historical ownership requires review')
    external=subscription.get('externalAccountIdentifiers') or {}
    account=external.get('obfuscatedExternalAccountId') if isinstance(external,dict) else None
    if not isinstance(account,str) or not re.fullmatch(r'[a-f0-9]{64}',account):raise ValueError('Provider account identity required')
    matching=[row for row in _candidate_quotes(digest,evidence,promotion_offer) if hmac.compare_digest(binding(row.user),account)]
    if len(matching)!=1:raise ValueError('Historical ownership or original quote unresolved')
    candidate=matching[0];_check_quote(candidate,digest,evidence,subscription,now,oid,promotion_offer)
    # Follow established commerce lock order; recheck quote and ownership before writes.
    with transaction.atomic():
        CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
        user=get_user_model().objects.select_for_update().get(pk=candidate.user_id)
        frozen=GooglePurchaseReservationM01.objects.select_for_update().get(pk=candidate.pk,user=user)
        frozen.user=user
        result=_check_quote(frozen,digest,evidence,subscription,now,oid,promotion_offer)
        if GooglePurchaseReservationM01.objects.filter(purchase_digest=digest).exclude(pk=frozen.pk).exists():raise ValueError('Conflicting historical quote identity')
        if CommerceReceiptM01.objects.filter(provider='google',reference=digest).exists() or GoogleOrderM01.objects.filter(order_id=oid).exists():raise ValueError('Purchase was concurrently bound; retry inventory')
        from .google_lifecycle_rules_r44 import historical_period
        from .models import SubscriptionPayment
        others=GoogleOrderM01.objects.filter(purchase__receipt__user=user,purchase__receipt__sandbox=False)
        pay=SubscriptionPayment.objects.filter(user=user,verified=True,plan='monthly')
        historical_period(evidence,existing=False,quote_created=frozen.created_at,
            overlapping=others.filter(service_start__lt=evidence['service_end'],service_end__gt=evidence['service_start']).exists() or pay.filter(service_starts_at__lt=evidence['service_end'],service_ends_at__gt=evidence['service_start']).exists(),
            intro_exists=others.filter(intro=True).exists())
        receipt=CommerceReceiptM01.objects.create(provider='google',reference=digest,user=user,sandbox=False,token_digest=digest,state=result['state'],expires_at=result['expiry'])
        purchase=GooglePurchaseM01.objects.create(receipt=receipt,ciphertext=seal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY,token),latest_order=result['order'])
        order=GoogleOrderM01.objects.create(purchase=purchase,order_id=oid,reconciled_at=now,**evidence)
        from .google_tax_evidence_r45 import tax_breakdown,record_tax_evidence
        record_tax_evidence(order,tax_breakdown(data,evidence))
        if frozen.state=='open':
            frozen.state='consumed';frozen.purchase_digest=digest;frozen.save(update_fields=['state','purchase_digest'])
        if promotion_offer:
            from .google_promotion_r45 import quote_for,bind_order
            promotion=quote_for(frozen);bind_order(order,frozen,promotion)
            record_price_authorization(order,'promotion_quote',policy_id=frozen.policy_id,reservation_id=frozen.pk,readback_sha256=promotion.payload['catalogue_sha256'])
        else:record_price_authorization(order,'frozen_quote',policy_id=frozen.policy_id,reservation_id=frozen.pk,readback_sha256=frozen.provider_readback_sha256)
        if order.refund_kobo:
            from .google_refund_evidence_r36 import record_verified_refund
            record_verified_refund(order)
        record_event(key=f'm13-historical-binding:{order.pk}',kind='finance.google_terminal_history_bound_r43',payload={'order':order.pk,'purchase':purchase.pk,'reservation':frozen.pk,'order_id':oid,'money_moved':False,'entitlement_changed':False})
        return purchase
