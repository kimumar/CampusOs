"""Owner-mediated one-time sponsorship order and reviewed standalone bank credit.
The sponsor is not a student subscription customer. The receipt user is the
operator; the merchant userId is a stable sponsor identifier, not a wallet ID.
No automatic refund, recurring debit, external bank API or new accounting engine.
"""
from uuid import uuid4
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankStatementLine, BankMovement055m, BankSettlement, FinanceAttachment
from cwic.services import record_event
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from .models import SponsorshipAgreementM05 as Agreement, CommerceReceiptM01
from .commercial_collection_m15 import lock
from . import opay_live_m51a as live
from .opay_contract_m51a import Quote, LiveClient, OPayContractError, corroborate_callback
from .opay_checkout_rules_m51a import recovery_order, sandbox_verdict, reconcile_transition
from .opay_bank_rules_m51a import reviewed_credit
from .sponsorship_rules_m05 import contract_total, provider_funding_lines

INTENT='finance.opay_sponsor_intent_m51a'
CREDIT='finance.opay_sponsor_credit_m51a'
CREDIT_KINDS=(CREDIT,'finance.opay_reviewed_single_credit_m51a','finance.opay_subscription_bank_credit_m51a')


def intent(row):
    return DomainEvent.objects.filter(key=f'opay-sponsor-intent:{row.pk}',kind=INTENT).first()


def block_alternative(row):
    if intent(row):raise ValueError('Existing OPay sponsorship reservation requires reconciliation')


def block_generic_return(row):
    if intent(row):raise ValueError('OPay sponsorship return requires accepted final provider case contract')


def available(actor):
    from .sponsorship_m05 import enabled
    from .group_f_r75 import activation_ready
    from .payment_control_r176 import allows
    from .platform_checkout_rules_m25c import verified_public_origin
    try:live.credentials();live.callback_url()
    except ValueError:return False
    return bool(enabled() and actor.is_active and actor.is_staff and actor.is_superuser
        and getattr(settings,'CW_OPAY_LIVE_ENABLED',False) and activation_ready() and allows('website')
        and verified_public_origin(getattr(settings,'CAMPUS_WALK_PUBLIC_URL','')))


def _invoice(row):
    from .invoices_m15_r12 import check_funding
    check_funding(row)
    e=DomainEvent.objects.get(key=f'r12-invoice:{row.pk}',kind='business.sponsorship_invoice_r12')
    if (e.payload.get('agreement'),e.payload.get('reference'),e.payload.get('currency'),e.payload.get('amount_kobo'))!=(row.pk,row.reference,'NGN',contract_total(row.seat_count,row.unit_kobo)):
        raise OPayContractError('Frozen sponsorship invoice mismatch')
    source_evidence(row.contract_evidence)
    return e


def _binding(row,invoice,quote,merchant,operator):
    if quote.account_id!=f'sponsor-{row.sponsor_id}' or quote.amount_kobo!=invoice.payload['amount_kobo']:
        raise OPayContractError('Sponsorship quote mismatch')
    return {'provider':'opay','environment':'live','agreement':row.pk,'sponsor':row.sponsor_id,
        'university':row.university_id,'invoice':invoice.pk,'contract':row.contract_evidence,
        'account':quote.account_id,'operator':str(operator),'reference':quote.reference,
        'amount_kobo':quote.amount_kobo,'method':quote.method,'merchant':merchant}


def _bound(row,cred=None,*,locked=False):
    e=intent(row)
    if not e:raise OPayContractError('No sponsorship reservation')
    b=e.payload;invoice=_invoice(row)
    q=Quote(b['reference'],b['amount_kobo'],b['account'],b['method'])
    if (not isinstance(b['merchant'],str) or len(b['merchant'])!=64
            or b!=_binding(row,invoice,q,b['merchant'],b['operator'])
            or (cred is not None and b['merchant']!=live.merchant_digest(cred.merchant_id))):
        raise OPayContractError('Sponsorship reservation identity conflict')
    receipts=CommerceReceiptM01.objects
    if locked:receipts=receipts.select_for_update()
    r=receipts.get(provider='opay',sandbox=False,reference=q.reference,user_id=b['operator'],amount_kobo=q.amount_kobo,payment__isnull=True)
    return e,r,q,b


def _owner(actor):
    from .sponsorship_m05 import require_enabled
    require_enabled(actor)


