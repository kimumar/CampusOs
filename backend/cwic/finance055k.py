"""Owner-reviewed finance lifecycle. Lock source payment before financial posting.
Never initiate an external refund, dispute acceptance or bank transfer.
"""
from django.db import transaction
from django.db.models import Sum,Q
from django.utils import timezone
from accounts.models import SubscriptionPayment,ReferralReward
from .models import PaymentReversal055k,FinancialAdjustment055k,FinanceAttachment,JournalEntry,JournalLine
from .finance053 import check
from .finance_math051 import kobo
from .finance_rules055k import reversal_parts,reversal_lines
from .services import post_journal,record_event

def source_evidence(digest):
    import hashlib
    record=FinanceAttachment.objects.filter(sha256=digest).first()
    if not record or hashlib.sha256(bytes(record.content)).hexdigest()!=digest or len(record.content)!=record.size:raise ValueError('Upload and verify supporting evidence first')

def verify_reversal_source(row, payment):
    """Read-only validation of an already-posted reversal, never repair history.

    Shared by reversal replay and the promotion-budget reconciliation consumer.
    """
    from .models import ReversalPosting055m
    if (not payment.verified or payment.verified_at is None or row.payment_id!=payment.pk
            or row.kind not in ('refund','chargeback') or row.clearing!='provider_clearing'
            or row.occurred_at<payment.verified_at or not 0<row.amount_kobo<=kobo(payment.amount_ngn)):
        raise ValueError('Reversal source identity or amount conflict')
    source_evidence(row.evidence_sha256)
    from accounts.payment_guard034 import is_opay_reference
    if is_opay_reference(payment.external_reference):
        from accounts.opay_reversal_m51a import require_review
        require_review(payment,row.reference,row.kind,row.amount_kobo,row.occurred_at,row.evidence_sha256)
    gross=kobo(payment.amount_ngn)
    if sorted(JournalLine.objects.filter(entry__reference=f'receipt:{payment.pk}').values_list('account','debit_kobo','credit_kobo'))!=[('deferred_revenue',0,gross),('provider_clearing',gross,0)]:
        raise ValueError('Original payment journal conflicts with reversal')
    note=ReversalPosting055m.objects.filter(reversal=row).first()
    expected_at=note.posting_at if note else row.occurred_at
    journal=JournalEntry.objects.filter(reference=f'reversal:{row.pk}').first()
    lines=reversal_lines(row.amount_kobo,row.revenue_kobo,row.deferred_kobo,row.commission_kobo,row.commission_paid,row.clearing)
    if (not journal or expected_at<row.occurred_at or journal.occurred_at!=expected_at
            or journal.description!='Owner-reviewed final payment reversal'
            or sorted(journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines)):
        raise ValueError('Existing reversal journal is missing or inconsistent')
    return row.amount_kobo

def reversed_amount(payment):
    return PaymentReversal055k.objects.filter(payment=payment).aggregate(n=Sum('amount_kobo'))['n'] or 0

def reward_due(reward):
    return kobo(reward.amount_ngn)-(PaymentReversal055k.objects.filter(payment_id=reward.payment_id,commission_paid=False).aggregate(n=Sum('commission_kobo'))['n'] or 0)

def recognized_amount(payment):
    q=JournalLine.objects.filter(account='subscription_revenue').filter(Q(entry__reference=f'recognized:{payment.pk}')|Q(entry__reference__startswith=f'earned:{payment.pk}:'))
    earned=q.aggregate(n=Sum('credit_kobo'))['n'] or 0
    reversed_earned=PaymentReversal055k.objects.filter(payment=payment).aggregate(n=Sum('revenue_kobo'))['n'] or 0
    return earned-reversed_earned

