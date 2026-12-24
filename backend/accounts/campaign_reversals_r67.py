"""Reuse independently read-back provider cases for exact standalone bank debits.
No automated transfer, refund initiation, or net-settlement deduction.
"""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import ProviderCase055l,DomainEvent
from .campaign_checkout_r66 import settlement_data
from .commercial_collection_m15 import gate,lock


def _identity(invoice,row,*,allow_opay=False):
    p=row.snapshot
    if p.get("provider")=="opay" or row.provider_id.startswith("opay_"):
        if not allow_opay:raise ValueError("OPay grouped or generic case operation unsupported")
        from .opay_commercial_reversal_m51a import validate_case
        validate_case(invoice,row);return
    receipt=settlement_data(invoice)
    if row.kind not in ('refund','dispute') or not p.get('final_review') or p.get('linked_dispute') or p.get('commercial_campaign')!=invoice.payload['campaign'] or p.get('reference')!=receipt['reference'] or p.get('gross_kobo')!=receipt['gross_kobo'] or type(p.get('amount_kobo')) is not int or not 0<p['amount_kobo']<=receipt['gross_kobo'] or not p.get('occurred_at') or parse_datetime(p['occurred_at'])<parse_datetime(receipt['paid_at']):raise ValueError('Final independently verified commercial case required')


def case_for_post(invoice,case_id,*,allow_opay=False):
    if type(case_id) is not int or case_id<=0:raise ValueError('Provider case ID required')
    row=ProviderCase055l.objects.select_for_update().get(pk=case_id)
    _identity(invoice,row,allow_opay=allow_opay)
    if allow_opay and row.snapshot.get("provider")=="opay":
        from .opay_live_m51a import require_contract
        from .opay_reversal_m51a import FINAL_REVERSAL_CONTRACT_ACCEPTED
        require_contract()
        if FINAL_REVERSAL_CONTRACT_ACCEPTED is not True:raise ValueError("OPay final reversal contract not accepted")
    if row.status not in ('review','recorded') or (row.status=='review' and row.updated_at<timezone.now()-timedelta(hours=24)):raise ValueError('Fresh final provider case required')
    return row


def validate_posting(invoice,event):
    from .campaign_finance_r65 import POSTING
    p=event.payload;row=ProviderCase055l.objects.get(pk=p['provider_case']);_identity(invoice,row,allow_opay=p["operation"]=="provider_refund")
    if row.snapshot.get("provider")=="opay":
        from .opay_commercial_reversal_m51a import require_debit
        from cwic.models import BankMovement055m
        require_debit(invoice,row,BankMovement055m.objects.get(pk=p["movement"]).statement,p["evidence"])
    if row.status!='recorded' or parse_datetime(p['occurred_at'])<parse_datetime(row.snapshot['occurred_at']):raise ValueError('Commercial reversal posting identity conflict')
    from .split_case_rules_r74 import portion
    previous=list(DomainEvent.objects.filter(kind=POSTING,payload__provider_case=row.pk).exclude(pk=event.pk))
    if previous and (p['operation']!='provider_refund_allocate' or any(x.payload['operation']!='provider_refund_allocate' for x in previous)):raise ValueError('Duplicate standalone reversal')
    if p['amount_kobo']!=portion(row.snapshot['amount_kobo'],[(x.payload.get('batch') or x.key,x.payload['amount_kobo']) for x in previous],p.get('requested_amount')):raise ValueError('Case amount conflict')
    if 'requested_amount' in p and (p['operation']!='provider_refund_allocate' or not p.get('batch')):raise ValueError('Split case requires provider batch')


@transaction.atomic
def settle(actor,case_id,statement_id,digest,fee_part,reason,attested,*,advance_id=None,allocations=''):
    gate(actor);lock();row=ProviderCase055l.objects.select_for_update().get(pk=case_id);identity=row.snapshot.get('commercial_campaign')
    if not identity:raise ValueError('Commercial case required')
    from .campaign_checkout_r66 import billing
    _,invoice=billing(identity)
    if invoice.payload.get('route')=='m15':
        if fee_part!=row.snapshot.get('amount_kobo'):raise ValueError('M15 provider reversal applies only to the signed fee, not the separate reserve')
        from .commercial_reversal_r68 import settle as settle_m15
        return settle_m15(actor,identity,case_id,statement_id,digest,attested,advance_id=advance_id,allocations=allocations)
    if advance_id is not None or allocations:raise ValueError('Advance ID is only for M15 cases')
    from .campaign_finance_r65 import post
    return post(actor,identity,'provider_refund',digest,statement_id=statement_id,bucket=fee_part,reason=reason,attested=attested,provider_case_id=case_id)
