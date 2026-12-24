"""Post an already completed, owner-reviewed bank payout using exact net commission due."""
from django.db import transaction
from accounts.models import SubscriptionPayment,ReferralReward
from .models import BankStatementLine,JournalEntry,PayoutBankMatch,PayoutBankReward
from .finance055k import source_evidence,reward_due
from .finance053 import check
from .services import post_journal
from .payout_match055c import match_payout

@transaction.atomic
def confirm_bank_payout(*,actor,statement_id,reference,reward_ids,evidence,approval_id=None):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    if not isinstance(reward_ids,list) or not 1<=len(reward_ids)<=500 or any(type(i) is not int or i<=0 for i in reward_ids) or len(set(reward_ids))!=len(reward_ids):raise ValueError('Unique reward IDs required')
    line=BankStatementLine.objects.select_for_update().filter(pk=statement_id,signed_kobo__lt=0,settlement__isnull=True).first()
    if not line:raise ValueError('Available bank debit required')
    from .models import BankDebitReview055l
    if BankDebitReview055l.objects.filter(statement=line).exists():raise ValueError('Bank debit already matched to another source')
    from .models import BankMovement055m
    if BankMovement055m.objects.filter(statement=line).exists():raise ValueError('Bank movement already classified')
    check(actor,reference,line.occurred_at,evidence);source_evidence(evidence)
    old=PayoutBankMatch.objects.filter(statement=line).first()
    if old:
        if old.reference!=reference or old.evidence_sha256!=evidence or set(old.rewards.values_list('reward_id',flat=True))!=set(reward_ids):raise ValueError('Payout already matched differently')
        return old
    # Match original payment lock ordering used by reversal/activation, then lock rewards.
    ids=list(ReferralReward.objects.filter(pk__in=reward_ids).values_list('payment_id',flat=True))
    list(SubscriptionPayment.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
    rewards=list(ReferralReward.objects.select_for_update().filter(pk__in=reward_ids,payment__verified=True).order_by('pk'))
    if len(rewards)!=len(reward_ids) or len({r.partner_id for r in rewards})!=1 or any(r.paid_out or r.created_at>line.occurred_at for r in rewards):raise ValueError('Select unpaid rewards from one partner, earned before this bank debit')
    from .models import PayoutApproval055m
    pending=PayoutApproval055m.objects.filter(partner_id=rewards[0].partner_id,state__in=['approved','provider_verified'])
    if pending.exclude(pk=approval_id).exists():raise ValueError('Resolve approved payout order first')
    if approval_id is not None and not pending.filter(pk=approval_id,reference=reference,state='approved',recipient_code='').exists():raise ValueError('Invalid payout approval')
    amounts=[reward_due(r) for r in rewards]
    if any(n<=0 for n in amounts) or sum(amounts)!=-line.signed_kobo:raise ValueError('Bank debit does not match net commission due')
    if PayoutBankMatch.objects.filter(reference=reference).exists() or PayoutBankReward.objects.filter(reward__in=rewards).exists():raise ValueError('Duplicate payout')
    from .models import PaymentReversal055k
    if PaymentReversal055k.objects.filter(payment_id__in=ids,occurred_at__gt=line.occurred_at).exists():raise ValueError('Historical payout precedes a recorded reversal; manual reconciliation required')
    for r,n in zip(rewards,amounts):
        if not JournalEntry.objects.filter(reference=f'reward:{r.pk}').exists():raise ValueError('Reconcile original commission first')
        r.paid_out=True;r.paid_at=line.occurred_at;r.payout_reference=line.bank_reference
        r.save(update_fields=['paid_out','paid_at','payout_reference'])
        post_journal(reference=f'payout:{r.pk}',occurred_at=r.paid_at,description='Recorded payout; bank match outstanding',lines=[('partner_payable',n,0),('payout_clearing',0,n)])
    return match_payout(actor=actor,statement_id=statement_id,reference=reference,reward_ids=reward_ids,evidence=evidence)