@transaction.atomic
def record_reversal(*,actor,payment_reference,reference,kind,amount,occurred_at,evidence,clearing='provider_clearing',posting_at=None,posting_reason=''):
    from accounts.business_m09 import owner
    owner(actor,lock=True)
    check(actor,reference,occurred_at,evidence);source_evidence(evidence)
    from accounts.models import CampusBusinessSettings, StudentUser
    from accounts.payment_guard034 import is_opay_reference
    if is_opay_reference(payment_reference):
        from accounts import opay_reversal_m51a as opay
        opay.live.require_contract()
        if opay.FINAL_REVERSAL_CONTRACT_ACCEPTED is not True:raise ValueError('OPay final reversal contract not accepted')
        account=SubscriptionPayment.objects.filter(external_reference=payment_reference,verified=True).values_list('user_id',flat=True).first()
        if account is None:raise ValueError('Verified original payment required')
        StudentUser.objects.select_for_update().get(pk=account)
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    if kind not in ('refund','chargeback'):raise ValueError('Final refund or lost dispute required')
    if clearing!='provider_clearing':raise ValueError('Only provider-clearing reversals supported; direct bank debits require separate matching')
    p=SubscriptionPayment.objects.select_for_update().filter(external_reference=payment_reference,verified=True,verified_at__isnull=False).first()
    if not p or occurred_at<p.verified_at:raise ValueError('Verified original payment and valid date required')
    from accounts.payment_guard034 import is_opay_reference
    if is_opay_reference(p.external_reference):
        from accounts import opay_reversal_m51a as opay
        opay.live.require_contract()
        if opay.FINAL_REVERSAL_CONTRACT_ACCEPTED is not True:raise ValueError('OPay final reversal contract not accepted')
        opay.require_review(p,reference,kind,amount,occurred_at,evidence)
    elif reference.startswith('opay-reversal:'):raise ValueError('OPay reversal identity cannot be used for another provider')
    old=PaymentReversal055k.objects.filter(reference=reference).first()
    if old:
        if (old.payment_id,old.kind,old.amount_kobo,old.occurred_at,old.evidence_sha256,old.clearing)!=(p.pk,kind,amount,occurred_at,evidence,clearing):raise ValueError('Reversal reference already used')
        from .models import ReversalPosting055m
        note=ReversalPosting055m.objects.filter(reversal=old).first()
        if note and (note.posting_at!=posting_at or note.reason!=posting_reason):raise ValueError('Late posting reference conflict')
        if not note and posting_at is not None:raise ValueError('Existing reversal has no late posting')
        verified_total=sum(verify_reversal_source(r,p) for r in PaymentReversal055k.objects.filter(payment=p).order_by('pk'))
        if verified_total>kobo(p.amount_ngn):raise ValueError('Existing reversals exceed original payment')
        return old
    from .models import FinanceClose,ReversalPosting055m
    from .finance_rules055m import posting_date
    # Preserve economic occurrence; current-period adjustments use an explicit posting date.
    close=FinanceClose.objects.filter(pk=1).values_list('closed_before',flat=True).first()
    latest=JournalEntry.objects.filter(Q(reference=f'recognized:{p.pk}')|Q(reference__startswith=f'earned:{p.pk}:')|Q(reference__in=[f'reversal:{i}' for i in PaymentReversal055k.objects.filter(payment=p).values_list('pk',flat=True)])).order_by('-occurred_at').values_list('occurred_at',flat=True).first()
    actual_posting=posting_date(occurred_at,posting_at,latest,close,timezone.now())
    if posting_at is not None and (not isinstance(posting_reason,str) or not 10<=len(posting_reason)<=240):raise ValueError('Document late adjustment reason')
    gross=kobo(p.amount_ngn);prior=sum(verify_reversal_source(r,p) for r in PaymentReversal055k.objects.filter(payment=p).order_by('pk'))
    expected=[('deferred_revenue',0,gross),('provider_clearing',gross,0)]
    if sorted(JournalLine.objects.filter(entry__reference=f'receipt:{p.pk}').values_list('account','debit_kobo','credit_kobo'))!=expected:raise ValueError('Reconcile verified receipt first')
    # Same account lock as paid activation; do not shorten unrelated grants or later payments.
    user=p.user.__class__.objects.select_for_update().get(pk=p.user_id)
    r=ReferralReward.objects.select_for_update().filter(payment=p).first()
    reward=kobo(r.amount_ngn) if r else 0
    if reward and sorted(JournalLine.objects.filter(entry__reference=f'reward:{r.pk}').values_list('account','debit_kobo','credit_kobo'))!=[('commission_expense',reward,0),('partner_payable',0,reward)]:raise ValueError('Reconcile original commission first')
    if r and r.paid_out and (not r.paid_at or r.paid_at>actual_posting or not JournalEntry.objects.filter(reference=f'payout:{r.pk}').exists()):raise ValueError('Reconcile existing payout first')
    rr=PaymentReversal055k.objects.filter(payment=p).aggregate(n=Sum('commission_kobo'))['n'] or 0
    earned,deferred,commission=reversal_parts(gross,prior,amount,recognized_amount(p),reward,rr)
    lines=reversal_lines(amount,earned,deferred,commission,bool(r and r.paid_out),clearing)
    state='partial_review' if prior+amount<gross else 'full_manual_review'
    if prior+amount==gross:
        # Account lock is held. A verified contiguous reversed tail can be
        # removed even when an earlier payment was partially or fully refunded.
        # Preserve ambiguous history, other grant fields and all financial rows.
        from .entitlement_reconcile_rules056 import refundable_tail_boundary
        from .entitlement_reconcile056 import MAX_HISTORY, MAX_REVERSALS
        history=list(SubscriptionPayment.objects.filter(user_id=p.user_id,verified=True).order_by('service_starts_at','pk')[:MAX_HISTORY+1])
        if len(history)<=MAX_HISTORY and all(x.verified_at is not None for x in history):
            reversals=list(PaymentReversal055k.objects.filter(payment_id__in=[x.pk for x in history]).order_by('pk')[:MAX_REVERSALS+1])
            if len(reversals)<=MAX_REVERSALS:
                payments={x.pk:x for x in history}
                amounts={p.pk:amount}
                try:
                    for reversal in reversals:
                        amounts[reversal.payment_id]=amounts.get(reversal.payment_id,0)+verify_reversal_source(reversal,payments[reversal.payment_id])
                    intervals=[(x.service_starts_at,x.service_ends_at,kobo(x.amount_ngn),amounts.get(x.pk,0)) for x in history]
                    boundary=refundable_tail_boundary(user.paid_until,intervals)
                except (ValueError,TypeError,KeyError,OverflowError):
                    boundary=None
                if boundary is not None:
                    user.paid_until=boundary;user.save(update_fields=['paid_until']);state='tail_removed'
    row=PaymentReversal055k.objects.create(reference=reference,payment=p,kind=kind,amount_kobo=amount,revenue_kobo=earned,deferred_kobo=deferred,commission_kobo=commission,commission_paid=bool(r and r.paid_out),clearing=clearing,evidence_sha256=evidence,occurred_at=occurred_at,recorded_by=actor,entitlement_result=state)
    post_journal(reference=f'reversal:{row.pk}',occurred_at=actual_posting,description='Owner-reviewed final payment reversal',lines=lines)
    if posting_at is not None:ReversalPosting055m.objects.create(reversal=row,posting_at=actual_posting,reason=posting_reason,reviewed_by=actor)
    from django.conf import settings
    if getattr(settings,'CW_TRUST_ENABLED',False) and state!='tail_removed':
        from .account_trust055e import bump_entitlement
        bump_entitlement(user)
    record_event(key=f'finance:reversal:{row.pk}',kind='finance.payment_reversed',payload={'payment_id':p.pk,'account':str(user.pk),'entitlement_result':state,'amount_kobo':amount})
    return row

