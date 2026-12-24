"""Bank-matched ingestion of narrow exact settlement evidence, never a reward posting.
Automatic post-match capture is retried by the M13 worker; owner capture is a fallback.
Every snapshot is revalidated by M14 before any liability accrual.
"""
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from cwic.models import BankSettlement, BankStatementLine, BankMovement055m, AcademicMembership
from .mixed_paystack_r72 import bank_evidence
from .models import CampusBusinessSettings, SubscriptionPayment, GoogleOrderM01, SettledPaymentEvidenceM13, RewardEvidenceCaptureAttemptM13
from .business_m09 import owner,audit
from .business_reconciliation_m17 import inspect_paystack,inspect_google
from .evidence_rules_m13 import exact_batch_net,chronological
from .opay_subscription_bank_m51a import inspect_reward_credit
from .payment_guard034 import is_opay_reference

def inspect_subscription(provider, pk, *, allow_payment_refunds=False):
    if provider=='paystack':return inspect_paystack(pk,allow_payment_refunds=allow_payment_refunds)
    if provider=='opay':return inspect_reward_credit(pk,allow_payment_refunds=allow_payment_refunds)
    raise ValueError('Unknown subscription provider')

@transaction.atomic
def _capture(provider,pk,actor=None):
    if actor is not None:owner(actor)
    elif settings.DEBUG or not getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False):raise ValueError('Automatic reward evidence capture is disabled')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    if type(pk) is not int or pk<1:raise ValueError('Settlement ID required')
    if provider in ('paystack','opay'):
        BankSettlement.objects.select_for_update().get(pk=pk)
        report=inspect_subscription(provider,pk);bank=bank_evidence(BankSettlement.objects.get(pk=pk))[0].occurred_at
    elif provider=='google':
        movement=BankMovement055m.objects.select_for_update().select_related('statement').get(pk=pk)
        report=inspect_google(pk);bank=movement.statement.occurred_at
    else:raise ValueError('Unknown provider')
    exact_batch_net(provider,len(report['payments']),report['gross_kobo'],report['net_kobo'],itemised=report.get('allocation_basis')=='exact_provider_itemisation')
    snapshots=[]
    for part in report['payments']:
        if provider in ('paystack','opay'):
            source=SubscriptionPayment.objects.select_for_update().get(pk=part['id'])
            values=dict(user_id=source.user_id,gross_kobo=source.amount_ngn*100,service_start=source.service_starts_at,service_end=source.service_ends_at)
        else:
            source=GoogleOrderM01.objects.select_for_update().select_related('purchase__receipt').get(pk=part['id'])
            values=dict(user_id=source.purchase.receipt.user_id,gross_kobo=source.amount_kobo,service_start=source.service_start,service_end=source.service_end)
        # Historical campus attribution is accepted only when the verified
        # membership record predates the exact bank settlement time.
        membership=AcademicMembership.objects.select_for_update().select_related('unit__university').filter(user_id=values['user_id'],verified=True).first()
        if membership and membership.updated_at <= bank:
            values.update(university_id=membership.unit.university_id,membership_verified_at=membership.updated_at,campus_attribution_verified=True)
        else:
            values.update(university_id=None,membership_verified_at=None,campus_attribution_verified=False)
        snapshots.append(dict(values,provider=provider,source_id=source.pk,settlement_id=pk,net_kobo=part['net_kobo'],bank_at=bank))
    # Lock all source records before re-reading evidence. Changed evidence fails closed.
    if report!=(inspect_subscription(provider,pk) if provider in ('paystack','opay') else inspect_google(pk)):raise ValueError('Settlement changed during capture')
    created=0;verified_attribution=0
    for value in snapshots:
        chronological([value]);key={k:value[k] for k in ('provider','source_id')};fields={k:v for k,v in value.items() if k not in key}
        row,new=SettledPaymentEvidenceM13.objects.get_or_create(**key,defaults=fields)
        # Later campus membership changes do not rewrite the original verified attribution.
        immutable=('user_id','gross_kobo','service_start','service_end','settlement_id','net_kobo','bank_at')
        if any(getattr(row,k)!=fields[k] for k in immutable):raise ValueError('Prior snapshot changed; reconcile before further processing')
        verified_attribution+=int(row.campus_attribution_verified)
        if new:
            created+=1;audit('settled_evidence_captured',{'evidence':row.pk,'actor':str(actor.pk) if actor is not None else 'system:settlement-worker','provider':provider,'source':row.source_id,'settlement':pk})
    return {'captured':created,'existing':len(snapshots)-created,'payable':False,'campus_attribution_snapshotted':verified_attribution,'warning':'Exact settlement evidence captured. M14 reward workers must revalidate chronology and refund status before any liability accrual; no payout is authorized.'}