def start(actor,agreement_id,method,authorize_commit):
    cred=live.credentials();target=live.callback_url()
    if not available(actor):raise OPayContractError('Sponsorship checkout unavailable')
    with transaction.atomic():
        authorize_commit();_owner(actor);lock();row=Agreement.objects.select_for_update().get(pk=agreement_id)
        if not available(actor):raise OPayContractError('Sponsorship checkout unavailable')
        from .sponsor_invoice_r14 import has_installments
        if row.state!='draft' or row.movement_id or not row.sponsor.active or intent(row) or has_installments(row):
            raise OPayContractError('Unfunded, unreserved sponsorship required')
        invoice=_invoice(row)
        due=parse_datetime(invoice.payload['due'])
        if due is None or timezone.is_naive(due) or due<=timezone.now():raise OPayContractError('Current invoice required')
        renewal=DomainEvent.objects.filter(kind='finance.sponsor_renewal_draft',payload__agreement=row.pk).first()
        if renewal:
            prior=Agreement.objects.select_for_update().filter(pk=renewal.payload['previous'],sponsor_id=row.sponsor_id,university_id=row.university_id,state='active',movement__isnull=False,ends_at__lte=timezone.now()).first()
            if prior is None:raise OPayContractError('Prior funded period must end before collecting renewal')
            require_delivery(prior)
        q=Quote('opay_'+uuid4().hex,invoice.payload['amount_kobo'],f'sponsor-{row.sponsor_id}',method)
        b=_binding(row,invoice,q,live.merchant_digest(cred.merchant_id),actor.pk)
        record_event(key=f'opay-sponsor-intent:{row.pk}',kind=INTENT,payload=b)
        CommerceReceiptM01.objects.create(user=actor,provider='opay',sandbox=False,reference=q.reference,amount_kobo=q.amount_kobo,state='initial')
    status,instructions=LiveClient(cred).create(q,target,product_name='Campus Walk sponsorship invoice')
    order=recovery_order(status,q)
    if status.status!='PENDING' or status.voided:raise OPayContractError('Unexpected sponsorship creation state')
    with transaction.atomic():
        authorize_commit();_owner(actor);lock();row=Agreement.objects.select_for_update().get(pk=agreement_id)
        _,r,cq,cb=_bound(row,cred,locked=True)
        if (cq,cb)!=(q,b):raise OPayContractError('Sponsorship reservation changed')
        live._claim(q,b,order)
        if r.state in ('verified','review'):return {}
        if r.state not in ('initial','pending'):raise OPayContractError('Sponsorship receipt changed')
        r.state='pending';r.save(update_fields=['state','checked_at'])
    if 'qr_text' in instructions:
        from .opay_checkout_m51a import _qr_image
        return {'qr_image':_qr_image(instructions['qr_text'])}
    return instructions


def callback_agreement(reference):
    rows=list(DomainEvent.objects.filter(kind=INTENT,payload__reference=reference)[:2])
    if len(rows)>1:raise OPayContractError('Ambiguous sponsorship reference')
    return rows[0].payload['agreement'] if rows else None


def reconcile(agreement_id,*,actor=None,authorize_commit=None,signed=None):
    if signed is None and (actor is None or authorize_commit is None):raise PermissionError('Owner review or authenticated callback required')
    cred=live.credentials()
    with transaction.atomic():
        if actor is not None:_owner(actor)
        lock();row=Agreement.objects.select_for_update().get(pk=agreement_id)
        _,r,q,b=_bound(row,cred,locked=True);order=live._order(q,b,allow_missing=True)
        if signed is not None and (signed.get('reference')!=q.reference or signed.get('amount')!=str(q.amount_kobo) or signed.get('currency')!='NGN' or (order and signed.get('transactionId')!=order)):
            raise OPayContractError('Sponsorship callback identity conflict')
        if r.state=='review':return 'review'
        if signed is None and r.checked_at>timezone.now()-live.INTERVAL:return 'throttled'
        r.save(update_fields=['checked_at']);stamp=r.checked_at
    client=LiveClient(cred)
    status=client.status(q,order) if order else client.status_by_reference(q)
    recovered=recovery_order(status,q,signed);verdict=sandbox_verdict(status,q,recovered)
    if signed is not None:
        if signed.get('refunded') is True or signed.get('status') in ('FAIL','CLOSE'):verdict='review'
        elif verdict=='verified':corroborate_callback(signed,status,q,recovered)
    with transaction.atomic():
        if actor is not None:authorize_commit();_owner(actor)
        lock();row=Agreement.objects.select_for_update().get(pk=agreement_id)
        _,r,cq,cb=_bound(row,cred,locked=True)
        if (cq,cb)!=(q,b):raise OPayContractError('Sponsorship reservation changed')
        existing=live._order(q,b,allow_missing=True)
        if existing is not None and existing!=recovered:raise OPayContractError('Conflicting sponsorship order')
        state=reconcile_transition(r.state,verdict,superseded=r.checked_at!=stamp)
        if state=='superseded':return state
        live._claim(q,b,recovered)
        if state=='verified' and r.state!='verified':
            if verdict!='verified':raise OPayContractError('Independent sponsorship readback required')
            record_event(key='opay-sponsor-success:'+q.reference,kind=live.SUCCESS,payload={**b,'order':recovered,'status':'SUCCESS','voided':False})
        r.state=state;r.save(update_fields=['state','checked_at'])
        if actor is not None:
            from .business_m09 import audit
            audit('opay_sponsor_readback',{'actor':str(actor.pk),'agreement':row.pk,'receipt':r.pk,'state':state})
        return state