@transaction.atomic
def record_adjustment(*,actor,reference,reason,evidence,occurred_at,debit,credit,amount):
    from accounts.business_m09 import owner
    owner(actor,lock=True)
    check(actor,reference,occurred_at,evidence);source_evidence(evidence)
    from accounts.models import CampusBusinessSettings
    from .models import DomainEvent
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    if DomainEvent.objects.filter(kind='finance.nonbank_adjustment_m27a',payload__reference=reference,payload__signed_kobo=0).exists():raise ValueError('Reference belongs to a zero-value review')
    from .finance_rules053 import EXPENSE_ACCOUNTS
    # Deliberately exclude entitlement/commission/provider subledgers: those require their own source workflows.
    allowed=EXPENSE_ACCOUNTS|{'bank','owner_capital','owner_drawings'}
    if debit not in allowed or credit not in allowed or debit==credit or not isinstance(reason,str) or not 10<=len(reason)<=240 or type(amount) is not int or amount<=0:raise ValueError('Invalid classified adjustment')
    j=post_journal(reference='adjustment:'+reference,occurred_at=occurred_at,description=reason,lines=[(debit,amount,0),(credit,0,amount)])
    row,new=FinancialAdjustment055k.objects.get_or_create(reference=reference,defaults={'reason':reason,'journal':j,'evidence_sha256':evidence,'recorded_by':actor})
    if (row.reason,row.journal_id,row.evidence_sha256)!=(reason,j.pk,evidence):raise ValueError('Adjustment reference conflict')
    return row

