"""Opt-in live Google order and subscription verification. No cash settlement inferred.
The provider grant is stored independently of legacy/Paystack and complimentary rights.
"""
from collections import Counter
from datetime import timedelta
from urllib.parse import quote
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from .models import CommerceReceiptM01,GooglePurchaseReservationM01,GooglePurchaseM01,GoogleOrderM01,CampusBusinessSettings
from .commerce_rules_m01 import PRODUCT,INTRO_OFFER,token_digest,parse_google
from .rtdn_queue_rules_m01 import seal,unseal
from .google_order_rules_m01 import observe_order, assert_frozen_price
from .google_lifecycle_rules_r44 import receipt_state, allow_known_refresh, reservation_identity, assert_reservation_unchanged, refresh_witness, assert_refresh_unchanged, assert_latest_order_period

ACCESS_STATES=('SUBSCRIPTION_STATE_ACTIVE','SUBSCRIPTION_STATE_CANCELED','SUBSCRIPTION_STATE_IN_GRACE_PERIOD')


def configured():
    return bool(not settings.DEBUG and getattr(settings,'CW_GOOGLE_BILLING_LIVE',False) and getattr(settings,'CW_TRUST_REQUIRED',False) and getattr(settings,'CW_REQUEST_PROOF_REQUIRED',False) and getattr(settings,'CW_SUBSCRIPTION_PROVIDER_ONLY',False) and getattr(settings,'CWIC_CANDIDATE_ENABLED',False) and getattr(settings,'CW_GOOGLE_RTDN_ENCRYPTION_KEY',''))


def student(user):return bool(configured() and user.is_active and user.email_verified and not user.is_staff and not user.is_superuser)


def reserve(user,*,expected=None):
    if not student(user):raise ValueError('Store purchasing unavailable')
    from .google_billing_m01 import google_status
    from .provider_prices_m10 import assert_checkout_current
    from .google_promotion_r45 import readback,reserve_quote,CAMPAIGN
    from cwic.models import DomainEvent
    from .google_promotion_rules_r45 import checkout_identity
    if expected is not None and not isinstance(expected,dict):raise ValueError('Invalid checkout quote')
    status=google_status(user,promo_supported=expected is not None)
    identity=checkout_identity(status)
    if expected is not None and expected!=identity:raise ValueError('Checkout quote changed')
    if not status['purchase_allowed'] or status['sandbox']:raise ValueError('Resolve existing subscription or checkout first')
    quote=assert_checkout_current('google')
    campaign=DomainEvent.objects.get(pk=status['promotion_campaign_id'],kind=CAMPAIGN) if status.get('promotion_campaign_id') else None
    promo_readback=readback(campaign) if campaign else None
    with transaction.atomic():
        current_business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        user=get_user_model().objects.select_for_update().get(pk=user.pk)
        from .remote_enforcement_m11_r36 import pending_required
        if pending_required(user,{'terms','privacy','subscription-refund'}):raise ValueError('Review current published policies before authorizing new billing')
        status=google_status(user,promo_supported=expected is not None)
        if checkout_identity(status)!=identity:raise ValueError('Checkout quote changed during reservation')
        if not status['purchase_allowed'] or status['sandbox']:raise ValueError('Resolve existing subscription or checkout first')
        from .provider_prices_m10 import checkout_allowed
        from .business_m09 import current
        active,_=current()
        if (active.pk if active else None)!=quote['policy_id'] or not checkout_allowed('google'):
            raise ValueError('Checkout policy changed while obtaining the quote; refresh checkout')
        if (current_business.monthly_intro_price_ngn*100,current_business.monthly_price_ngn*100)!=(quote['intro_price_kobo'],quote['monthly_price_kobo']):
            raise ValueError('Price changed while preparing Google Play checkout; refresh the quote')
        reservation=GooglePurchaseReservationM01.objects.create(user=user,offer=status.get('offer') or '',policy_id=quote['policy_id'],
            intro_price_kobo=quote['intro_price_kobo'],monthly_price_kobo=quote['monthly_price_kobo'],
            provider_readback_sha256=quote['readback_sha256'])
        if campaign:reserve_quote(reservation,campaign,promo_readback)
    return {**status,'price_confirmed':True,'intro_price_kobo':quote['intro_price_kobo'],'monthly_price_kobo':quote['monthly_price_kobo']}


