"""Evidence-approved payout orders, read-only provider verification, bank confirmation.
No external transfer is initiated. Approved orders are snapshots, not available funds.
"""
import re
from django.db import transaction
from django.utils import timezone
from accounts.models import ReferralReward,SubscriptionPayment
from .models import PayoutApproval055m,JournalLine,BankStatementLine
from .finance053 import check
from .finance055k import source_evidence,reward_due
from .finance_math051 import kobo
from .finance_rules055m import verify_transfer


def current_items(ids,partner_id):
    if not isinstance(ids,list) or not 1<=len(ids)<=500 or any(type(i) is not int or i<=0 for i in ids) or len(set(ids))!=len(ids):raise ValueError('Unique reward IDs required')
    pids=list(ReferralReward.objects.filter(pk__in=ids).values_list('payment_id',flat=True))
    list(SubscriptionPayment.objects.select_for_update().filter(pk__in=pids).order_by('pk'))
    rewards=list(ReferralReward.objects.select_for_update().filter(pk__in=ids,partner_id=partner_id,paid_out=False,payment__verified=True,payment__verified_at__isnull=False).order_by('pk'))
    if len(rewards)!=len(ids):raise ValueError('Rewards unavailable or belong to a different partner')
    out=[]
    for r in rewards:
        n=reward_due(r);gross=kobo(r.amount_ngn)
        if n<=0 or sorted(JournalLine.objects.filter(entry__reference=f'reward:{r.pk}').values_list('account','debit_kobo','credit_kobo'))!=[('commission_expense',gross,0),('partner_payable',0,gross)]:raise ValueError('Reconcile exact original commission and current net liability first')
        out.append({'reward_id':r.pk,'net_kobo':n})
    return out

@transaction.atomic
def approve(*,actor,reference,partner_id,reward_ids,recipient_code,evidence):
    check(actor,reference,timezone.now(),evidence);source_evidence(evidence)
    if not re.fullmatch(r'[a-zA-Z0-9_-]{8,80}',reference or '') or (recipient_code and not re.fullmatch(r'RCP_[A-Za-z0-9]{4,80}',recipient_code)):raise ValueError('Invalid transfer reference or recipient')
    # Serialize approval and existing payout confirmation on original payment/reward rows.
    items=current_items(reward_ids,partner_id)
    total=sum(r['net_kobo'] for r in items)
    old=PayoutApproval055m.objects.select_for_update().filter(reference=reference).first()
    if old:
        if (old.partner_id,old.items,old.amount_kobo,old.recipient_code,old.evidence_sha256)!=(partner_id,items,total,recipient_code,evidence):raise ValueError('Approval reference conflict')
        return old
    # One open approval per partner. Prevent competing payout instructions for the same liabilities.
    if PayoutApproval055m.objects.filter(partner_id=partner_id,state__in=['approved','provider_verified']).exists():raise ValueError('Resolve existing open partner payout first')
    return PayoutApproval055m.objects.create(reference=reference,partner_id=partner_id,items=items,amount_kobo=total,recipient_code=recipient_code,evidence_sha256=evidence,approved_by=actor)


def independently_verify(*,actor,reference,authorize_commit=None):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    row=PayoutApproval055m.objects.get(reference=reference)
    if row.state not in ('approved','provider_verified') or not row.recipient_code:raise ValueError('Approved provider payout required')
    from accounts.paystack_reconcile035 import get
    # Only read an external transfer. No POST or automatic retry of money movement.
    result=verify_transfer(get('transfer/verify/'+row.reference)['data'],row.reference,row.recipient_code,row.amount_kobo)
    with transaction.atomic():
        from accounts.business_m09 import owner
        owner(actor,lock=True)
        if authorize_commit is not None:authorize_commit()
        row=PayoutApproval055m.objects.select_for_update().get(pk=row.pk)
        if row.state not in ('approved','provider_verified') or row.amount_kobo!=result['amount_kobo'] or row.recipient_code!=result['recipient_code']:raise ValueError('Approval changed during verification')
        row.provider_snapshot=result|{'verified_at':timezone.now().isoformat()};row.state='provider_verified';row.save(update_fields=['provider_snapshot','state','updated_at'])
    return row

@transaction.atomic
def cancel(*,actor,reference,evidence):
    check(actor,reference,timezone.now(),evidence);source_evidence(evidence)
    row=PayoutApproval055m.objects.select_for_update().get(reference=reference)
    if row.state!='approved' or row.recipient_code:raise ValueError('Only unexecuted manual-bank approvals may be cancelled; provider cases need independent review')
    from .services import record_event
    record_event(key='finance:payout_cancel:'+reference,kind='finance.payout_cancelled',payload={'reference':reference,'actor':str(actor.pk),'evidence_sha256':evidence})
    row.state='cancelled';row.save(update_fields=['state','updated_at']);return row

@transaction.atomic
def confirm_manual(*,actor,reference,statement_id,evidence):
    check(actor,reference,timezone.now(),evidence);source_evidence(evidence)
    row=PayoutApproval055m.objects.get(reference=reference)
    if row.state=='bank_matched':
        if row.bank_match.statement_id!=statement_id or row.bank_match.evidence_sha256!=evidence:raise ValueError('Payout already matched differently')
        return row.bank_match
    if row.state!='approved' or row.recipient_code:raise ValueError('Manual bank approval required; provider-balance transfers cannot be matched to arbitrary bank debits')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    if line.bank_reference!=row.reference or line.signed_kobo!=-row.amount_kobo or line.occurred_at<row.created_at:raise ValueError('Bank debit differs from approved order or predates approval')
    ids=[r['reward_id'] for r in row.items]
    items=current_items(ids,row.partner_id)
    row=PayoutApproval055m.objects.select_for_update().get(pk=row.pk)
    if row.state!='approved' or row.items!=items or row.amount_kobo!=sum(i['net_kobo'] for i in items):raise ValueError('Net liability changed since approval')
    from .payout055k import confirm_bank_payout
    result=confirm_bank_payout(actor=actor,statement_id=statement_id,reference=row.reference,reward_ids=ids,evidence=evidence,approval_id=row.pk)
    row.bank_match=result;row.state='bank_matched';row.save(update_fields=['bank_match','state','updated_at']);return result
