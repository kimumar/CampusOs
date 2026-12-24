"""Explicit owner-reviewed evidence workflows. All journals post in an open period."""
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .models import (BankBalanceProof055m,BankMovement055m,BankStatementLine,BankDebitReview055l,
                     PayoutBankMatch,FinanceClose,JournalLine,ExpenseEvidence,ExpenseFX055m,
                     PaymentReversal055k)
from .finance053 import check
from .finance055k import source_evidence
from .finance_rules055m import statement_digest,statement_proof,movement_lines,fx_conversion,money
from .services import post_journal


def unmatched(q):
    return q.filter(settlement__isnull=True).exclude(pk__in=BankDebitReview055l.objects.values('statement_id')).exclude(pk__in=PayoutBankMatch.objects.values('statement_id')).exclude(pk__in=BankMovement055m.objects.values('statement_id'))


def ledger_balance(boundary,account='bank'):
    totals=JournalLine.objects.filter(account=account,entry__occurred_at__lt=boundary).aggregate(d=Sum('debit_kobo'),c=Sum('credit_kobo'))
    return (totals['d'] or 0)-(totals['c'] or 0)


def proof_values(start,end,opening,closing):
    if timezone.is_naive(start) or timezone.is_naive(end) or not start<end<=timezone.now():raise ValueError('Valid historical period required')
    q=BankStatementLine.objects.filter(occurred_at__gte=start,occurred_at__lt=end)
    if unmatched(q).exists():raise ValueError('Unmatched statement movements')
    movement=q.aggregate(n=Sum('signed_kobo'))['n'] or 0
    # Compare each source mapping to the exact posted bank journal, not only net totals.
    # A pair of omitted offsetting movements must not be hidden by a zero difference.
    expected={}
    def add(ref,amount):
        if ref in expected or len(expected)>=100000:raise ValueError('Duplicate mapping or period exceeds safe review size')
        expected[ref]=amount
    for ident,n in q.filter(settlement__isnull=False).values_list('settlement_id','signed_kobo').iterator(chunk_size=1000):add(f'bank-settlement:{ident}',n)
    for ident,n in PayoutBankMatch.objects.filter(statement__in=q).values_list('pk','statement__signed_kobo').iterator(chunk_size=1000):add(f'bank-payout:{ident}',n)
    for exp,rev,n in BankDebitReview055l.objects.filter(statement__in=q).values_list('expense_id','reversal_id','statement__signed_kobo').iterator(chunk_size=1000):add(f'expense:{exp}' if exp else f'bank-refund:{rev}',n)
    for ref,n in BankMovement055m.objects.filter(statement__in=q).values_list('journal__reference','statement__signed_kobo').iterator(chunk_size=1000):add(ref,n)
    if len(expected)!=q.count():raise ValueError('Statement has overlapping or missing source allocations')
    for ref,d,c in JournalLine.objects.filter(account='bank',entry__occurred_at__gte=start,entry__occurred_at__lt=end).order_by().values('entry__reference').annotate(d=Sum('debit_kobo'),c=Sum('credit_kobo')).values_list('entry__reference','d','c').iterator(chunk_size=1000):
        if expected.pop(ref,None)!=d-c:raise ValueError('Unmatched or differing bank journal in reviewed period')
    if expected:raise ValueError('Bank journal dates or mappings differ from reviewed statement period')
    result=statement_proof(opening,closing,movement,ledger_balance(start),ledger_balance(end))
    result['statement_digest']=statement_digest(q.order_by('fingerprint').values_list('fingerprint','signed_kobo').iterator(chunk_size=1000))
    return result


@transaction.atomic
def approve_balance(*,actor,start,end,opening,closing,evidence):
    check(actor,'bank balance proof',end,evidence);source_evidence(evidence)
    lock,_=FinanceClose.objects.get_or_create(pk=1);lock=FinanceClose.objects.select_for_update().get(pk=lock.pk)
    if lock.closed_before and start!=lock.closed_before:raise ValueError('Start must equal preceding close')
    if lock.closed_before is None and (JournalLine.objects.filter(account='bank',entry__occurred_at__lt=start).exists() or BankStatementLine.objects.filter(occurred_at__lt=start).exists()):raise ValueError('First proof must cover all existing bank activity; opening balances need reviewed posting')
    values=proof_values(start,end,opening,closing)
    if not values['matches']:raise ValueError('External balances, imported movements and ledger do not reconcile')
    defaults=dict(period_start=start,opening_kobo=opening,closing_kobo=closing,movement_kobo=values['statement_movement_kobo'],statement_digest=values['statement_digest'],evidence_sha256=evidence,reviewed_by=actor)
    row,new=BankBalanceProof055m.objects.get_or_create(period_end=end,defaults=defaults)
    if not new and any(getattr(row,k)!=v for k,v in defaults.items()):raise ValueError('Existing proof differs; use a separately reviewed boundary')
    return row


