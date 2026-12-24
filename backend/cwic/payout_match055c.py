"""Evidence-reviewed bank debit matching; never sends money or marks a reward paid."""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from accounts.models import ReferralReward
from .models import BankStatementLine,PayoutBankMatch,PayoutBankReward,JournalEntry,FinanceAttachment
from .finance053 import check
from .finance_math051 import kobo
from .services import post_journal
from .system_rules055c import payout_lines

@transaction.atomic
def match_payout(*,actor,statement_id,reference,reward_ids,evidence):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    if not isinstance(reward_ids,list) or not 1<=len(reward_ids)<=500 or any(type(i) is not int or i<=0 for i in reward_ids) or len(set(reward_ids))!=len(reward_ids):raise ValueError('Unique reward IDs required')
    line=BankStatementLine.objects.select_for_update().filter(pk=statement_id).first()
    if not line or line.settlement_id is not None:raise ValueError('Bank debit not available')
    from .models import BankDebitReview055l
    if BankDebitReview055l.objects.filter(statement=line).exists():raise ValueError('Bank debit already matched to another source')
    from .models import BankMovement055m
    if BankMovement055m.objects.filter(statement=line).exists():raise ValueError('Bank movement already classified')
    check(actor,reference,line.occurred_at,evidence)
    if not FinanceAttachment.objects.filter(sha256=evidence).exists():raise ValueError('Upload evidence first')
    rewards=list(ReferralReward.objects.select_for_update().filter(pk__in=reward_ids,paid_out=True,paid_at__isnull=False,payment__verified=True).order_by('pk'))
    if len(rewards)!=len(reward_ids) or any(not r.payout_reference or abs(r.paid_at-line.occurred_at)>timedelta(days=7) for r in rewards):raise ValueError('All rewards must have recorded transfer reference and compatible payment date')
    if any(r.payout_reference!=line.bank_reference for r in rewards):raise ValueError('Transfer references do not exactly match bank reference')
    if len({r.partner_id for r in rewards})!=1:raise ValueError('One partner per matched payout')
    from .finance055k import reward_due
    amounts=[reward_due(r) for r in rewards];lines=payout_lines(line.signed_kobo,amounts)
    existing=PayoutBankMatch.objects.filter(statement=line).first()
    if existing:
        if existing.reference!=reference or existing.evidence_sha256!=evidence or set(existing.rewards.values_list('reward_id',flat=True))!=set(reward_ids):raise ValueError('Bank debit already matched differently')
        return existing
    if PayoutBankMatch.objects.filter(reference=reference).exists() or PayoutBankReward.objects.filter(reward__in=rewards).exists():raise ValueError('Payout or reward already matched')
    entries={e.reference:e for e in JournalEntry.objects.filter(reference__in=[f'payout:{r.pk}' for r in rewards]).prefetch_related('lines')}
    for r,n in zip(rewards,amounts):
        entry=entries.get(f'payout:{r.pk}')
        if not entry or sorted((x.account,x.debit_kobo,x.credit_kobo) for x in entry.lines.all())!=sorted([('partner_payable',n,0),('payout_clearing',0,n)]):raise ValueError('Reconcile recorded payout journals first')
    record=PayoutBankMatch.objects.create(statement=line,reference=reference,evidence_sha256=evidence,recorded_by=actor)
    PayoutBankReward.objects.bulk_create([PayoutBankReward(match=record,reward=r) for r in rewards])
    post_journal(reference=f'bank-payout:{record.pk}',occurred_at=line.occurred_at,description='Owner-reviewed partner payout bank debit',lines=lines)
    return record