def capture(actor,provider,pk):
    owner(actor)
    if provider not in ('paystack','google','opay') or type(pk) is not int or pk<=0:raise ValueError('Invalid settlement identity')
    try:
        result=_capture(provider,pk,actor=actor)
        RewardEvidenceCaptureAttemptM13.objects.update_or_create(provider=provider,settlement_id=pk,defaults={'state':'captured','reason':'','last_attempt_at':timezone.now()})
        return result
    except Exception as exc:
        RewardEvidenceCaptureAttemptM13.objects.update_or_create(provider=provider,settlement_id=pk,defaults={'state':'review','reason':type(exc).__name__,'last_attempt_at':timezone.now()})
        raise


def capture_system(provider,pk):
    """Internal post-match capture. Called only after exact bank/provider settlement matching."""
    if provider not in ('paystack','google','opay') or type(pk) is not int or pk<=0:raise ValueError('Invalid settlement identity')
    now=timezone.now()
    with transaction.atomic():
        attempt,_=RewardEvidenceCaptureAttemptM13.objects.get_or_create(provider=provider,settlement_id=pk)
        attempt=RewardEvidenceCaptureAttemptM13.objects.select_for_update().get(pk=attempt.pk)
        if attempt.state=='captured':return {'captured':0,'existing':0,'payable':False,'state':'captured'}
        if attempt.attempts>=5:raise ValueError('Automatic evidence capture retry limit reached; owner review required')
        if attempt.last_attempt_at and attempt.last_attempt_at>now-timedelta(minutes=15):return {'captured':0,'existing':0,'payable':False,'state':'retry_deferred'}
        attempt.attempts+=1;attempt.state='pending';attempt.last_attempt_at=now;attempt.reason='';attempt.save(update_fields=['attempts','state','last_attempt_at','reason'])
    try:
        result=_capture(provider,pk,actor=None)
    except Exception as exc:
        with transaction.atomic():
            attempt=RewardEvidenceCaptureAttemptM13.objects.select_for_update().get(provider=provider,settlement_id=pk)
            attempt.state='review';attempt.reason=type(exc).__name__;attempt.save(update_fields=['state','reason'])
        audit('reward_evidence_capture_review',{'provider':provider,'settlement':pk,'attempts':attempt.attempts,'error_type':type(exc).__name__})
        raise
    with transaction.atomic():
        attempt=RewardEvidenceCaptureAttemptM13.objects.select_for_update().get(provider=provider,settlement_id=pk)
        attempt.state='captured';attempt.reason='';attempt.save(update_fields=['state','reason'])
    return {**result,'state':'captured'}


