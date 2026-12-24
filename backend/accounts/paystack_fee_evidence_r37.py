"""Independent readback of original Paystack transaction fees. No payment posting."""
from django.conf import settings
from django.db import transaction
from django.db.models import Exists,OuterRef,Value,CharField
from django.db.models.functions import Concat,Cast
from cwic.models import BankSettlementPayment,BankStatementLine,DomainEvent
from cwic.services import record_event
from .models import CampusBusinessSettings,CommerceReceiptM01
from .financial_evidence_rules_r37 import provider_fee,exact_fee_allocations
from .paystack_service import verify,PaystackUnavailable

KIND='finance.paystack_item_fee_r37'


def identity(member):
    p=member.payment
    r=CommerceReceiptM01.objects.filter(payment=p,provider='paystack',sandbox=False,user_id=p.user_id,reference=p.external_reference).first()
    if not r or not p.verified or r.amount_kobo!=p.amount_ngn*100 or p.plan!='monthly':raise ValueError('Verified live payment required')
    return {'member':member.pk,'settlement':member.settlement_id,'payment':p.pk,'reference':p.external_reference,'gross_kobo':r.amount_kobo}


def capture_fee(member_id):
    if settings.DEBUG or not getattr(settings,'CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED',False) or not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):
        raise ValueError('Live fee evidence discovery unavailable')
    member=BankSettlementPayment.objects.select_related('payment').get(pk=member_id)
    before=identity(member)
    receipt=verify(before['reference'])
    fee=provider_fee(receipt,before['reference'],before['gross_kobo'])
    from .payment_guard034 import receipt_matches
    from .commerce_m01 import claim_paystack_identity
    with transaction.atomic():
        CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
        locked=BankSettlementPayment.objects.select_for_update().select_related('payment').get(pk=member_id)
        if identity(locked)!=before:raise ValueError('Settlement membership changed during provider readback')
        if not receipt_matches(receipt,before['reference'],before['gross_kobo'],locked.payment.user.email):raise ValueError('Historical provider customer identity needs review')
        claim_paystack_identity(domain='live',provider_id=receipt.get('id'),reference=before['reference'],amount_kobo=before['gross_kobo'],account=locked.payment.user_id)
        event=record_event(key=f'm13-paystack-fee:{locked.pk}',kind=KIND,payload={**before,'fee_kobo':fee})
        members=list(BankSettlementPayment.objects.filter(settlement_id=locked.settlement_id).select_related('payment').order_by('pk')[:501])
        if 1<=len(members)<=500:
            try:itemised_parts(locked.settlement,members)
            except ValueError:pass
            else:
                from .models import RewardEvidenceCaptureAttemptM13
                key=f'm13-paystack-itemisation-complete:{locked.settlement_id}'
                if not DomainEvent.objects.filter(key=key).exists():
                    record_event(key=key,kind='finance.paystack_exact_itemisation_r37',payload={'settlement':locked.settlement_id})
                    RewardEvidenceCaptureAttemptM13.objects.filter(provider='paystack',settlement_id=locked.settlement_id,state='review').update(state='pending',attempts=0,last_attempt_at=None,reason='Exact provider itemisation now available')
        return event


def itemised_parts(settlement,members):
    rows=[]
    for member in members:
        data=identity(member)
        event=DomainEvent.objects.filter(key=f'm13-paystack-fee:{member.pk}',kind=KIND).first()
        if not event or any(event.payload.get(k)!=v for k,v in data.items()):raise ValueError('Exact item fee evidence unavailable')
        rows.append((member.payment_id,data['gross_kobo'],event.payload.get('fee_kobo')))
    return exact_fee_allocations(settlement.gross_kobo,settlement.fee_kobo,settlement.net_kobo,rows)


def _scan_fees(limit=10):
    if settings.DEBUG or not getattr(settings,'CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED',False) or not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):raise ValueError('Live fee evidence discovery unavailable')
    if type(limit) is not int or not 1<=limit<=30:raise ValueError('Invalid fee scan bound')
    from .models import CommerceScanCursorM01
    from .commerce_recovery_cases_m01 import observe
    from .worker_run056y import checkpoint
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='m13-paystack-item-fees')
    last=cursor.window_start
    query=BankSettlementPayment.objects.filter(settlement__fee_kobo__gt=0,settlement__deduction_kobo=0,settlement_id__in=BankStatementLine.objects.filter(settlement__isnull=False).values("settlement_id")).annotate(fee_key=Concat(Value('m13-paystack-fee:'),Cast('pk',output_field=CharField())))
    query=query.exclude(payment__external_reference__startswith='opay_').filter(~Exists(DomainEvent.objects.filter(key=OuterRef('fee_key'),kind=KIND)))
    rows=list(query.filter(pk__gt=last).order_by('pk').values_list('pk','payment__external_reference')[:limit])
    result={'verified':0,'review':0,'unavailable':0,'money_moved':False}
    for pk,reference in rows:
        checkpoint()
        try:capture_fee(pk);result['verified']+=1
        except PaystackUnavailable:result['unavailable']+=1
        except (ValueError,TypeError,KeyError):observe('paystack','item_fee_review',reference);result['review']+=1
    next_id=rows[-1][0] if len(rows)==limit else 0
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=last).update(window_start=next_id):raise ValueError('Fee scan cursor changed')
    return result


