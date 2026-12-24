"""Owner-reviewed whole or split-case deductions from one real bank credit. No transfer.
The uploaded provider allocation report is a human attestation, not API proof.
Reuse the subscription and M15 reversal subledgers; the batch owns the bank entry.
"""
from datetime import timedelta
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent,ProviderCase055l,PaymentReversal055k,SettlementReversal055m,BankDebitReview055l,JournalEntry
from cwic.finance055k import source_evidence,verify_reversal_source
from .netted_rules_r73 import parse,review_link
from . import campaigns_r64 as svc
from .campaign_checkout_r66 import billing
from .campaign_reversals_r67 import case_for_post
from .models import CommercialAgreementM15,SubscriptionPayment
from .commercial_advance_r66 import advance_rows,state
from .grouped_reversal_r72 import _available,settle_group,validate_group
from .grouped_reversal_rules_r72 import exact_parts
from .split_case_rules_r74 import portion, remaining
KIND='finance.netted_subscription_r73'


def request_fields(x):
    return {k:x[k] for k in ('case','route','evidence','parts','current','requested_amount') if k in x}

def subscription_matched(reversal):
    return DomainEvent.objects.filter(kind=KIND,payload__reversal=reversal).exists()


def subscription_case(case,*,locked=True):
    p=case.snapshot
    if case.kind not in ('refund','dispute') or not p.get('final_review') or p.get('linked_dispute') or p.get('commercial_campaign'):raise ValueError('Final subscription case required')
    payments=SubscriptionPayment.objects
    if locked:payments=payments.select_for_update()
    payment=payments.get(external_reference=p['reference'],verified=True,verified_at__isnull=False)
    from .models import CommerceReceiptM01
    if payment.amount_ngn*100!=p['gross_kobo'] or not CommerceReceiptM01.objects.filter(payment=payment,provider='paystack',sandbox=False,reference=p['reference'],amount_kobo=p['gross_kobo']).exists():raise ValueError('Exact live subscription required')
    return payment


def plan(raw,line,digest,allocations,snapshot,direct):
    requested=parse(raw);out=[];seen={x['case'] for x in direct};docs={digest}|{x['evidence'] for x in direct};reserved={}
    if requested and not snapshot:raise ValueError('Independent provider batch readback required')
    for item in requested:
        case=ProviderCase055l.objects.select_for_update().get(pk=item['case']);p=case.snapshot
        if case.pk in seen or item['evidence'] in docs:raise ValueError('Unique case and separate evidence required')
        seen.add(case.pk);docs.add(item['evidence']);source_evidence(item['evidence'])
        from .campaign_finance_r65 import evidence
        evidence(item['evidence'])
        if DomainEvent.objects.filter(kind=KIND,payload__evidence=item['evidence']).exists():raise ValueError('Case allocation evidence already used')
        if case.status not in ('review','recorded') or (case.status=='review' and case.updated_at<timezone.now()-timedelta(hours=24)) or line.occurred_at<parse_datetime(p['occurred_at']):raise ValueError('Fresh final case and chronological settlement required')
        item['amount']=portion(p['amount_kobo'],[],item.get('requested_amount'))
        if item['route']=='m15':
            identity=p['commercial_campaign'];campaign,invoice=billing(identity)
            if invoice.payload.get('route')!='m15' or campaign.payload['state'] not in ('closed','rejected'):raise ValueError('Closed M15 campaign required')
            case_for_post(invoice,case.pk)
            from .grouped_reversal_r72 import case_parts
            previous=case_parts(case)
            if (case.status=='recorded')!=bool(previous):raise ValueError('Case already recorded elsewhere')
            item['amount']=portion(p['amount_kobo'],previous,item.get('requested_amount'))
            agreement=CommercialAgreementM15.objects.get(pk=invoice.pk)
            if item.get('current'):
                a=allocations.get(identity);key=('current',agreement.pk)
                if not a or a.get('route')!='m15' or a['invoice']!=agreement.pk or a['prior'] or a['gross']!=agreement.amount_kobo or state(agreement)['received'] or previous or item['amount']>a['gross']-reserved.get(key,0):raise ValueError('Exact new whole advance required for current-batch deduction')
                reserved[key]=reserved.get(key,0)+item['amount']
            else:
                if identity in allocations or state(agreement)['received']!=agreement.amount_kobo:raise ValueError('Reconcile original advances first or explicitly use current')
                rows=advance_rows(agreement).filter(payload__provider_reference=p['reference'])
                exact_parts(item['amount'],item['parts'],{e.pk:_available(agreement,e)-reserved.get(e.pk,0) for e in rows})
                for ident,n in item['parts']:reserved[ident]=reserved.get(ident,0)+n
            item.update(agreement=agreement.pk,campaign=identity)
        else:
            payment=subscription_case(case);item['payment']=payment.pk
            if case.status=='recorded':
                rev=PaymentReversal055k.objects.select_for_update().get(reference=f'paystack:{case.kind}:{case.provider_id}',payment=payment)
                check_reversal(case,rev,line,amount=item['amount'])
            elif subscription_matched_by_case(case.pk):raise ValueError('Existing case allocation requires review')
        item['provider_link']=review_link(case.kind,int(case.provider_id),snapshot['id'],item['amount'])
        out.append(item)
    return out


def subscription_matched_by_case(case):
    return DomainEvent.objects.filter(kind=KIND,payload__case=case).exists()