def seed_missing_capture_attempts(limit=100):
    """Discover matched settlements not yet scanned by the evidence-capture worker.

    Captured/fully snapshotted settlements are marked scanned so bounded batches
    advance instead of repeatedly selecting the first already-complete records.
    """
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid settlement discovery batch')
    if settings.DEBUG or not getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False):
        return {'checked':0,'queued':0,'already_captured':0,'money_moved':False}
    from cwic.models import BankSettlementPayment
    from .models import GoogleSettlementAllocationM01
    seen_paystack=RewardEvidenceCaptureAttemptM13.objects.filter(provider='paystack').values_list('settlement_id',flat=True)
    paystack_ids=list(BankSettlement.objects.filter(Q(pk__in=BankStatementLine.objects.filter(settlement__isnull=False).values('settlement_id'))|Q(commercial_batch_movement__isnull=False)).exclude(payments__payment__external_reference__startswith='opay_').exclude(pk__in=seen_paystack).order_by('pk').values_list('pk',flat=True)[:limit])
    queued=checked=already=0
    for settlement_id in paystack_ids:
        source_ids=sorted(set(BankSettlementPayment.objects.filter(settlement_id=settlement_id).values_list('payment_id',flat=True)))
        if not source_ids:continue
        checked+=1
        captured=SettledPaymentEvidenceM13.objects.filter(provider='paystack',settlement_id=settlement_id,source_id__in=source_ids).count()
        state='captured' if captured==len(source_ids) else 'pending'
        _,created=RewardEvidenceCaptureAttemptM13.objects.get_or_create(provider='paystack',settlement_id=settlement_id,defaults={'state':state,'reason':'' if state=='captured' else 'Backfilled matched settlement awaiting evidence capture'})
        queued+=int(created and state=='pending');already+=int(created and state=='captured')
    from .opay_live_m51a import require_contract
    try:require_contract()
    except ValueError:opay_ids=[]
    else:
        seen_opay=RewardEvidenceCaptureAttemptM13.objects.filter(provider='opay').values_list('settlement_id',flat=True)
        opay_ids=list(BankSettlement.objects.filter(reference__startswith='opay-subscription-bank:',payments__payment__external_reference__startswith='opay_',pk__in=BankStatementLine.objects.filter(settlement__isnull=False).values('settlement_id')).exclude(pk__in=seen_opay).order_by('pk').values_list('pk',flat=True).distinct()[:limit])
    for settlement_id in opay_ids:
        checked+=1
        _,created=RewardEvidenceCaptureAttemptM13.objects.get_or_create(provider='opay',settlement_id=settlement_id,defaults={'state':'pending','reason':'Reviewed OPay bank credit awaiting evidence capture'})
        queued+=int(created)
    seen_google=RewardEvidenceCaptureAttemptM13.objects.filter(provider='google').values_list('settlement_id',flat=True)
    google_ids=list(GoogleSettlementAllocationM01.objects.exclude(movement_id__in=seen_google).order_by('movement_id').values_list('movement_id',flat=True).distinct()[:limit])
    for movement_id in google_ids:
        source_ids=sorted(set(GoogleSettlementAllocationM01.objects.filter(movement_id=movement_id).values_list('order_id',flat=True)))
        if not source_ids:continue
        checked+=1
        captured=SettledPaymentEvidenceM13.objects.filter(provider='google',settlement_id=movement_id,source_id__in=source_ids).count()
        state='captured' if captured==len(source_ids) else 'pending'
        _,created=RewardEvidenceCaptureAttemptM13.objects.get_or_create(provider='google',settlement_id=movement_id,defaults={'state':state,'reason':'' if state=='captured' else 'Backfilled matched settlement awaiting evidence capture'})
        queued+=int(created and state=='pending');already+=int(created and state=='captured')
    return {'checked':checked,'queued':queued,'already_captured':already,'money_moved':False}


def retry_pending_captures(limit=50):
    if type(limit) is not int or not 1<=limit<=200:raise ValueError('Invalid capture retry batch')
    cutoff=timezone.now()-timedelta(minutes=15)
    rows=list(RewardEvidenceCaptureAttemptM13.objects.filter(state__in=['pending','review'],attempts__lt=5).filter(Q(last_attempt_at__isnull=True)|Q(last_attempt_at__lte=cutoff)).order_by('last_attempt_at','pk')[:limit])
    captured=review=deferred=0
    for row in rows:
        from .worker_run056y import checkpoint
        checkpoint()
        try:
            result=capture_system(row.provider,row.settlement_id)
            captured+=int(result.get('state')=='captured')
            deferred+=int(result.get('state')=='retry_deferred')
        except Exception:
            review+=1
    return {'checked':len(rows),'captured':captured,'review':review,'deferred':deferred,'money_moved':False}


