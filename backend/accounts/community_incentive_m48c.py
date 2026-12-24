"""Owner-only existing Growth Board projections. No provider calls or reward writes."""
from datetime import timedelta
from django.db import transaction
from django.db.models import F, Sum
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from cwic.models import AcademicMembership, DomainEvent
from cwic.snapshot055l import financial_snapshot
from .models import (SettledPaymentEvidenceM13, RewardLedgerEntryM14, RewardLedgerReversalM14,
    StudentCommissionM01, StudentReferralAttribution, ReferralAttribution, GrowthCampaignAttributionM03)
from .community_incentive_rules_m48c import CATEGORIES, sustainability, referral_findings, journal_sustainability, attribution_findings


def _owner(actor):
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')


def incentive_report(actor, now):
    """Platform-wide 30-day snapshot; do not allocate global rewards to a university.
    Uses canonical captured evidence and ledger movement, not a profit calculation."""
    _owner(actor)
    from .financial_core_m14 import _verify_evidence, _refund_gross
    from cwic.finance054 import _statements
    start=now-timedelta(days=30)
    with financial_snapshot() as consistent:
        rows=list(SettledPaymentEvidenceM13.objects.filter(bank_at__gte=start,bank_at__lt=now).order_by('pk')[:101])
        if len(rows)>100:return {'available':False,'reason':'More than 100 captured settlements; no incomplete totals displayed.'}
        checked=[];unknown=0
        for r in rows:
            try:
                # Some canonical provider validators lock rows; a read-only snapshot
                # cannot acquire such locks. Unsupported evidence stays unknown.
                _verify_evidence(r,read_only=True)
                refund=_refund_gross(r)
                checked.append({'provider':r.provider,'source_id':r.source_id,'gross_kobo':r.gross_kobo,'net_kobo':r.net_kobo,'refund_kobo':refund})
            except (ValueError,PermissionError,ObjectDoesNotExist,ValidationError,KeyError):unknown+=1
        accrual=RewardLedgerEntryM14.objects.filter(journal_entry__occurred_at__gte=start,journal_entry__occurred_at__lt=now)
        reversal=RewardLedgerReversalM14.objects.filter(journal_entry__occurred_at__gte=start,journal_entry__occurred_at__lt=now)
        a={r['category']:r['total'] for r in accrual.values('category').annotate(total=Sum('amount_kobo'))}
        b={r['entry__category']:r['total'] for r in reversal.values('entry__category').annotate(total=Sum('amount_kobo'))}
        categories=(*CATEGORIES,'university_month_profit') if 'university_month_profit' in set(a)|set(b) else CATEGORIES
        if set(a)-set(categories) or set(b)-set(categories):raise ValueError('Unknown reward category')
        summary=sustainability(checked,{c:(a.get(c,0),b.get(c,0)) for c in categories},unknown=unknown,consistent=consistent)
        statement=_statements(start,now)
        summary.update(available=True,unposted_rewards=RewardLedgerEntryM14.objects.filter(created_at__gte=start,created_at__lt=now,journal_entry__isnull=True).count(),unposted_reversals=RewardLedgerReversalM14.objects.filter(created_at__gte=start,created_at__lt=now,journal_entry__isnull=True).count(),period_start=start,period_end=now,accounting=statement['income_statement'],unmatched_bank_lines=statement['statement_unmatched_count'])
        summary['journal_review']=journal_sustainability(summary['accounting'],consistent=consistent,unmatched=summary['unmatched_bank_lines'],unposted=summary['unposted_rewards']+summary['unposted_reversals'],unresolved=unknown)
        if summary['unposted_rewards'] or summary['unposted_reversals'] or summary['unmatched_bank_lines']:
            summary.update(contribution_proxy_kobo=None,alert='review_incomplete')
        return summary