def check_close_proof(boundary, previous):
    proof=BankBalanceProof055m.objects.filter(period_end=boundary).first()
    if not proof or (previous and proof.period_start!=previous):raise ValueError('Approve external bank balance proof before closing')
    if previous is None and (JournalLine.objects.filter(account='bank',entry__occurred_at__lt=proof.period_start).exists() or BankStatementLine.objects.filter(occurred_at__lt=proof.period_start).exists()):raise ValueError('First proof no longer covers all bank activity')
    source_evidence(proof.evidence_sha256)
    v=proof_values(proof.period_start,proof.period_end,proof.opening_kobo,proof.closing_kobo)
    if not v['matches'] or v['statement_digest']!=proof.statement_digest:raise ValueError('Statement or ledger changed after balance review')
    return proof


@transaction.atomic
def record_bank_movement(*,actor,statement_id,kind,evidence,partner_id=None):
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    old=BankMovement055m.objects.filter(statement=line).first()
    if old:
        if (old.kind,old.evidence_sha256,old.partner_id)!=(kind,evidence,partner_id):raise ValueError('Movement already classified differently')
        return old
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Statement already matched')
    lines=movement_lines(kind,line.signed_kobo)
    # All recovery and tax operations share the same posting lock as journal writes.
    lock,_=FinanceClose.objects.get_or_create(pk=1);FinanceClose.objects.select_for_update().get(pk=lock.pk)
    if kind=='commission_recovery':
        from accounts.models import ReferralPartner
        if not partner_id or not ReferralPartner.objects.filter(pk=partner_id).exists():raise ValueError('Existing partner required')
        # Source receivable balances remain partner-specific; prior recoveries are not applied twice.
        due=PaymentReversal055k.objects.filter(payment__referralreward__partner_id=partner_id,commission_paid=True,recorded_at__lte=timezone.now()).aggregate(n=Sum('commission_kobo'))['n'] or 0
        # Do not credit recovery before the source receivable was posted.
        ids=PaymentReversal055k.objects.filter(payment__referralreward__partner_id=partner_id,commission_paid=True).values_list('pk',flat=True)
        if JournalLine.objects.filter(account='partner_receivable',entry__reference__in=[f'reversal:{i}' for i in ids],entry__occurred_at__gt=line.occurred_at).exists():raise ValueError('Historical recovery needs current-period review')
        recovered=BankMovement055m.objects.filter(kind=kind,partner_id=partner_id).aggregate(n=Sum('statement__signed_kobo'))['n'] or 0
        if line.signed_kobo>due-recovered:raise ValueError('Recovery exceeds recorded partner receivable')
    elif partner_id is not None:raise ValueError('Partner only applies to commission recoveries')
    if kind=='tax_payment':
        if JournalLine.objects.filter(account='tax_payable',entry__occurred_at__gt=line.occurred_at).exists():raise ValueError('Historical tax payment needs chronological review')
        if -line.signed_kobo>-ledger_balance(line.occurred_at,'tax_payable'):raise ValueError('Tax payment exceeds assessed liability at posting date')
    j=post_journal(reference=f'bank-movement:{line.pk}',occurred_at=line.occurred_at,description='Evidence-reviewed '+kind.replace('_',' '),lines=lines)
    return BankMovement055m.objects.create(statement=line,journal=j,kind=kind,partner_id=partner_id,evidence_sha256=evidence,reviewed_by=actor)


@transaction.atomic
def assess_tax(*,actor,reference,amount,date,evidence,reason):
    # Owner enters accountant-reviewed actual assessment; no automatic legal rate assumptions.
    check(actor,reference,date,evidence);source_evidence(evidence);money(amount)
    if len(reference)>116:raise ValueError('Tax reference too long')
    if not isinstance(reason,str) or not 10<=len(reason)<=240:raise ValueError('Document tax assessment basis')
    from .models import FinancialAdjustment055k
    j=post_journal(reference='tax-assessment:'+reference,occurred_at=date,description=reason,lines=[('tax_expense',amount,0),('tax_payable',0,amount)])
    row,new=FinancialAdjustment055k.objects.get_or_create(reference='tax:'+reference,defaults={'journal':j,'reason':reason,'evidence_sha256':evidence,'recorded_by':actor})
    if (row.journal_id,row.reason,row.evidence_sha256)!=(j.pk,reason,evidence):raise ValueError('Tax assessment reference conflict')
    return row


@transaction.atomic
def attach_fx(*,actor,expense_id,currency,original,rate,evidence):
    expense=ExpenseEvidence.objects.select_for_update().get(pk=expense_id)
    check(actor,expense.reference,expense.paid_at,evidence);source_evidence(evidence)
    if fx_conversion(currency,original,rate)!=expense.amount_kobo:raise ValueError('Documented exchange amount differs from recorded NGN expense')
    defaults=dict(currency=currency,original_amount=original,rate_ngn=rate,evidence_sha256=evidence,reviewed_by=actor)
    row,new=ExpenseFX055m.objects.get_or_create(expense=expense,defaults=defaults)
    if not new and any(getattr(row,k)!=v for k,v in defaults.items()):raise ValueError('Expense conversion already recorded differently')
    return row