def capture_historical_identity(receipt_id):
    """Identity only, including receipts without bank settlement or fee evidence."""
    from .payment_guard034 import historical_paystack_id,historical_receipt_witness
    from .commerce_m01 import claim_paystack_identity,paystack_mode
    from .models import SubscriptionPayment
    if settings.DEBUG or not getattr(settings,'CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED',False) or paystack_mode()!='live':
        raise ValueError('Live historical discovery unavailable')
    row=CommerceReceiptM01.objects.select_related('payment__user').get(pk=receipt_id)
    before=historical_receipt_witness(row)
    data=verify(row.reference)
    ident=historical_paystack_id(data,row.reference,row.amount_kobo,row.payment.user.email)
    with transaction.atomic():
        # Match existing receipt lock order; no nullable joined lock.
        from .models import StudentUser
        payment=SubscriptionPayment.objects.select_for_update().get(pk=row.payment_id)
        StudentUser.objects.select_for_update().get(pk=payment.user_id)
        locked=CommerceReceiptM01.objects.select_for_update().get(pk=receipt_id)
        if locked.payment_id!=payment.pk or historical_receipt_witness(locked)!=before or paystack_mode()!='live':
            raise ValueError('Historical receipt changed during provider readback')
        return claim_paystack_identity(domain='live',provider_id=ident,reference=locked.reference,amount_kobo=locked.amount_kobo,account=locked.user_id)


def _payment_receipt(payment, *, lock=False):
    from django.db.models import Q
    query=CommerceReceiptM01.objects.filter(Q(payment_id=payment.pk)|Q(provider='paystack',reference=payment.external_reference))
    if lock:query=query.select_for_update()
    rows=list(query.order_by('pk')[:2])
    if len(rows)>1:raise ValueError('Conflicting historical receipt rows')
    return rows[0] if rows else None


def capture_historical_payment_identity(payment_id):
    """Recover exact identity even when receipt normalization was never recorded.
    Do not normalize, activate, reward or journal from this recovery path.
    """
    from .payment_guard034 import historical_payment_witness,historical_paystack_id
    from .commerce_m01 import claim_paystack_identity,paystack_mode
    from .models import SubscriptionPayment,StudentUser
    from .commerce_recovery_cases_m01 import observe
    if settings.DEBUG or not getattr(settings,'CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED',False) or paystack_mode()!='live':
        raise ValueError('Live historical discovery unavailable')
    payment=SubscriptionPayment.objects.select_related('user').get(pk=payment_id)
    receipt=_payment_receipt(payment)
    before=historical_payment_witness(payment,receipt)
    data=verify(payment.external_reference)
    ident=historical_paystack_id(data,payment.external_reference,payment.amount_ngn*100,payment.user.email)
    with transaction.atomic():
        locked=SubscriptionPayment.objects.select_for_update().get(pk=payment_id)
        StudentUser.objects.select_for_update().get(pk=locked.user_id)
        current=_payment_receipt(locked,lock=True)
        if historical_payment_witness(locked,current)!=before or paystack_mode()!='live':
            raise ValueError('Historical payment changed during provider readback')
        # Both keys must agree with the independent provider readback. Existing
        # conflicting rows are never overwritten; the atomic claim rolls back.
        event=claim_paystack_identity(domain='live',provider_id=ident,reference=locked.external_reference,
                                     amount_kobo=locked.amount_ngn*100,account=locked.user_id)
        if current is None:
            observe('paystack','historical_receipt_missing',locked.external_reference)
        return event


def scan_historical_identities(limit):
    from .models import CommerceScanCursorM01,SubscriptionPayment
    from .commerce_recovery_cases_m01 import observe
    from .worker_run056y import checkpoint
    import hashlib
    if settings.DEBUG or not getattr(settings,'CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED',False) or not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):
        raise ValueError('Live historical discovery unavailable')
    if type(limit) is not int or not 1<=limit<=30:raise ValueError('Invalid historical scan bound')
    # The old cursor counted receipt PKs; a separate cursor key in the same
    # existing table is necessary for a payment-PK traversal.
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='m45a-paystack-historical-payment')
    last=cursor.window_start
    rows=list(SubscriptionPayment.objects.filter(verified=True,pk__gt=last).order_by('pk').values_list('pk','external_reference')[:limit])
    result={'verified':0,'already_claimed':0,'review':0,'unavailable':0,'money_moved':False}
    for pk,reference in rows:
        checkpoint()
        key='paystack-reference:live:'+hashlib.sha256(reference.encode()).hexdigest()
        had_claim=DomainEvent.objects.filter(key=key,kind='finance.paystack_transaction_identity_m45a').exists()
        try:
            capture_historical_payment_identity(pk)
            result['already_claimed' if had_claim else 'verified']+=1
        except PaystackUnavailable:
            observe('paystack','historical_identity_unavailable',reference);result['unavailable']+=1
        except (ValueError,TypeError,KeyError,CommerceReceiptM01.DoesNotExist,SubscriptionPayment.DoesNotExist):
            observe('paystack','historical_identity_review',reference);result['review']+=1
    next_id=rows[-1][0] if len(rows)==limit else 0
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=last).update(window_start=next_id):raise ValueError('Historical payment scan cursor changed')
    return result


def scan_fees(limit=10):
    """Existing recovery entry point; share its original provider read budget."""
    if type(limit) is not int or not 1<=limit<=30:raise ValueError('Invalid fee scan bound')
    if limit==1:return _scan_fees(limit=1)
    fee_budget=(limit+1)//2
    result=_scan_fees(limit=fee_budget)
    result['historical_identity']=scan_historical_identities(limit-fee_budget)
    return result