def project(user):
    expiry=CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=False,state__in=ACCESS_STATES,expires_at__gt=timezone.now(),googlepurchasem01__superseded_by__isnull=True).aggregate(maximum=Max('expires_at'))['maximum']
    if not user.is_active or not user.email_verified or user.is_staff or user.is_superuser:
        expiry=None
    if user.google_paid_until!=expiry:
        user.google_paid_until=expiry;user.save(update_fields=['google_paid_until'])


def verify_live(user,token,*,reconcile_existing=False):
    if not configured():raise ValueError('Live Google billing unavailable')
    from .google_billing_m01 import publisher,binding
    from .commercial_m01 import intro_eligible
    digest=token_digest(token)
    prior=CommerceReceiptM01.objects.filter(provider='google',reference=digest).first()
    prior_witness=refresh_witness(prior)
    if prior and (prior.sandbox or prior.user_id!=user.pk):raise ValueError('Purchase ownership conflict')
    if not allow_known_refresh(configured=configured(),student=student(user),existing=bool(prior),matching=bool(prior and prior.user_id==user.pk and not prior.sandbox),internal=reconcile_existing):
        raise ValueError('Live Google billing unavailable')
    if reconcile_existing and prior is None:raise ValueError('Existing verified purchase required for worker refresh')
    reservation=GooglePurchaseReservationM01.objects.filter(user=user,state='open').first()
    reservation_matches=bool(reservation and (reservation.purchase_digest==digest or (not prior and not reservation.purchase_digest)))
    reservation_before=reservation_identity(reservation) if reservation_matches else None
    from .google_promotion_r45 import quote_for,funded_for,bind_order
    bound=GooglePurchaseReservationM01.objects.filter(user=user,purchase_digest=digest).order_by('-pk').first()
    frozen=reservation if reservation_matches else bound
    promotion=quote_for(frozen)
    discounted=False
    data=publisher('GET','/purchases/subscriptionsv2/tokens/'+quote(token,safe=''))
    from .provider_recovery_rules_m01 import linked_identity,reservation_transition
    context=data.get('outOfAppPurchaseContext') or {}
    linked=data.get('linkedPurchaseToken') or context.get('expiredPurchaseToken')
    predecessor=None; predecessor_evidence=None
    if linked:
        old_digest=token_digest(linked)
        predecessor=GooglePurchaseM01.objects.select_related('receipt').filter(receipt__reference=old_digest,receipt__provider='google').first()
        if predecessor is None:
            from .commerce_closure_rules_m01 import predecessor_snapshot
            from .commerce_recovery_cases_m01 import observe
            try:
                old_data=publisher('GET','/purchases/subscriptionsv2/tokens/'+quote(linked,safe=''))
                predecessor_evidence=predecessor_snapshot(old_data,binding(user),digest,linked,now=timezone.now())
            except (ValueError,TypeError,KeyError):
                observe('google','unknown_predecessor',old_digest);raise
        else:linked_identity(digest,linked,predecessor.receipt.user_id,user.pk,sandbox=predecessor.receipt.sandbox)
    # Provider's resubscription context can omit the current obfuscated ID.
    # Only fall back to a previously verified token owned by this account.
    ids=data.get('externalAccountIdentifiers') or {}
    if not ids.get('obfuscatedExternalAccountId') and (predecessor or prior):
        expired_ids=context.get('expiredExternalAccountIdentifiers') or {}
        if expired_ids.get('obfuscatedExternalAccountId') not in (None,'',binding(user)):raise ValueError('Expired account binding mismatch')
        data=dict(data,externalAccountIdentifiers={'obfuscatedExternalAccountId':binding(user)})
    result=parse_google(data,binding(user),intro_allowed=bool(prior) or bool(reservation_matches and reservation.offer==INTRO_OFFER) or intro_eligible(user),now=timezone.now(),promotion_offer=promotion.payload['offer'] if promotion else None)
    if promotion and reservation_matches and data['lineItems'][0].get('offerDetails',{}).get('offerId')!=promotion.payload['offer']:
        raise ValueError('Google purchase does not match reserved promotion')
    if result['test']:raise ValueError('Test purchase cannot activate real access')
    order=None;order_tax=None
    if result['order']:
        raw_order=publisher('GET','/orders/'+quote(result['order'],safe=''))
        if promotion:
            from .google_order_rules_m01 import observe_promotion_order
            order,discounted=observe_promotion_order(raw_order,order_id=result['order'],digest=digest,quote=promotion.payload)
        else:
            from .google_proration_review_r47 import reviewed,is_phase
            known=GoogleOrderM01.objects.filter(order_id=result['order'],purchase__receipt__reference=digest,purchase__receipt__user=user).first()
            if known and reviewed(known) and not is_phase(raw_order):raise ValueError('Reviewed proration phase changed')
            order=observe_order(raw_order,order_id=result['order'],digest=digest,allow_proration=bool(known and reviewed(known)))
        from .google_tax_evidence_r45 import tax_breakdown
        order_tax=tax_breakdown(raw_order,order)
    if result['access'] and order is None:raise ValueError('Successful paid order required')
    if result['access'] and order['state'] not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND'):raise ValueError('Order is not processed')
    if order and order['intro'] and not (prior or reservation_matches and reservation.offer==INTRO_OFFER or intro_eligible(user)):raise ValueError('Introductory eligibility conflict')
    if predecessor_evidence and not (result['access'] and order and order['state'] in ('PROCESSED','PARTIALLY_REFUNDED')):raise ValueError('Predecessor recovery requires verified paid replacement')
    replacement_quote=None
    renewal_check=None
    from .m10_cohort_rules_r34 import FUNDED_STATES
    if order:
        # Existing historical prices are immutable. New orders need an exact
        # server-issued frozen quote or independently read-back current renewal price.
        recorded=GoogleOrderM01.objects.filter(order_id=result['order'],purchase__receipt__reference=digest,purchase__receipt__user=user).first()
        if promotion and reservation_matches and not discounted:raise ValueError('First payment must match reserved discounted phase')
        if discounted:
            if recorded:
                proof=funded_for(recorded)
                if proof is None or proof.pk!=promotion.pk:raise ValueError('Missing original promotion funding evidence')
                assert_frozen_price(order,recorded=recorded)
            elif not reservation_matches or order['service_start']<reservation.created_at or order['state'] not in FUNDED_STATES:
                raise ValueError('Unreserved or repeated promotional charge')
        if prior and not reservation_matches and recorded is None and order['intro']:
            raise ValueError('Additional introductory charge requires historical review')
        if reservation_matches and recorded is None and ((reservation.offer==INTRO_OFFER)!=order['intro']):
            raise ValueError('First charge phase differs from the checkout quote')
        # A new renewal of a known token is authorized by its own cohort, not
        # the currently advertised new-sale catalogue. Historical orders stay frozen.
        renewal_check = None
        if not discounted and prior and recorded is None and not reservation_matches and not order['intro']:
            previous=GoogleOrderM01.objects.filter(purchase__receipt=prior,state__in=FUNDED_STATES).order_by('-service_end','-pk').first()
            if previous is None:
                raise ValueError('Prior funded period required for renewal reconciliation')
            if (previous.intro or funded_for(previous)) and not frozen:
                raise ValueError('Original recurring quote required')
            prior_amount=frozen.monthly_price_kobo if previous.intro or funded_for(previous) else previous.amount_kobo
            from .business_m09 import current
            from .m10_cohort_rules_r34 import renewal_basis
            active,config=current()
            basis=renewal_basis(order,data,previous_end=previous.service_end,prior_amount=prior_amount,approved_monthly=config['monthly_price_kobo'])
            renewal_check=(previous.pk,prior_amount,basis,active.pk if active else None)
        elif not discounted:
            try:
                assert_frozen_price(order,recorded=recorded,quote=frozen)
            except ValueError:
                replacement=bool(not prior and predecessor and not reservation and result['access']
                    and order['state']=='PROCESSED' and not predecessor.superseded_by_id
                    and GoogleOrderM01.objects.filter(purchase=predecessor,state__in=('PROCESSED','PARTIALLY_REFUNDED')).exists())
                if recorded is not None or order['intro'] or reservation_matches or not replacement:
                    raise
                from .provider_prices_m10 import assert_checkout_current
                confirmed=assert_checkout_current('google',order['amount_kobo'])
                if order['amount_kobo']!=confirmed['monthly_price_kobo']:
                    raise ValueError('Replacement charge is not a confirmed monthly price')
                replacement_quote=confirmed
    cipher=seal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY,token)
    with transaction.atomic():
        CampusBusinessSettings.current();business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        user=get_user_model().objects.select_for_update().get(pk=user.pk)
        account_allowed=student(user)
        if not allow_known_refresh(configured=configured(),student=account_allowed,existing=bool(prior),matching=bool(prior and prior.user_id==user.pk and not prior.sandbox),internal=reconcile_existing):raise ValueError('Account unavailable')
        if reservation_before is not None:
            reservation=GooglePurchaseReservationM01.objects.select_for_update().filter(pk=reservation.pk,user=user).first()
            if reservation is None:raise ValueError('Checkout reservation disappeared; refresh')
            assert_reservation_unchanged(reservation_before,reservation)
        if promotion:
            frozen=GooglePurchaseReservationM01.objects.select_for_update().get(pk=frozen.pk,user=user)
            if quote_for(frozen).pk!=promotion.pk:raise ValueError('Promotion reservation changed')
        locked_prior=CommerceReceiptM01.objects.select_for_update().filter(provider='google',reference=digest).first()
        assert_refresh_unchanged(prior_witness,locked_prior)
        row,receipt_created=CommerceReceiptM01.objects.get_or_create(provider='google',reference=digest,defaults={'user':user,'sandbox':False,'token_digest':digest})
        if row.sandbox or row.user_id!=user.pk or (reconcile_existing and receipt_created):raise ValueError('Receipt ownership conflict')
        if reservation_matches and (receipt_created or not GoogleOrderM01.objects.filter(purchase__receipt=row).exists()):
            from .commercial_m01 import competing_subscription,pending_checkout
            other_store=CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=False).exclude(pk=row.pk).exclude(state__in=('SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED','SUPERSEDED'))
            if predecessor:
                other_store=other_store.exclude(pk=predecessor.receipt_id)
            if other_store.exists() or user.has_complimentary_access or (user.paid_until and user.paid_until>timezone.now()) or competing_subscription(user,provider='google') or pending_checkout(user):
                raise ValueError('Competing access requires reconciliation before purchase activation')
        if receipt_created and not reservation_matches:
            if replacement_quote is None:raise ValueError('A new Google Play purchase must match a server-issued checkout reservation')
            from .business_m09 import current
            from .provider_prices_m10 import checkout_allowed
            from .commercial_m01 import competing_subscription,pending_checkout
            active,_=current()
            if ((active.pk if active else None)!=replacement_quote['policy_id'] or
                business.monthly_price_ngn*100!=replacement_quote['monthly_price_kobo'] or
                not checkout_allowed('google',order['amount_kobo']) or
                GooglePurchaseReservationM01.objects.filter(user=user,state='open').exists() or
                competing_subscription(user,provider='google') or pending_checkout(user)):
                raise ValueError('Provider-origin replacement requires financial review')
            predecessor=GooglePurchaseM01.objects.select_for_update().select_related('receipt').get(pk=predecessor.pk)
            if (predecessor.superseded_by_id or predecessor.receipt.user_id!=user.pk or predecessor.receipt.sandbox or
                not GoogleOrderM01.objects.filter(purchase=predecessor,state__in=('PROCESSED','PARTIALLY_REFUNDED')).exists()):
                raise ValueError('Replacement predecessor changed during verification')
            from .business_m09 import audit
            audit('google_linked_provider_price_verified',{'predecessor':predecessor.pk,'policy':replacement_quote['policy_id'],'readback_sha256':replacement_quote['readback_sha256'],'order_id':result['order'],'amount_kobo':order['amount_kobo']})
        purchase,_=GooglePurchaseM01.objects.get_or_create(receipt=row,defaults={'ciphertext':cipher})
        # Concurrent network reads are conservative: if a different refresh committed
        # since this request started, retry rather than overwrite newer provider truth.
        if (prior and prior.checked_at!=row.checked_at) or (not prior and not receipt_created):raise ValueError('Concurrent purchase update; restore again')
        if predecessor_evidence:
            old_receipt,_=CommerceReceiptM01.objects.get_or_create(provider='google',reference=old_digest,defaults={'user':user,'sandbox':False,'state':'SUPERSEDED','token_digest':old_digest,'expires_at':predecessor_evidence['expiry']})
            if old_receipt.user_id!=user.pk or old_receipt.sandbox:raise ValueError('Predecessor ownership conflict')
            predecessor,_=GooglePurchaseM01.objects.get_or_create(receipt=old_receipt,defaults={'ciphertext':seal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY,linked)})
            import re
            known_order=predecessor_evidence.get('order') or ''
            if not predecessor.latest_order and re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',known_order):
                predecessor.latest_order=known_order;predecessor.save(update_fields=['latest_order'])
        if predecessor:
            predecessor=GooglePurchaseM01.objects.select_for_update().select_related('receipt').get(pk=predecessor.pk)
            if predecessor.receipt.user_id!=user.pk or predecessor.receipt.sandbox or (predecessor.superseded_by_id and predecessor.superseded_by_id!=purchase.pk):raise ValueError('Replacement lineage conflict')
        if renewal_check:
            from .business_m09 import current
            from .m10_cohort_rules_r34 import renewal_basis
            active,config=current()
            previous=GoogleOrderM01.objects.select_for_update().filter(purchase=purchase,state__in=FUNDED_STATES).order_by('-service_end','-pk').first()
            if not previous or previous.pk!=renewal_check[0] or (active.pk if active else None)!=renewal_check[3]:
                raise ValueError('Renewal cohort or policy changed; refresh provider evidence')
            basis=renewal_basis(order,data,previous_end=previous.service_end,prior_amount=renewal_check[1],approved_monthly=config['monthly_price_kobo'])
            if basis!=renewal_check[2]:raise ValueError('Renewal authorization changed')
            from cwic.services import record_event
            record_event(key='m10-google-renewal:'+result['order'],kind='business.google_renewal_cohort_r34',payload={'purchase':purchase.pk,'previous_order':previous.pk,'amount_kobo':order['amount_kobo'],'previous_monthly_kobo':renewal_check[1],'basis':basis,'policy':renewal_check[3]})
        if order:
            latest=GoogleOrderM01.objects.select_for_update().filter(purchase=purchase,order_id=purchase.latest_order).first() if purchase.latest_order else None
            assert_latest_order_period(latest,order,result['order'])
            old,created=GoogleOrderM01.objects.get_or_create(order_id=result['order'],defaults={'purchase':purchase,**order})
            if old.purchase_id!=purchase.pk or old.amount_kobo!=order['amount_kobo'] or old.service_start!=order['service_start'] or old.service_end!=order['service_end'] or old.intro!=order['intro']:raise ValueError('Order identity conflict')
            if created:
                from .google_price_evidence_r34 import record_price_authorization
                if discounted:
                    bind_order(old,frozen,promotion)
                    record_price_authorization(old,'promotion_quote',policy_id=frozen.policy_id,reservation_id=frozen.pk,readback_sha256=promotion.payload['catalogue_sha256'])
                elif renewal_check:
                    record_price_authorization(old,'renewal_cohort',policy_id=renewal_check[3],previous_order_id=renewal_check[0])
                elif replacement_quote:
                    record_price_authorization(old,'verified_replacement',policy_id=replacement_quote['policy_id'],readback_sha256=replacement_quote['readback_sha256'])
                else:
                    if not frozen:raise ValueError('New order lacks frozen quote')
                    record_price_authorization(old,'frozen_quote',policy_id=frozen.policy_id,reservation_id=frozen.pk,readback_sha256=frozen.provider_readback_sha256)
            if not created:
                from .closure_rules_r40 import assert_order_transition
                assert_order_transition(old,order)
                for key in ('tax_kobo','developer_net_kobo','refund_kobo','state','event_at'):setattr(old,key,order[key])
                old.save(update_fields=['tax_kobo','developer_net_kobo','refund_kobo','state','event_at'])
            from .google_tax_evidence_r45 import record_tax_evidence
            record_tax_evidence(old,order_tax)
            if old.refund_kobo:
                from .google_refund_evidence_r36 import record_verified_refund
                record_verified_refund(old)
        row.state=receipt_state(result['state'],order['state'] if order else None,superseded=bool(purchase.superseded_by_id))
        row.expires_at=result['expiry'];row.save(update_fields=['state','expires_at','checked_at'])
        if result['order']:purchase.latest_order=result['order']
        purchase.ciphertext=cipher;purchase.save(update_fields=['latest_order','ciphertext','checked_at'])
        # Bind only a new purchase or a previously bound pending token. Restoring
        # an unrelated historical token must not consume a new checkout reservation.
        if reservation_matches and reservation:
            reservation=GooglePurchaseReservationM01.objects.select_for_update().get(pk=reservation.pk)
            paid_order=bool(order and order['state'] in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND'))
            reservation.state=reservation_transition(reservation.state,bound_digest=reservation.purchase_digest,digest=digest,paid_order=paid_order,cancelled=result['state']=='SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED')
            reservation.purchase_digest=digest;reservation.save(update_fields=['state','purchase_digest'])
        if predecessor and result['access'] and order and order['state']!='REFUNDED' and not purchase.superseded_by_id:
            # Only a confirmed replacement with a paid period supersedes the old
            # grant. Pending/cancelled replacement cannot revoke the old one.
            predecessor.superseded_by=purchase;predecessor.save(update_fields=['superseded_by'])
            CommerceReceiptM01.objects.filter(pk=predecessor.receipt_id).update(state='SUPERSEDED')
        project(user)
    if reservation_matches and reservation:
        from .business_m09 import audit
        audit('google_purchase_price_quote_consumed',{'reservation':reservation.pk,'policy':reservation.policy_id,'readback_sha256':reservation.provider_readback_sha256,'amount_kobo':order['amount_kobo'] if order else None,'order_id':result['order']})
    # Acknowledge only after durable verification and access decision.
    access=bool(account_allowed and result['access'] and row.state not in ('REFUNDED','SUPERSEDED'))
    acknowledged=result['ack']
    if access and order and order['state']!='REFUNDED' and not acknowledged:
        # Recheck account state before acknowledgement; a restricted account never
        # receives a new grant merely because a worker can reconcile its history.
        if student(get_user_model().objects.get(pk=user.pk)):
            publisher('POST','/purchases/subscriptions/'+PRODUCT+'/tokens/'+quote(token,safe='')+':acknowledge',{})
            acknowledged=True
        else:access=False
    return {'verified':True,'sandbox':False,'expires_at':result['expiry'].isoformat() if result['expiry'] else None,'state':row.state,'acknowledged':acknowledged,'access':access}


def reconcile(limit=10):
    if not configured() or type(limit) is not int or not 1<=limit<=30:raise ValueError('Store reconciliation unavailable')
    from .google_billing_m01 import GoogleUnavailable
    counts=Counter()
    rows=GooglePurchaseM01.objects.select_related('receipt__user').filter(checked_at__lte=timezone.now()-timedelta(hours=6)).order_by('checked_at','pk')[:limit]
    for row in list(rows):
        from .worker_run056y import checkpoint
        checkpoint()
        try:
            token=unseal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY,row.ciphertext,row.receipt.reference)
            verify_live(row.receipt.user,token,reconcile_existing=True);counts['verified']+=1
        except GoogleUnavailable:counts['unavailable']+=1
        except (ValueError,TypeError,KeyError):
            from .commerce_recovery_cases_m01 import observe
            observe('google','purchase_lifecycle_review',row.receipt.reference)
            counts['review']+=1
        finally:GooglePurchaseM01.objects.filter(pk=row.pk,checked_at=row.checked_at).update(checked_at=timezone.now())
    return dict(counts)
