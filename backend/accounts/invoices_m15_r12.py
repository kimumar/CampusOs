"""Invoice projection over exact existing sponsorship funding and return journals."""
from django.db import transaction
from django.db.models import Sum,Q
from django.utils import timezone
from cwic.models import DomainEvent,JournalLine
from cwic.services import record_event
from .models import SponsorshipAgreementM05
from .business_m09 import owner
from .sponsorship_rules_m05 import contract_total
from .r12_rules import invoice_state
from django.utils.dateparse import parse_datetime

@transaction.atomic
def issue(actor,agreement_id,due):
    owner(actor);row=SponsorshipAgreementM05.objects.select_for_update().get(pk=agreement_id)
    if row.state!='draft' or row.movement_id or not due or timezone.is_naive(due) or due<=timezone.now():raise ValueError('Unfunded agreement and future due date required')
    payload={'agreement':row.pk,'reference':row.reference,'amount_kobo':contract_total(row.seat_count,row.unit_kobo),'currency':'NGN','due':due.isoformat(),'actor':str(actor.pk)}
    old=DomainEvent.objects.filter(key=f'r12-invoice:{row.pk}').first()
    if old:
        if any(old.payload.get(k)!=v for k,v in payload.items() if k!='actor'):raise ValueError('Invoice already issued with different terms')
        return old
    return record_event(key=f'r12-invoice:{row.pk}',kind='business.sponsorship_invoice_r12',payload=payload)

@transaction.atomic
def void(actor,agreement_id,reason):
    owner(actor);row=SponsorshipAgreementM05.objects.select_for_update().get(pk=agreement_id)
    invoice=DomainEvent.objects.get(key=f'r12-invoice:{row.pk}')
    from .sponsor_invoice_r14 import installments
    from .opay_sponsor_m51a import block_alternative
    block_alternative(row)
    if installments(row) or row.movement_id or row.state!='draft' or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Only unpaid draft invoices can be voided')
    return record_event(key=f'r12-invoice-void:{row.pk}',kind='business.sponsorship_invoice_void_r12',payload={'invoice':invoice.pk,'actor':str(actor.pk),'reason':reason.strip()})

def check_funding(row):
    invoice=DomainEvent.objects.filter(key=f'r12-invoice:{row.pk}').first()
    if DomainEvent.objects.filter(key=f'r12-invoice-void:{row.pk}').exists():raise ValueError('Invoice voided; create a new agreement')
    if invoice and invoice.payload['amount_kobo']!=contract_total(row.seat_count,row.unit_kobo):raise ValueError('Invoice terms changed')

def projection(invoice):
    row=SponsorshipAgreementM05.objects.select_related('movement__statement','sponsor').get(pk=invoice.payload['agreement'])
    from .sponsor_invoice_r14 import installments,returned as returned_amount
    if invoice.payload['amount_kobo']!=contract_total(row.seat_count,row.unit_kobo):raise ValueError('Invoice terms changed')
    funded=installments(row)
    from .sponsorship_accounting_r38 import balances
    recognized,consumed_refunded=balances(row)
    returned=returned_amount(row)+consumed_refunded
    state=invoice_state(voided=DomainEvent.objects.filter(key=f'r12-invoice-void:{row.pk}').exists(),funded=funded,returned=returned,total=invoice.payload['amount_kobo'],due=parse_datetime(invoice.payload['due']),now=timezone.now())
    if row.state=='revoked' and not returned and funded<invoice.payload['amount_kobo']:state='cancelled_awaiting_review'
    return {**invoice.payload,'invoice_id':invoice.pk,'sponsor':row.sponsor.name,'funded_kobo':funded,'returned_kobo':returned,'recognized_service_kobo':recognized,'consumed_refund_kobo':consumed_refunded,'outstanding_kobo':0 if row.state=='revoked' else invoice.payload['amount_kobo']-funded,'state':state}