def check_reversal(case,rev,line,*,existing=None,amount=None):
    p=case.snapshot
    if rev.amount_kobo!=p['amount_kobo'] or rev.kind!=('refund' if case.kind=='refund' else 'chargeback') or rev.occurred_at!=parse_datetime(p['occurred_at']) or rev.reference!=f'paystack:{case.kind}:{case.provider_id}':raise ValueError('Subscription reversal identity mismatch')
    verify_reversal_source(rev,rev.payment)
    if JournalEntry.objects.get(reference=f'reversal:{rev.pk}').occurred_at>line.occurred_at or SettlementReversal055m.objects.filter(reversal=rev).exists() or BankDebitReview055l.objects.filter(reversal=rev).exists():raise ValueError('Reversal already allocated or posted after settlement')
    rows=list(DomainEvent.objects.filter(kind=KIND,payload__reversal=rev.pk).exclude(pk=existing))
    if any(x.payload['case']!=case.pk for x in rows):raise ValueError('Reversal allocated to different case')
    portion(rev.amount_kobo,[(x.payload['batch'],x.payload['amount']) for x in rows],amount)


def resolved_parts(batch,item):
    if not item.get('current'):return item['parts']
    from .commercial_advance_r66 import ADVANCE
    if item['route']!='m15' or item['parts']!=[]:raise ValueError('Invalid current-batch marker')
    a=DomainEvent.objects.get(kind=ADVANCE,payload__batch=batch.pk,payload__agreement=item['agreement'])
    return [[a.pk,item['amount']]]


def post(actor,batch,m,item):
    case=ProviderCase055l.objects.get(pk=item['case'])
    if item['route']=='m15':
        agreement=CommercialAgreementM15.objects.get(pk=item['agreement']);campaign=svc.latest('campaign',item['campaign'])
        parts=resolved_parts(batch,item)
        raw='\n'.join(f'{i},{n}' for i,n in parts)
        return settle_group(actor,campaign,agreement,case,m.statement_id,item['evidence'],raw,batch=batch,movement=m,portion_amount=item.get('requested_amount'),current=item.get('current',False))
    return post_subscription_case(actor,batch,m.statement,item,case)

def post_subscription_case(actor,batch,context,item,case):
    from cwic.provider_cases055l import confirm_case
    if case.status=='recorded':
        rev=PaymentReversal055k.objects.get(reference=f'paystack:{case.kind}:{case.provider_id}')
    else:
        rev=confirm_case(actor=actor,case_id=case.pk,evidence=item['evidence'])
    check_reversal(case,rev,context,amount=item['amount'])
    if rev.payment_id!=item['payment']:raise ValueError('Payment changed')
    key=f'r73-netted-subscription:{case.pk}'+(f':{batch.pk}' if 'requested_amount' in item else '')
    return DomainEvent.objects.create(key=key,kind=KIND,payload={'batch':batch.pk,'case':case.pk,'reversal':rev.pk,'evidence':item['evidence'],'amount':item['amount']})


def validate(batch,m):
    from .commercial_reversal_r68 import KIND as M15
    rows=batch.payload.get('netted',[]);seen=set();expected_sub=set();expected_m15=set()
    for item in rows:
        case=ProviderCase055l.objects.get(pk=item['case']);source_evidence(item['evidence'])
        if case.pk in seen or case.status!='recorded' or not case.snapshot.get('final_review') or case.snapshot.get('linked_dispute') or item['amount']!=item.get('requested_amount',case.snapshot['amount_kobo']) or item['amount']>case.snapshot['amount_kobo'] or item['provider_link']!=review_link(case.kind,int(case.provider_id),batch.payload['provider_batch']['id'],item['amount']):raise ValueError('Netted provider case mismatch')
        seen.add(case.pk)
        if item['route']=='m15':
            row=DomainEvent.objects.get(kind=M15,payload__case=case.pk,payload__batch=batch.pk);expected_m15.add(row.pk)
            validate_group(row,CommercialAgreementM15.objects.get(pk=item['agreement']))
        elif item['route']=='subscription':
            row=DomainEvent.objects.get(kind=KIND,payload__case=case.pk,payload__batch=batch.pk);expected_sub.add(row.pk)
            rev=PaymentReversal055k.objects.get(pk=row.payload['reversal'],payment_id=item['payment']);p=case.snapshot
            if subscription_case(case,locked=False).pk!=rev.payment_id:raise ValueError('Original subscription receipt mismatch')
            if rev.payment.external_reference!=p['reference'] or rev.payment.amount_ngn*100!=p['gross_kobo'] or row.payload!={'batch':batch.pk,'case':case.pk,'reversal':rev.pk,'evidence':item['evidence'],'amount':item['amount']}:raise ValueError('Netted subscription source mismatch')
            expected_key=f'r73-netted-subscription:{case.pk}'+(f':{batch.pk}' if 'requested_amount' in item else '')
            if row.key!=expected_key:raise ValueError('Netted subscription allocation identity mismatch')
            check_reversal(case,rev,m.statement,existing=row.pk,amount=item['amount'])
        else:raise ValueError('Unknown netted route')
    from .models import CommercialRefundM15
    expected_refunds={part['source'] for entry in DomainEvent.objects.filter(pk__in=expected_m15) for part in entry.payload['parts'] if part['kind']=='refund'}
    if expected_refunds!=set(CommercialRefundM15.objects.filter(movement=m).values_list('pk',flat=True)):raise ValueError('Unbound M15 batch refund')
    if expected_sub!=set(DomainEvent.objects.filter(kind=KIND,payload__batch=batch.pk).values_list('pk',flat=True)) or expected_m15!=set(DomainEvent.objects.filter(kind=M15,payload__batch=batch.pk).values_list('pk',flat=True)):raise ValueError('Unbound netted case')