def reward_summary(q):
    """Original earned commission remains immutable; display net amounts separately."""
    from decimal import Decimal
    gross=q.aggregate(total=Sum('amount_ngn'),paid=Sum('amount_ngn',filter=Q(paid_out=True)))
    total=kobo(gross['total'] or 0);paid=kobo(gross['paid'] or 0)
    rows=PaymentReversal055k.objects.filter(payment_id__in=q.values('payment_id'))
    amounts=rows.aggregate(total=Sum('commission_kobo'),before_paid=Sum('commission_kobo',filter=Q(commission_paid=False,payment__referralreward__paid_out=True)),receivable=Sum('commission_kobo',filter=Q(commission_paid=True)))
    all_reversed=amounts['total'] or 0;before_paid=amounts['before_paid'] or 0;receivable=amounts['receivable'] or 0
    actual=paid-before_paid
    pending=total-all_reversed-actual+receivable
    return {k:Decimal(v)/100 for k,v in {'earned':total-all_reversed,'paid':actual,'pending':pending,'receivable':receivable,'gross':total}.items()}


@transaction.atomic
def review_nonbank_adjustment(*,actor,reference,reason,evidence,occurred_at,debit,credit,signed_kobo,attested):
    """Signed reclassification, or an auditable zero-value review; never bank/payout movement."""
    from .finance_rules053 import EXPENSE_ACCOUNTS
    from accounts.models import CampusBusinessSettings
    from .models import DomainEvent, FinanceClose
    from accounts.business_m09 import owner
    owner(actor,lock=True)
    check(actor,reference,occurred_at,evidence);source_evidence(evidence)
    allowed=EXPENSE_ACCOUNTS|{'owner_capital','owner_drawings'}
    if attested is not True or debit not in allowed or credit not in allowed or debit==credit or type(signed_kobo) is not int or abs(signed_kobo)>10**14 or not isinstance(reason,str) or not 10<=len(reason.strip())<=240:
        raise ValueError('Reviewed non-bank classification, signed amount and reason required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    lock,_=FinanceClose.objects.get_or_create(pk=1);lock=FinanceClose.objects.select_for_update().get(pk=lock.pk)
    import hashlib
    key='m27a-nonbank-review:'+hashlib.sha256(reference.encode()).hexdigest()
    payload={'reference':reference,'reason':reason,'evidence':evidence,'occurred_at':occurred_at.isoformat(),'debit':debit,'credit':credit,'signed_kobo':signed_kobo,'actor':str(actor.pk)}
    old=DomainEvent.objects.filter(key=key).first()
    if old:
        if old.kind!='finance.nonbank_adjustment_m27a' or any(old.payload.get(k)!=v for k,v in payload.items()):raise ValueError('Conflicting adjustment replay')
        if signed_kobo:
            row=FinancialAdjustment055k.objects.get(pk=old.payload['adjustment_id'],reference=reference)
            d,c=(debit,credit) if signed_kobo>0 else (credit,debit)
            if row.reason!=reason or row.evidence_sha256!=evidence or row.journal.occurred_at!=occurred_at or sorted(row.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted([(d,abs(signed_kobo),0),(c,0,abs(signed_kobo))]):raise ValueError('Adjustment journal conflict')
        elif FinancialAdjustment055k.objects.filter(reference=reference).exists():raise ValueError('Zero review conflicts with booked adjustment')
        return old
    if lock.closed_before and occurred_at<lock.closed_before:raise ValueError('Accounting period closed')
    if FinancialAdjustment055k.objects.filter(reference=reference).exists() or JournalEntry.objects.filter(reference='adjustment:'+reference).exists():raise ValueError('Adjustment reference already used')
    if FinancialAdjustment055k.objects.filter(evidence_sha256=evidence).exists() or DomainEvent.objects.filter(kind='finance.nonbank_adjustment_m27a',payload__evidence=evidence).exists():raise ValueError('Adjustment evidence already reviewed')
    if signed_kobo:
        d,c=(debit,credit) if signed_kobo>0 else (credit,debit)
        row=record_adjustment(actor=actor,reference=reference,reason=reason,evidence=evidence,occurred_at=occurred_at,debit=d,credit=c,amount=abs(signed_kobo))
        payload['adjustment_id']=row.pk
    return record_event(key=key,kind='finance.nonbank_adjustment_m27a',payload=payload)
