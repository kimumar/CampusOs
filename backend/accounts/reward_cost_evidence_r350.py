"""Read-only exact linkage to immutable M14 reward and reversal events."""
import hashlib
from django.db.models import Sum
from cwic.models import DomainEvent
from .models import RewardLedgerEntryM14, RewardLedgerReversalM14
from .reward_cost_rules_r350 import classify_reward


def _lines(journal):
    return list(journal.lines.order_by('pk').values_list('account','debit_kobo','credit_kobo')[:101])


def _event(prefix,source,kind,expected):
    key=prefix+hashlib.sha256(source.encode()).hexdigest()
    event=DomainEvent.objects.filter(key=key).first()
    if event is None:return False
    if event.kind!=kind or event.payload!=expected:raise ValueError('Reward event evidence conflict')
    return True


def _unique(journal_id):
    accrual=list(RewardLedgerEntryM14.objects.filter(journal_entry_id=journal_id)[:2])
    reversal=list(RewardLedgerReversalM14.objects.filter(journal_entry_id=journal_id).select_related('entry__journal_entry')[:2])
    if len(accrual)+len(reversal)>1:raise ValueError('Duplicate reward journal ownership')
    return accrual,reversal


def _accrual(row):
    if row.journal_entry_id is None:return None
    a,r=_unique(row.journal_entry_id)
    if len(a)!=1 or r or a[0].pk!=row.pk:raise ValueError('Original reward journal conflict')
    kind=classify_reward(row.category,row.appointment_id,row.amount_kobo,_lines(row.journal_entry))
    if not _event('m14-reward-accrual:',row.source_key,'finance.reward_accrued_m14',
        {'entry':row.pk,'category':row.category,'beneficiary':str(row.beneficiary_id),'amount_kobo':row.amount_kobo,'policy':row.policy_id}):return None
    return kind


def reward_cost_witness(journal):
    a,r=_unique(journal.pk)
    if a:
        kind=_accrual(a[0])
        return (kind,a[0].pk) if kind else ('unresolved',None)
    if r:
        row=r[0];original=row.entry
        if not _accrual(original):return 'unresolved',None
        if journal.occurred_at<original.journal_entry.occurred_at:raise ValueError('Reward reversal predates accrual')
        cumulative=original.reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0
        kind=classify_reward(original.category,original.appointment_id,row.amount_kobo,_lines(journal),reversal=True,
                             recovery=row.receivable_kobo,cumulative=cumulative,original_amount=original.amount_kobo)
        if row.recovery_required!=bool(row.receivable_kobo):raise ValueError('Reward recovery flag conflict')
        if not _event('m14-reward-reversal:',row.source_key,'finance.reward_reversed_m14',
            {'entry':original.pk,'reversal':row.pk,'amount_kobo':row.amount_kobo,'receivable_kobo':row.receivable_kobo,
             'payable_reversal_kobo':row.amount_kobo-row.receivable_kobo,'recovery_required':row.recovery_required}):return 'unresolved',None
        return kind,row.pk
    return 'unresolved',None