@transaction.atomic
def complete_current_history(user_id,allow_refunds=False,reporting_refunds=False):
    """Revalidate all recorded live source periods, not just captured settlements.
    Narrow local evidence scope only; provider discovery/completeness is separate.
    No ledger writes, and never infer missing or refunded periods as zero.
    """
    from .models import StudentUser
    from .attribution_rules_m13 import complete_history
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    StudentUser.objects.select_for_update().get(pk=user_id)
    from .history_integrity_r37 import assert_local_history_resolved
    assert_local_history_resolved(user_id)
    def sources():
        pay=list(SubscriptionPayment.objects.filter(user_id=user_id,verified=True).order_by('pk').values_list('pk','external_reference')[:1201])
        google=list(GoogleOrderM01.objects.filter(purchase__receipt__user_id=user_id,purchase__receipt__sandbox=False).order_by('pk').values_list('pk',flat=True)[:1201])
        return [('opay' if is_opay_reference(ref) else 'paystack',i) for i,ref in pay]+[('google',i) for i in google]
    expected=sources()
    if len(expected)>1200:raise ValueError('History exceeds review bound')
    captured=list(SettledPaymentEvidenceM13.objects.filter(user_id=user_id).order_by('provider','source_id')[:1201])
    if len(captured)>1200:raise ValueError('History exceeds review bound')
    data=[];reports={}
    for row in captured:
        if row.provider=='google':
            from .google_itemised_settlement_r46 import has_itemised
            order=GoogleOrderM01.objects.select_for_update().get(pk=row.source_id)
            if has_itemised(order):
                from .google_itemised_rewards_r47 import verify
                verify(row)
                if order.refund_kobo and not allow_refunds:raise ValueError('Refunded itemised order')
                data.append(dict(provider=row.provider,source_id=row.source_id,gross_kobo=row.gross_kobo,net_kobo=row.net_kobo,service_start=row.service_start,service_end=row.service_end,bank_at=row.bank_at))
                continue
        key=(row.provider,row.settlement_id)
        if key not in reports:
            if row.provider in ('paystack','opay'):
                BankSettlement.objects.select_for_update().get(pk=row.settlement_id)
                report=inspect_subscription(row.provider,row.settlement_id,allow_payment_refunds=allow_refunds)
                bank=bank_evidence(BankSettlement.objects.get(pk=row.settlement_id))[0].occurred_at
            elif row.provider=='google':
                movement=BankMovement055m.objects.select_for_update().select_related('statement').get(pk=row.settlement_id)
                report=inspect_google(row.settlement_id,allow_order_refunds=allow_refunds,reporting_refunds=reporting_refunds);bank=movement.statement.occurred_at
            else:raise ValueError('Unknown evidence provider')
            exact_batch_net(row.provider,len(report['payments']),report['gross_kobo'],report['net_kobo'],itemised=report.get('allocation_basis')=='exact_provider_itemisation')
            reports[key]=(report,bank)
        report,bank=reports[key]
        if row.provider in ('paystack','opay'):
            p=SubscriptionPayment.objects.select_for_update().get(pk=row.source_id)
            report_id=p.pk
            identity=(p.user_id,p.amount_ngn*100,p.service_starts_at,p.service_ends_at)
        else:
            p=GoogleOrderM01.objects.select_for_update().select_related('purchase__receipt').get(pk=row.source_id)
            report_id=p.pk
            identity=(p.purchase.receipt.user_id,p.amount_kobo,p.service_start,p.service_end)
        net=next((part['net_kobo'] for part in report['payments'] if part['id']==report_id),None)
        if identity!=(row.user_id,row.gross_kobo,row.service_start,row.service_end) or net!=row.net_kobo or bank!=row.bank_at:raise ValueError('Captured source changed; financial review required')
        data.append(dict(provider=row.provider,source_id=row.source_id,gross_kobo=row.gross_kobo,net_kobo=row.net_kobo,service_start=row.service_start,service_end=row.service_end,bank_at=row.bank_at))
    for (provider,pk),(report,bank) in reports.items():
        if report!=(inspect_subscription(provider,pk,allow_payment_refunds=allow_refunds) if provider in ('paystack','opay') else inspect_google(pk,allow_order_refunds=allow_refunds,reporting_refunds=reporting_refunds)):raise ValueError('Settlement changed during review')
        bank_now=bank_evidence(BankSettlement.objects.get(pk=pk))[0].occurred_at if provider in ('paystack','opay') else BankMovement055m.objects.select_related('statement').get(pk=pk).statement.occurred_at
        if bank_now!=bank:raise ValueError('Bank evidence changed during review')
    if sources()!=expected:raise ValueError('Payment history changed during review')
    return complete_history(expected,data)
