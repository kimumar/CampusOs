"""Case-linked exact standalone bank debit against a single provider M15 advance."""
from django.db import transaction
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent,BankStatementLine
from cwic.services import record_event
from .commercial_collection_m15 import gate,lock,refund
from .commercial_advance_r66 import advance_rows,return_advance,RETURN,state
from .models import CommercialAgreementM15,CommercialSettlementM15,CommercialRefundM15
from .campaign_checkout_r66 import billing
from .campaign_reversals_r67 import case_for_post
KIND='finance.m15_provider_reversal_r68'


def validate(row,agreement):
    if row.payload.get('parts') is not None:
        from .grouped_reversal_r72 import validate_group
        return validate_group(row,agreement)
    from cwic.models import ProviderCase055l
    from .campaign_reversals_r67 import _identity
    p=row.payload;c,invoice=billing(p['campaign']);case=ProviderCase055l.objects.get(pk=p['case'])
    if invoice.payload.get('route')!='m15' or invoice.pk!=agreement.pk or p['agreement']!=agreement.pk or case.status!='recorded' or row.key!=f'r68-m15-case:{case.pk}':raise ValueError('M15 case binding conflict')
    _identity(invoice,case,allow_opay=True)
    advance=advance_rows(agreement).get(pk=p['advance']);a=advance.payload
    if a.get('provider_reference')!=case.snapshot['reference']:raise ValueError('Original provider advance mismatch')
    if p['kind']=='return':
        event=DomainEvent.objects.get(pk=p['source'],kind=RETURN,payload__advance=advance.pk)
        amount=event.payload['amount_kobo'];movement_id=event.payload['movement']
    elif p['kind']=='refund':
        from .m15_receipt_r87 import earned_for
        refund_row=CommercialRefundM15.objects.get(pk=p['source'],settlement=earned_for(agreement,advance));amount=refund_row.amount_kobo;movement_id=refund_row.movement_id
    else:raise ValueError('Unknown M15 case posting')
    from cwic.models import BankMovement055m
    m=BankMovement055m.objects.select_related('statement').get(pk=movement_id)
    if amount!=case.snapshot['amount_kobo'] or m.statement_id!=p['statement'] or m.evidence_sha256!=p['evidence'] or m.statement.occurred_at<parse_datetime(case.snapshot['occurred_at']):raise ValueError('M15 case amount or bank evidence conflict')
    if case.snapshot.get('provider')=='opay':
        from .opay_commercial_reversal_m51a import require_debit
        require_debit(invoice,case,m.statement,p['evidence'])
        if a.get('batch') is not None or a.get('zero_batch') is not None or a['amount_kobo']!=case.snapshot['gross_kobo'] or advance_rows(agreement).count()!=1:raise ValueError('Grouped OPay reversal unsupported')
    if DomainEvent.objects.filter(kind=KIND,payload__kind=p['kind'],payload__source=p['source']).exclude(pk=row.pk).exists():raise ValueError('Duplicate M15 reversal attribution')
    return row


@transaction.atomic
def settle(actor,identity,case_id,statement_id,digest,attested,*,advance_id=None,allocations=''):
    gate(actor);lock();c,invoice=billing(identity)
    if invoice.payload.get('route')!='m15' or c.payload['state']!='closed' or attested is not True:raise ValueError('Closed M15 campaign and independent review required')
    a=CommercialAgreementM15.objects.select_for_update().get(pk=invoice.pk);case=case_for_post(invoice,case_id,allow_opay=True)
    rows=advance_rows(a).filter(payload__provider_reference=case.snapshot['reference'])
    if allocations:
        if case.snapshot.get('provider')=='opay':
            from .opay_grouped_r350 import RECEIPT
            if not DomainEvent.objects.filter(kind=RECEIPT,payload__campaign=identity).exists():
                raise ValueError('OPay standalone receipt requires its original standalone reversal route')
            from .opay_commercial_reversal_m51a import require_debit
            require_debit(invoice,case,BankStatementLine.objects.get(pk=statement_id),digest)
        if advance_id is not None:raise ValueError('Choose one allocation method')
        from .grouped_reversal_r72 import settle_group
        return settle_group(actor,c,a,case,statement_id,digest,allocations)
    key=f'r68-m15-case:{case.pk}';old=DomainEvent.objects.filter(kind=KIND,key=key).first()
    if old:
        if old.payload.get('parts') is not None:raise ValueError('Replay original reviewed allocations')
        if (old.payload['statement'],old.payload['evidence'])!=(statement_id,digest) or (advance_id is not None and old.payload['advance']!=advance_id):raise ValueError('Conflicting case replay')
        return validate(old,a)
    if advance_id is not None:
        if type(advance_id) is not int or advance_id<=0:raise ValueError('Exact reviewed advance ID required')
        e=rows.get(pk=advance_id)
    else:
        if rows.count()!=1:raise ValueError('Select independently reviewed original advance tranche; cross-tranche reversals require separate reconciliation')
        e=rows.get()
    if rows.count()>1 and state(a)['received']!=a.amount_kobo:raise ValueError('Complete receipt allocation before multi-tranche reversal')
    p=e.payload
    is_opay=case.snapshot.get('provider')=='opay'
    if is_opay and (rows.count()!=1 or advance_rows(a).count()!=1 or p.get('batch') is not None or p.get('zero_batch') is not None or p['amount_kobo']!=case.snapshot['gross_kobo']):raise ValueError('Grouped OPay reversal unsupported')
    if case.status=='recorded':raise ValueError('Case already recorded elsewhere')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    if line.signed_kobo!=-case.snapshot['amount_kobo'] or line.occurred_at<parse_datetime(case.snapshot['occurred_at']):raise ValueError('Exact separate provider reversal debit required')
    if is_opay:
        from .opay_commercial_reversal_m51a import require_debit
        require_debit(invoice,case,line,digest)
    # Existing unlinked refunds require separate historical attribution, not duplicate posting.
    from .m15_receipt_r87 import earned_for
    earned=earned_for(a,e)
    if earned:
        from .grouped_reversal_r72 import has_case_source
        if any(not has_case_source(a,'refund',r.pk) for r in earned.refunds.all()):raise ValueError('Unlinked historical refund requires review')
        source=refund(actor,earned.pk,statement_id,digest,True,opay_case_id=case.pk if is_opay else None);kind='refund'
    else:
        from .grouped_reversal_r72 import has_case_source
        if any(not has_case_source(a,'return',r.pk) for r in DomainEvent.objects.filter(kind=RETURN,payload__advance=e.pk)):raise ValueError('Unlinked historical return requires review')
        source=return_advance(actor,e.pk,statement_id,digest,True,opay_case_id=case.pk if is_opay else None);kind='return'
    case.status='recorded';case.save(update_fields=['status','updated_at'])
    row=record_event(key=key,kind=KIND,payload={'campaign':identity,'agreement':a.pk,'case':case.pk,'advance':e.pk,'kind':kind,'source':source.pk,'statement':statement_id,'evidence':digest})
    state(a);return validate(row,a)