def risk_report(actor, university, now):
    _owner(actor)
    from .personal_policy_m13 import expected_amount
    # Current verified institution scope, not retrospective campus assignment.
    accounts=AcademicMembership.objects.filter(unit__university=university,verified=True).values('user_id')
    recent=StudentCommissionM01.objects.filter(receipt__user_id__in=accounts,created_at__gte=now-timedelta(days=90),created_at__lte=now)
    ids=list(recent.order_by('receipt__user_id').values_list('receipt__user_id',flat=True).distinct()[:101])
    if len(ids)>100:return {'available':False,'reason':'More than 100 candidate accounts; no truncated fraud conclusion.'}
    commissions=list(StudentCommissionM01.objects.filter(receipt__user_id__in=ids).select_related('receipt','receipt__payment','policy_binding__attribution','policy_binding__personal_activation__policy','policy_binding__appointment').order_by('pk')[:101])
    if len(commissions)>100:return {'available':False,'reason':'Commission history exceeds review bound.'}
    direct=dict(StudentReferralAttribution.objects.filter(user_id__in=ids).values_list('user_id','referrer_id'))
    partners=set(ReferralAttribution.objects.filter(user_id__in=ids).values_list('user_id',flat=True))
    rows=[]
    for c in commissions:
        buyer=c.receipt.user_id
        try:expected=expected_amount(c,partner=buyer in partners)
        except (ValueError,PermissionError,ObjectDoesNotExist,ValidationError,KeyError):expected=None
        rows.append(dict(commission_id=c.pk,buyer=str(buyer),referrer=str(c.referrer_id),sandbox=c.receipt.sandbox,attribution_matches=direct.get(buyer)==c.referrer_id,partner_conflict=buyer in partners,expected_kobo=expected,amount_kobo=c.amount_kobo,receipt_kobo=c.receipt.amount_kobo,period=c.period,receipt_id=c.receipt_id,binding_id=c.policy_binding_id))
    findings=referral_findings(rows)
    # Review dispositions bind exact evidence, not account guilt. Changed evidence reopens review.
    witnesses=[f['witness'] for f in findings]
    reviewed={}
    for e in DomainEvent.objects.filter(kind='business.referral_risk_review_m48c',payload__witness__in=witnesses,payload__institution_id=university.pk).order_by('pk').values('pk','payload'):
        reviewed[e['payload']['witness']]=(e['pk'],e['payload']['decision'])
    for f in findings:
        f['review_revision'],f['decision']=reviewed.get(f['witness'],(0,None))
    return {'available':True,'reviewed_accounts':len(ids),'reviewed_commissions':len(rows),'findings':findings,'self_referral_records':StudentReferralAttribution.objects.filter(user_id__in=accounts).filter(user_id=F('referrer_id')).count(),'organic_self_referral_records':GrowthCampaignAttributionM03.objects.filter(campaign__unit__university=university,user_id=F('campaign__promoter_id')).count()}


@transaction.atomic
def review_risk(actor, university, now, commission_id, witness, expected_revision, decision, reason):
    """Caller must hold owner write MFA and transaction. Audit only, no ledger change."""
    from .business_m09 import owner
    owner(actor,lock=True)
    if type(commission_id) is not int or commission_id<1 or type(expected_revision) is not int or expected_revision<0 or decision not in ('investigate','false_positive') or not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Invalid review')
    # Serialize decisions for this commission and re-evaluate the exact current witness.
    StudentCommissionM01.objects.select_for_update().get(pk=commission_id)
    report=risk_report(actor,university,now)
    row=next((r for r in report.get('findings',[]) if r['commission_id']==commission_id and r['witness']==witness),None)
    if row is None:raise ValueError('Evidence changed; reload report')
    from cwic.services import record_event
    key=f'm48c-referral-review:{university.pk}:{witness}:{expected_revision}'
    payload={'commission_id':commission_id,'institution_id':university.pk,'witness':witness,'decision':decision,'reason':reason.strip(),'actor':str(actor.pk),'previous_review':expected_revision}
    existing=DomainEvent.objects.filter(key=key).first()
    if existing:
        if existing.kind=='business.referral_risk_review_m48c' and existing.payload==payload:return
        raise ValueError('Review replay conflicts with recorded evidence')
    if row['review_revision']!=expected_revision:raise ValueError('Review changed; reload report')
    record_event(key=key,kind='business.referral_risk_review_m48c',payload=payload)


