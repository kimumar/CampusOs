"""Owner-reviewed, transactional bank settlement matching and expense posting.
Evidence digest is not itself proof of settlement; the owner reviews the source documents.
No automatic payment or external banking calls.
"""
import re
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from accounts.models import SubscriptionPayment
from .models import BankSettlement,BankSettlementPayment,ExpenseEvidence,JournalEntry,JournalLine
from .finance_rules053 import settlement_lines, expense_lines, summarize
from .finance_math051 import kobo
from .services import post_journal

def check(actor,reference,date,evidence):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner authorization required')
    if not isinstance(reference,str) or not 1<=len(reference.strip())<=120 or any(ord(c)<32 for c in reference):raise ValueError('Invalid reference')
    if date is None or timezone.is_naive(date) or date>timezone.now():raise ValueError('Invalid posting date')
    if not isinstance(evidence,str) or not re.fullmatch('[0-9a-f]{64}',evidence):raise ValueError('Evidence SHA-256 required')

@transaction.atomic
def match_settlement(*,actor,reference,bank_reference,settled_at,gross,fee,net,evidence,payment_refs,reversal_ids=None):
    from accounts.business_m09 import owner
    owner(actor,lock=True)
    check(actor,reference,settled_at,evidence);check(actor,bank_reference,settled_at,evidence)
    from accounts.models import CampusBusinessSettings
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    from .finance055k import source_evidence
    source_evidence(evidence)
    from .models import PaymentReversal055k,SettlementReversal055m,BankDebitReview055l
    from .finance_rules055m import deducted_settlement_lines
    ids=[] if reversal_ids is None else reversal_ids
    if not isinstance(ids,list) or len(ids)>500 or any(type(i) is not int or i<=0 for i in ids) or len(set(ids))!=len(ids):raise ValueError('Unique reversal IDs required')
    reversals=list(PaymentReversal055k.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
    if len(reversals)!=len(ids):raise ValueError('Unknown settlement deduction')
    for r in reversals:
        if r.clearing!='provider_clearing' or not JournalLine.objects.filter(entry__reference=f'reversal:{r.pk}',entry__occurred_at__lte=settled_at,account='provider_clearing',credit_kobo=r.amount_kobo).exists():raise ValueError('Deduction must have an existing source-backed provider reversal')
    deducted=sum(r.amount_kobo for r in reversals)
    lines=deducted_settlement_lines(gross,fee,net,deducted) if ids else settlement_lines(gross,fee,net)
    if not isinstance(payment_refs,list) or not 1<=len(payment_refs)<=500 or any(not isinstance(r,str) or not 1<=len(r)<=120 for r in payment_refs) or len(set(payment_refs))!=len(payment_refs):raise ValueError('Supply unique payment references, maximum 500')
    # Lock payment sources in stable order; the unique relation is a second concurrency guard.
    payments=list(SubscriptionPayment.objects.select_for_update().filter(external_reference__in=payment_refs,verified=True,verified_at__isnull=False).order_by('pk'))
    if len(payments)!=len(payment_refs) or sum(kobo(p.amount_ngn) for p in payments)!=gross or any(p.verified_at>settled_at for p in payments):raise ValueError('Verified payment list, amount or date does not match settlement')
    from accounts.payment_guard034 import is_opay_reference
    if any(is_opay_reference(r.payment.external_reference) for r in reversals):raise ValueError('OPay netted reversal settlements require separate contract acceptance')
    opay=[p for p in payments if is_opay_reference(p.external_reference)]
    opay_line=None
    if opay:
        if len(payments)!=1 or ids:raise ValueError('Grouped or netted OPay subscription settlement unsupported')
        from accounts.opay_subscription_bank_m51a import require_review
        opay_line=require_review(opay[0],reference=reference,bank_reference=bank_reference,settled_at=settled_at,gross=gross,fee=fee,net=net,evidence=evidence,reversal_ids=ids)
    elif reference.startswith('opay-subscription-bank:'):
        raise ValueError('OPay settlement reference requires original OPay payment')
    existing=BankSettlement.objects.filter(reference=reference).first()
    if existing:
        if existing.commercial_batch_movement_id or existing.provider_clearing_batch_id:raise ValueError('Replay the original mixed or non-bank settlement')
        old_refs=set(existing.payments.values_list('payment__external_reference',flat=True))
        if (existing.bank_reference,existing.settled_at,existing.gross_kobo,existing.fee_kobo,existing.net_kobo,existing.evidence_sha256,old_refs)!=(bank_reference,settled_at,gross,fee,net,evidence,set(payment_refs)):raise ValueError('Settlement reference already used with different details')
        if existing.deduction_kobo!=deducted or set(existing.deductions055m.values_list('reversal_id',flat=True))!=set(ids):raise ValueError('Settlement deduction reference conflict')
        return existing
    from accounts.netted_cases_r73 import subscription_matched
    if any(subscription_matched(r.pk) for r in reversals):raise ValueError('Reversal already attributed to mixed commercial settlement')
    if SettlementReversal055m.objects.filter(reversal__in=reversals).exists() or BankDebitReview055l.objects.filter(reversal__in=reversals).exists():raise ValueError('Reversal already matched to a settlement or direct bank debit')
    from .models import BankMovement055m
    if BankMovement055m.objects.filter(statement__bank_reference=bank_reference).exists():raise ValueError('Bank reference already allocated to commercial movement')
    if BankSettlement.objects.filter(bank_reference=bank_reference).exists() or BankSettlementPayment.objects.filter(payment__in=payments).exists():raise ValueError('Bank reference or payment already matched')
    expected={f'receipt:{p.pk}' for p in payments}
    receipts={r.reference:r for r in JournalEntry.objects.filter(reference__in=expected).prefetch_related('lines')}
    if set(receipts)!=expected:raise ValueError('Reconcile source payment journals first')
    for p in payments:
        journal=receipts[f'receipt:{p.pk}'];n=kobo(p.amount_ngn)
        actual=sorted((l.account,l.debit_kobo,l.credit_kobo) for l in journal.lines.all())
        if journal.occurred_at>settled_at or actual!=sorted([('provider_clearing',n,0),('deferred_revenue',0,n)]):raise ValueError('Source journal does not match verified payment or settlement date')
    record=BankSettlement.objects.create(reference=reference,bank_reference=bank_reference,settled_at=settled_at,gross_kobo=gross,fee_kobo=fee,net_kobo=net,deduction_kobo=deducted,evidence_sha256=evidence,recorded_by=actor)
    BankSettlementPayment.objects.bulk_create([BankSettlementPayment(settlement=record,payment=p) for p in payments])
    SettlementReversal055m.objects.bulk_create([SettlementReversal055m(settlement=record,reversal=r) for r in reversals])
    post_journal(reference=f'bank-settlement:{record.pk}',occurred_at=settled_at,description='Owner-reviewed bank settlement and actual provider fees',lines=lines)
    if opay_line is not None:
        opay_line.settlement=record;opay_line.save(update_fields=['settlement'])
    return record

@transaction.atomic
def record_expense(*,actor,reference,supplier,account,amount,paid_at,evidence):
    from accounts.business_m09 import owner
    owner(actor,lock=True)
    check(actor,reference,paid_at,evidence)
    if not isinstance(supplier,str) or not 1<=len(supplier.strip())<=160:raise ValueError('Supplier required')
    from .finance055k import source_evidence
    source_evidence(evidence)
    lines=expense_lines(account,amount)
    record,created=ExpenseEvidence.objects.get_or_create(reference=reference,defaults=dict(supplier=supplier,account=account,amount_kobo=amount,paid_at=paid_at,evidence_sha256=evidence,recorded_by=actor))
    if not created and (record.supplier,record.account,record.amount_kobo,record.paid_at,record.evidence_sha256)!=(supplier,account,amount,paid_at,evidence):raise ValueError('Expense reference conflict')
    post_journal(reference=f'expense:{record.pk}',occurred_at=paid_at,description='Owner-recorded expense with evidence reference',lines=lines)
    return record

def financial_report(start,end):
    if timezone.is_naive(start) or timezone.is_naive(end) or end<=start:raise ValueError('Invalid reporting period')
    def sums(q):return list(q.values('account').annotate(d=Sum('debit_kobo'),c=Sum('credit_kobo')).order_by('account').values_list('account','d','c'))
    lines=JournalLine.objects.all()
    period=lines.filter(entry__occurred_at__gte=start,entry__occurred_at__lt=end)
    result={'period_start':start.isoformat(),'period_end_exclusive':end.isoformat(),'period':summarize(sums(period)),'closing':summarize(sums(lines.filter(entry__occurred_at__lt=end))),'bank_movements':period.filter(account='bank').aggregate(in_kobo=Sum('debit_kobo'),out_kobo=Sum('credit_kobo')),'scope':'Recorded ledger only; not audited. Opening balances, refunds, chargebacks, other liabilities and taxes may be incomplete.'}
    return result
