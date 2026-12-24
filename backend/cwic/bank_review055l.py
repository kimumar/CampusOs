"""Match independently recorded expense/refund to an actual bank debit without duplicate expense posting."""
from datetime import timedelta
from django.db import transaction
from .models import BankStatementLine,BankDebitReview055l,ExpenseEvidence,PaymentReversal055k,PayoutBankMatch,JournalLine
from .finance053 import check
from .finance055k import source_evidence
from .services import post_journal

@transaction.atomic
def match_debit(*,actor,statement_id,kind,source_id,evidence):
    from accounts.commercial_collection_m15 import lock
    lock()
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    from .models import BankMovement055m
    if BankMovement055m.objects.filter(statement=line).exists():raise ValueError('Bank movement already classified')
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    if line.signed_kobo>=0 or line.settlement_id or PayoutBankMatch.objects.filter(statement=line).exists():raise ValueError('Available bank debit required')
    if kind not in {'expense','reversal'}:raise ValueError('Invalid source type')
    source=(ExpenseEvidence if kind=='expense' else PaymentReversal055k).objects.select_for_update().get(pk=source_id)
    old=BankDebitReview055l.objects.filter(statement=line).first()
    if old:
        if getattr(old,kind+'_id')!=source.pk or old.evidence_sha256!=evidence:raise ValueError('Bank debit already matched differently')
        return old
    if BankDebitReview055l.objects.filter(**{kind:source}).exists():raise ValueError('Source already matched')
    date=source.paid_at if kind=='expense' else source.occurred_at
    if source.amount_kobo!=-line.signed_kobo or abs(date-line.occurred_at)>timedelta(days=7):raise ValueError('Source amount or date does not match bank debit')
    if kind=='expense':
        actual=sorted(JournalLine.objects.filter(entry__reference=f'expense:{source.pk}').values_list('account','debit_kobo','credit_kobo'))
        if actual!=sorted([(source.account,source.amount_kobo,0),('bank',0,source.amount_kobo)]):raise ValueError('Reconcile original expense first')
    else:
        from accounts.netted_cases_r73 import subscription_matched
        if subscription_matched(source.pk):raise ValueError('Refund already attributed to mixed commercial settlement')
        from .models import SettlementReversal055m
        if SettlementReversal055m.objects.filter(reversal=source).exists():raise ValueError('Refund already deducted from provider settlement')
        if source.clearing!='provider_clearing' or not JournalLine.objects.filter(entry__reference=f'reversal:{source.pk}',account='provider_clearing',credit_kobo=source.amount_kobo).exists():raise ValueError('Reconcile original provider reversal first')
        # Owner must prove a direct bank debit, not a deduction from another provider settlement.
        post_journal(reference=f'bank-refund:{source.pk}',occurred_at=line.occurred_at,description='Reviewed direct bank debit for provider reversal',lines=[('provider_clearing',source.amount_kobo,0),('bank',0,source.amount_kobo)])
    return BankDebitReview055l.objects.create(statement=line,evidence_sha256=evidence,reviewed_by=actor,**{kind:source})
