"""Exact itemised reward evidence, using existing M13/M14 accrual engines.
Only positive initial unrefunded orders qualify for automatic snapshot capture.
No cash transfer. Refunded and zero-net first settlements remain review cases.
"""
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent,AcademicMembership
from .models import GoogleOrderM01,GoogleSettlementAllocationM01,SettledPaymentEvidenceM13,StudentUser,CommerceReceiptM01,CommerceScanCursorM01
from .google_itemised_settlement_r46 import ORDER,history,_time,_lock,_gate,has_itemised
from .google_promotion_r45 import funded_for
from .google_price_evidence_r34 import price_authorized


def verify(evidence):
    order=GoogleOrderM01.objects.select_related('purchase__receipt').get(pk=evidence.source_id)
    if order.purchase.receipt.sandbox or order.purchase.receipt.provider!='google' or not has_itemised(order) or not price_authorized(order):raise ValueError('Itemised order not verified')
    current,_,_,_=history(order)
    if current is None or (current['gross_kobo'],current['refund_kobo'],current['tax_kobo'],current['net_kobo'])!=(order.amount_kobo,order.refund_kobo,order.tax_kobo,order.developer_net_kobo) or order.state not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED'):raise ValueError('Itemised order has unposted provider changes')
    legacy=GoogleSettlementAllocationM01.objects.filter(order=order).select_related('movement__statement').first()
    if legacy:
        expected=(legacy.movement_id,legacy.net_kobo,legacy.movement.statement.occurred_at)
    else:
        first=DomainEvent.objects.filter(kind=ORDER,payload__order=order.pk).order_by('pk').first()
        if first is None or first.payload['prior'] is not None or first.payload['snapshot']['refund_kobo'] or first.payload['snapshot']['net_kobo']<=0:raise ValueError('Initial itemised evidence missing')
        expected=(first.pk,first.payload['snapshot']['net_kobo'],_time(first.payload['at']))
    if (evidence.settlement_id,evidence.net_kobo,evidence.bank_at)!=expected or (evidence.user_id,evidence.gross_kobo,evidence.service_start,evidence.service_end)!=(order.purchase.receipt.user_id,order.amount_kobo,order.service_start,order.service_end):raise ValueError('Itemised reward identity conflict')
    return order


@transaction.atomic
def capture_one(order_id):
    _gate();_lock()
    order=GoogleOrderM01.objects.select_for_update().select_related('purchase__receipt').get(pk=order_id)
    StudentUser.objects.select_for_update().get(pk=order.purchase.receipt.user_id)
    existing=SettledPaymentEvidenceM13.objects.filter(provider='google',source_id=order.pk).first()
    if existing:verify(existing);return 0
    if GoogleSettlementAllocationM01.objects.filter(order=order).exists():raise ValueError('Legacy evidence capture must precede conversion')
    first=DomainEvent.objects.filter(kind=ORDER,payload__order=order.pk).order_by('pk').first()
    if first is None or first.payload['prior'] is not None or first.payload['snapshot']['refund_kobo'] or first.payload['snapshot']['net_kobo']<=0:raise ValueError('Initial positive unrefunded settlement required')
    bank=_time(first.payload['at']);user=order.purchase.receipt.user
    membership=AcademicMembership.objects.select_related('unit__university').filter(user=user,verified=True,updated_at__lte=bank).first()
    evidence=SettledPaymentEvidenceM13.objects.create(provider='google',source_id=order.pk,settlement_id=first.pk,user=user,gross_kobo=order.amount_kobo,net_kobo=first.payload['snapshot']['net_kobo'],service_start=order.service_start,service_end=order.service_end,bank_at=bank,university=membership.unit.university if membership else None,membership_verified_at=membership.updated_at if membership else None,campus_attribution_verified=bool(membership))
    verify(evidence)
    receipt,_=CommerceReceiptM01.objects.get_or_create(provider='google_order',reference=order.order_id,defaults={'user':user,'sandbox':False,'amount_kobo':order.amount_kobo,'state':'verified','expires_at':order.service_end})
    if receipt.user_id!=user.pk or receipt.sandbox or receipt.amount_kobo!=order.amount_kobo:raise ValueError('Order receipt conflict')
    from .google_proration_review_r47 import reviewed
    if not order.refund_kobo and not funded_for(order) and not reviewed(order):
        from .google_settlement_m01 import google_commission
        google_commission(order)
    return 1


def capture_batch(limit=30):
    _gate()
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Bounded reward capture required')
    from .worker_run056y import checkpoint
    from .commerce_recovery_cases_m01 import observe
    from django.core.exceptions import ObjectDoesNotExist
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='google-itemised-reward-r47')
    last=cursor.window_start;rows=list(DomainEvent.objects.filter(kind=ORDER,pk__gt=last).order_by('pk')[:limit]);result={'captured':0,'review':0}
    for row in rows:
        checkpoint()
        try:result['captured']+=capture_one(row.payload['order'])
        except (ValueError,KeyError,TypeError,ObjectDoesNotExist):
            observe('google','itemised_reward_review',str(row.pk));result['review']+=1
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=last).update(window_start=rows[-1].pk if len(rows)==limit else 0,updated_at=timezone.now()):raise ValueError('Reward cursor changed')
    return result