def attribution_risk_report(actor, university, now, *, target=None):
    """Review recorded direct/organic conflicts even if no payment or reward exists.
    Scope: current verified recipient institution; historical promoter eligibility is not inferred.
    Bound candidate *findings*, not the first hundred ordinary registrations.
    """
    _owner(actor)
    from django.db.models import Exists, OuterRef, Q
    members=AcademicMembership.objects.filter(unit__university=university,verified=True).values('user_id')
    reverse=StudentReferralAttribution.objects.filter(user_id=OuterRef('referrer_id'),referrer_id=OuterRef('user_id'),created_at__lte=now)
    partner=ReferralAttribution.objects.filter(user_id=OuterRef('user_id'),created_at__lte=now)
    direct=StudentReferralAttribution.objects.filter(user_id__in=members,created_at__lte=now).annotate(reciprocal=Exists(reverse),partner_conflict=Exists(partner)).filter(Q(user_id=F('referrer_id'))|Q(reciprocal=True)|Q(partner_conflict=True))
    organic=GrowthCampaignAttributionM03.objects.filter(user_id__in=members,created_at__lte=now,campaign__promoter__isnull=False).filter(Q(user_id=F('campaign__promoter_id'))|Q(campaign__accepted_at__isnull=True)|Q(created_at__lt=F('campaign__accepted_at'))|Q(created_at__gte=F('campaign__expires_at'))|Q(created_at__gte=F('campaign__revoked_at'))).select_related('campaign')
    if target is not None:
        kind,pk=target
        if kind not in ('direct','organic') or type(pk) is not int or pk<1:raise ValueError('Invalid attribution target')
        direct=direct.filter(pk=pk) if kind=='direct' else direct.none()
        organic=organic.filter(pk=pk) if kind=='organic' else organic.none()
    d=list(direct.order_by('pk')[:101]);o=list(organic.order_by('pk')[:101]);truncated=len(d)>100 or len(o)>100
    rows=[]
    for r in d[:100]:
        rows.append({'kind':'direct','id':r.pk,'buyer':str(r.user_id),'promoter':str(r.referrer_id),'created_at':r.created_at,'reciprocal':r.reciprocal,'partner_conflict':r.partner_conflict})
    for r in o[:100]:
        c=r.campaign
        valid=c.accepted_at is not None and c.accepted_at<=r.created_at<c.expires_at and (c.revoked_at is None or r.created_at<c.revoked_at)
        rows.append({'kind':'organic','id':r.pk,'buyer':str(r.user_id),'promoter':str(c.promoter_id),'created_at':r.created_at,'campaign':c.pk,'accepted_at':c.accepted_at,'expires_at':c.expires_at,'revoked_at':c.revoked_at,'window_valid':valid})
    findings=attribution_findings(rows)
    witnesses=[r['witness'] for r in findings];reviews={}
    for event in DomainEvent.objects.filter(kind='business.attribution_risk_review_m48c',payload__institution_id=university.pk,payload__witness__in=witnesses).order_by('pk').values('pk','payload'):
        reviews[event['payload']['witness']]=(event['pk'],event['payload']['decision'])
    for f in findings:f['review_revision'],f['decision']=reviews.get(f['witness'],(0,None))
    return {'findings':findings,'truncated':truncated}


@transaction.atomic
def review_attribution_risk(actor, university, now, kind, pk, witness, expected_revision, decision, reason):
    from .business_m09 import owner
    from cwic.services import record_event
    owner(actor,lock=True)
    if kind not in ('direct','organic') or type(pk) is not int or pk<1 or type(expected_revision) is not int or expected_revision<0 or decision not in ('investigate','false_positive') or not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Invalid review')
    model=StudentReferralAttribution if kind=='direct' else GrowthCampaignAttributionM03
    model.objects.select_for_update().get(pk=pk)
    report=attribution_risk_report(actor,university,now,target=(kind,pk))
    row=next((f for f in report['findings'] if f['witness']==witness),None)
    if row is None:raise ValueError('Attribution evidence changed; reload report')
    payload={'kind':kind,'attribution_id':pk,'institution_id':university.pk,'witness':witness,'decision':decision,'reason':reason.strip(),'actor':str(actor.pk),'previous_review':expected_revision}
    key=f'm48c-attribution-review:{university.pk}:{witness}:{expected_revision}'
    old=DomainEvent.objects.filter(key=key).first()
    if old:
        if old.kind=='business.attribution_risk_review_m48c' and old.payload==payload:return
        raise ValueError('Review replay conflicts')
    if row['review_revision']!=expected_revision:raise ValueError('Review changed; reload report')
    record_event(key=key,kind='business.attribution_risk_review_m48c',payload=payload)