def _credit(row,line,*,order,gross,fee,net,paid_at,report,bank,locked=False):
    from .opay_grouped_sponsor_r351 import events
    if row.grouped_funding or events(row).exists():raise ValueError('Grouped sponsorship allocation already reserved')
    e,r,q,b=_bound(row,locked=locked)
    if live._order(q,b)!=order:raise ValueError('Sponsorship provider order mismatch')
    success=live._lookup('opay-sponsor-success:'+q.reference,live.SUCCESS)
    p=reviewed_credit(b,success,order=order,gross=gross,fee=fee,net=net,statement_net=line.signed_kobo,
        paid_at=paid_at,reserved_at=e.created_at,statement_at=line.occurred_at,report_digest=report,bank_digest=bank)
    if row.contract_evidence in (report,bank):raise ValueError('Independent sponsorship evidence required')
    source_evidence(report);source_evidence(bank)
    return {**p,'agreement':row.pk,'invoice':b['invoice'],'sponsor':row.sponsor_id,'statement':line.pk,'bank_reference':line.bank_reference},r


def proof(row,line,bank,*,posting=False):
    """Returns gross and journal lines for existing sponsor writer/read projection."""
    if not intent(row):return None
    if posting:live.require_contract()
    e=DomainEvent.objects.filter(key=f'opay-sponsor-credit:{row.pk}',kind=CREDIT).first()
    if e is None:raise ValueError('Independent reviewed sponsorship bank credit required')
    p=e.payload
    expected,r=_credit(row,line,order=p['provider_id'],gross=p['gross_kobo'],fee=p['fee_kobo'],net=p['net_kobo'],paid_at=parse_datetime(p['paid_at']),report=p['report_evidence'],bank=bank,locked=posting)
    if p!=expected or (posting and r.state!='verified') or r.state not in ('verified','review'):
        raise ValueError('Sponsorship credit identity or provider state conflict')
    if BankStatementLine.objects.filter(bank_reference=line.bank_reference).exclude(pk=line.pk).exists():raise ValueError('Ambiguous bank reference')
    return p['gross_kobo'],provider_funding_lines(contract_total(row.seat_count,row.unit_kobo),p['gross_kobo'],p['fee_kobo'],p['net_kobo'])


def require_delivery(row):
    if not intent(row):return
    live.require_contract()
    if not row.movement_id:raise ValueError('Sponsorship bank funding required')
    from .sponsor_invoice_r14 import installments
    if installments(row)!=contract_total(row.seat_count,row.unit_kobo):raise ValueError('Incomplete sponsorship funding')
    _,r,_,_=_bound(row)
    if r.state!='verified':raise ValueError('Adverse sponsorship receipt requires owner review')


@transaction.atomic
def fund(actor,agreement_id,statement_id,order,gross,fee,net,paid_at,report,bank,attested):
    live.require_contract();_owner(actor);lock()
    if attested is not True:raise ValueError('Independent provider and bank review required')
    row=Agreement.objects.select_for_update().get(pk=agreement_id)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,bank)
    p,r=_credit(row,line,order=order,gross=gross,fee=fee,net=net,paid_at=paid_at,report=report,bank=bank,locked=True)
    key=f'opay-sponsor-credit:{row.pk}';old=DomainEvent.objects.filter(key=key).first()
    if old:
        if old.kind!=CREDIT or old.payload!=p or not row.movement_id or row.movement.statement_id!=line.pk:raise ValueError('Conflicting sponsorship credit retry')
        from .sponsor_invoice_r14 import installments
        if installments(row)!=gross:raise ValueError('Sponsorship replay journal mismatch')
        return row
    if r.state!='verified':raise ValueError('Adverse sponsorship receipt requires review')
    from .campaign_finance_r65 import evidence
    for digest in sorted((report,bank)):
        FinanceAttachment.objects.select_for_update().get(sha256=digest);evidence(digest)
        if BankSettlement.objects.filter(evidence_sha256=digest).exists() or BankMovement055m.objects.filter(evidence_sha256=digest).exists():raise ValueError('Evidence already allocated')
    for field in ('report_evidence','bank_evidence'):
        if DomainEvent.objects.filter(kind__in=CREDIT_KINDS,**{f'payload__{field}__in':(report,bank)}).exists():raise ValueError('Evidence already allocated')
    if BankStatementLine.objects.filter(bank_reference=line.bank_reference).exclude(pk=line.pk).exists() or BankSettlement.objects.filter(bank_reference=line.bank_reference).exists() or BankMovement055m.objects.filter(statement__bank_reference=line.bank_reference).exists():raise ValueError('Ambiguous or allocated bank reference')
    record_event(key=key,kind=CREDIT,payload=p)
    from .sponsorship_m05 import fund as existing_fund
    return existing_fund(actor,row.pk,line.pk,bank)
