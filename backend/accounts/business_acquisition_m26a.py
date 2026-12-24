"""M26A owner-verified advertiser attribution and campaign commission accrual.

LC02 fixed listing commissions and UAD02 university-ad renewal commissions share
only the existing M14 reward ledger. No transfer or provider charge is initiated.
"""
import re
from django.db import transaction
from django.db.models import Sum, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, FinanceAttachment
from cwic.services import record_event
from cwic.finance055k import source_evidence
from .models import (
    BusinessAcquisitionM26A, BusinessAcquisitionAccountM26A,
    BusinessCampaignCommissionClaimM26A, ListingCommissionPolicyM26A,
    CommercialLeadM15, AmbassadorAppointmentM12, StudentUser, RewardLedgerEntryM14,
)
from .business_m09 import owner, audit
from .commercial_collection_m15 import lock
from .financial_core_rules_m14 import add_months
from .business_acquisition_rules_m26a import (
    identity_digest, product_type, listing_commission, university_ad_commission,
    UNIVERSITY_AD_RENEWAL_BPS, UNIVERSITY_AD_RENEWAL_MONTHS,
    UNIVERSITY_AD_POLICY_EVENT, UNIVERSITY_AD_POLICY_V3, UNIVERSITY_AD_POLICY_LEGACY,
    university_ad_count_commission, university_ad_policy_version, historical_remaining_renewals,
)


def _audit_once(kind, scope, payload):
    record_event(key=f'm26a:{kind}:{str(scope)[:100]}', kind='business.'+kind, payload=payload)


def _evidence(actor, digest, *, not_before=None):
    if not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest):
        raise ValueError('SHA-256 owner evidence required')
    source_evidence(digest)
    row = FinanceAttachment.objects.select_for_update().get(sha256=digest)
    if row.uploaded_by_id != actor.pk or (not_before and row.created_at < not_before):
        raise ValueError('Fresh owner-uploaded evidence required')
    return row


def _approved_advertiser(account_id):
    from . import campaigns_r64 as campaigns
    account = StudentUser.objects.select_for_update().filter(
        pk=account_id, is_active=True, email_verified=True,
        is_staff=False, is_superuser=False,
    ).first()
    business = campaigns.latest('partner', str(account_id)) if account else None
    if not account or not business or business.payload.get('state') != 'approved':
        raise ValueError('Approved verified advertiser account required')
    return account


def _service_active_at(appointment, at):
    return appointment.service_periods.filter(
        starts_at__lte=at, expires_at__gt=at,
    ).filter(Q(closed_at__isnull=True) | Q(closed_at__gt=at)).exists()


@transaction.atomic
def bind_advertiser(actor, lead_id, advertiser_id, business_reference, evidence_sha256, reason):
    """Owner binds an approved ambassador lead to a verified canonical business identity.

    Repeated advertiser accounts for the same business may be added only when the
    canonical digest resolves to the same original acquiring ambassador.
    """
    owner(actor,lock=True)
    lock()
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 240:
        raise ValueError('Owner attribution reason required')
    digest = identity_digest(business_reference)
    lead = CommercialLeadM15.objects.select_for_update().get(pk=lead_id)
    if lead.state != 'reviewed' or lead.category not in ('advertising', 'campus_business'):
        raise ValueError('Owner-reviewed advertising or business-listing lead required')
    appointment = AmbassadorAppointmentM12.objects.select_for_update().get(pk=lead.appointment_id)
    if appointment.user_id == advertiser_id or not _service_active_at(appointment, lead.created_at):
        raise ValueError('Lead must originate from the appointed ambassador during active service')
    advertiser = _approved_advertiser(advertiser_id)
    evidence = _evidence(actor, evidence_sha256, not_before=lead.created_at)

    acquisition = BusinessAcquisitionM26A.objects.select_for_update().filter(
        business_identity_digest=digest
    ).first()
    account_binding = BusinessAcquisitionAccountM26A.objects.select_for_update().filter(
        advertiser=advertiser
    ).first()
    if account_binding:
        if acquisition and account_binding.acquisition_id == acquisition.pk:
            return account_binding
        audit('m26a_advertiser_attribution_conflict', {
            'advertiser': str(advertiser.pk), 'existing_acquisition': account_binding.acquisition_id,
            'requested_identity_digest': digest, 'actor': str(actor.pk), 'review_required': True,
        })
        return {'review_required': True, 'reason': 'Advertiser account is already bound to another verified business identity.'}

    if acquisition:
        if acquisition.appointment_id != appointment.pk:
            audit('m26a_business_identity_attribution_conflict', {
                'identity_digest': digest, 'existing_appointment': acquisition.appointment_id,
                'requested_appointment': appointment.pk, 'advertiser': str(advertiser.pk),
                'actor': str(actor.pk), 'review_required': True,
            })
            return {'review_required': True, 'reason': 'Business identity already has an acquiring ambassador.'}
        return {'alias_required': True, 'acquisition_id': acquisition.pk,
                'reason': 'Use the existing acquisition record to add this verified advertiser account alias.'}

    if BusinessAcquisitionM26A.objects.select_for_update().filter(source_lead=lead).exists():
        audit('m26a_source_lead_attribution_conflict', {
            'lead': lead.pk, 'advertiser': str(advertiser.pk), 'identity_digest': digest,
            'actor': str(actor.pk), 'review_required': True,
        })
        return {'review_required': True, 'reason': 'This ambassador lead is already bound to another business identity.'}
    acquisition = BusinessAcquisitionM26A.objects.create(
        business_identity_digest=digest, appointment=appointment, source_lead=lead,
        verification_evidence_sha256=evidence.sha256, approved_by=actor,
        approved_at=timezone.now(), reason=reason.strip(),
    )
    binding = BusinessAcquisitionAccountM26A.objects.create(
        acquisition=acquisition, advertiser=advertiser,
        verification_evidence_sha256=evidence.sha256, approved_by=actor,
        reason=reason.strip(),
    )
    audit('m26a_business_acquisition_bound', {
        'acquisition': acquisition.pk, 'lead': lead.pk, 'appointment': appointment.pk,
        'advertiser': str(advertiser.pk), 'identity_digest': digest,
        'actor': str(actor.pk), 'evidence': evidence.sha256,
    })
    return binding


@transaction.atomic
def bind_advertiser_alias(actor, acquisition_id, advertiser_id, evidence_sha256, reason):
    owner(actor,lock=True)
    lock()
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 240:
        raise ValueError('Owner alias-verification reason required')
    acquisition=BusinessAcquisitionM26A.objects.select_for_update().get(pk=acquisition_id)
    advertiser=_approved_advertiser(advertiser_id)
    evidence=_evidence(actor,evidence_sha256)
    existing=BusinessAcquisitionAccountM26A.objects.select_for_update().filter(advertiser=advertiser).first()
    if existing:
        if existing.acquisition_id==acquisition.pk:
            return existing
        audit('m26a_advertiser_attribution_conflict', {
            'advertiser': str(advertiser.pk), 'existing_acquisition': existing.acquisition_id,
            'requested_acquisition': acquisition.pk, 'actor': str(actor.pk),
            'review_required': True,
        })
        return {'review_required': True, 'reason': 'Advertiser account is already bound to another business identity.'}
    binding=BusinessAcquisitionAccountM26A.objects.create(
        acquisition=acquisition, advertiser=advertiser,
        verification_evidence_sha256=evidence.sha256, approved_by=actor,
        reason=reason.strip(),
    )
    audit('m26a_advertiser_account_alias_bound', {
        'acquisition': acquisition.pk, 'advertiser': str(advertiser.pk),
        'identity_digest': acquisition.business_identity_digest,
        'actor': str(actor.pk), 'evidence': evidence.sha256, 'reason': reason.strip(),
    })
    return binding


def same_verified_business(first_account_id, second_account_id):
    first = BusinessAcquisitionAccountM26A.objects.filter(
        advertiser_id=first_account_id
    ).values_list('acquisition_id', flat=True).first()
    if first is None:
        return False
    second = BusinessAcquisitionAccountM26A.objects.filter(
        advertiser_id=second_account_id
    ).values_list('acquisition_id', flat=True).first()
    return second is not None and first == second


def current_listing_policy(at=None):
    at = at or timezone.now()
    return ListingCommissionPolicyM26A.objects.filter(
        effective_at__lte=at
    ).order_by('-effective_at', '-pk').first()


@transaction.atomic
def publish_listing_policy(actor, expected_policy_id, initial_kobo, renewal_kobo, renewal_limit, reason, effective_at=None):
    owner(actor,lock=True)
    lock()
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 240:
        raise ValueError('Policy reason required')
    if type(initial_kobo) is not int or not 0 <= initial_kobo <= 1000000000:
        raise ValueError('Initial commission must be valid integer kobo')
    if type(renewal_kobo) is not int or not 0 <= renewal_kobo <= 1000000000:
        raise ValueError('Renewal commission must be valid integer kobo')
    if type(renewal_limit) is not int or not 0 <= renewal_limit <= 120:
        raise ValueError('Renewal cap outside supported range')
    latest = ListingCommissionPolicyM26A.objects.select_for_update().order_by('-effective_at', '-pk').first()
    if (latest.pk if latest else 0) != expected_policy_id:
        raise ValueError('Listing commission policy changed; reload before publishing')
    if effective_at is None:
        when = timezone.now()
    else:
        when = effective_at
        if timezone.is_naive(when) or when < timezone.now():
            raise ValueError('Commission policy cannot be backdated')
    if latest and when < latest.effective_at:
        raise ValueError('New listing commission policy must not precede the latest scheduled version')
    from .listing_service_r163 import current_rate
    _, rate = current_rate()
    if initial_kobo > rate['amount_kobo'] or renewal_kobo > rate['amount_kobo']:
        raise ValueError('Commission cannot exceed the current listing fee')
    row = ListingCommissionPolicyM26A.objects.create(
        initial_kobo=initial_kobo, renewal_kobo=renewal_kobo,
        renewal_limit=renewal_limit, effective_at=when,
        actor=actor, reason=reason.strip(),
    )
    audit('m26a_listing_commission_policy_published', {
        'policy': row.pk, 'initial_kobo': initial_kobo, 'renewal_kobo': renewal_kobo,
        'renewal_limit': renewal_limit, 'effective_at': when.isoformat(), 'actor': str(actor.pk),
    })
    return row


def _campaign_settlement(campaign_identity):
    from . import campaigns_r64 as campaigns
    from . import campaign_finance_r65 as finance
    row = campaigns.latest('campaign', campaign_identity)
    if not row or row.payload.get('agreement') or row.payload.get('state') not in ('approved', 'paused', 'closed'):
        return None
    invoice = finance.contract(campaign_identity)
    if not invoice or invoice.payload.get('campaign') != campaign_identity:
        return None
    ready, collected, returned = campaigns.funding(row.payload)
    if not ready or returned or collected != invoice.payload['total_kobo']:
        return None
    postings = list(DomainEvent.objects.filter(
        kind=finance.POSTING, payload__campaign=campaign_identity,
        payload__operation__in=('receive', 'provider_receive', 'provider_allocate'),
    ).order_by('pk')[:1001])
    if not postings or len(postings) > 1000:
        return None
    dates = [parse_datetime(event.payload.get('occurred_at', '')) for event in postings]
    if any(value is None or timezone.is_naive(value) for value in dates):
        raise ValueError('Verified campaign settlement timestamps required')
    settled_at = max(dates)
    ends_at = parse_datetime(row.payload.get('ends_at', ''))
    if ends_at is None or timezone.is_naive(ends_at) or settled_at > ends_at:
        # Late charges on expired/closed campaigns are reconciled and refunded,
        # but do not create ambassador commission liabilities.
        return None
    partner = DomainEvent.objects.filter(
        kind=campaigns.PREFIX + 'partner', payload__identity=str(row.payload['partner']),
        created_at__lte=settled_at,
    ).order_by('-pk').first()
    if not partner or partner.payload.get('state') != 'approved':
        return None
    first = DomainEvent.objects.filter(
        kind=campaigns.PREFIX + 'campaign', payload__identity=campaign_identity
    ).order_by('pk').first()
    if not first:
        raise ValueError('Original campaign submission missing')
    return row, invoice, settled_at, first.created_at


def _has_prior_paid_product_campaign(acquisition, product, current_identity, current_settled_at):
    # Prevent an existing advertiser from resetting an initial commission via a new listing/account.
    from . import campaigns_r64 as campaigns
    from . import campaign_finance_r65 as finance
    account_ids=[str(value) for value in BusinessAcquisitionAccountM26A.objects.filter(
        acquisition=acquisition
    ).values_list('advertiser_id', flat=True)]
    if not account_ids:
        return False
    candidates=list(DomainEvent.objects.filter(
        kind=campaigns.PREFIX+'campaign', payload__partner__in=account_ids,
        payload__terms__kind__in=('campus_business','event'),
        created_at__lt=current_settled_at,
    ).order_by('-pk')[:201])
    if len(candidates)>200:
        _audit_once('m26a_initial_commission_prior_campaign_scan_bounded', f'{acquisition.pk}:{current_identity}', {
            'acquisition': acquisition.pk, 'identity_digest': acquisition.business_identity_digest,
            'current_campaign': current_identity, 'candidate_count_at_least': len(candidates),
            'actor': 'system', 'review_required': True,
        })
        return True
    seen=set()
    for event in candidates:
        prior_identity=event.payload.get('identity')
        if not prior_identity or prior_identity==current_identity or prior_identity in seen:
            continue
        seen.add(prior_identity)
        # Events are newest-first and bounded to those existing by the current settlement time.
        # The first event seen for an identity is therefore its latest known version at that time.
        prior=event
        if (prior.payload.get('agreement') or prior.payload.get('state') not in ('approved','paused','closed')
                or product_type(prior.payload.get('terms',{}).get('kind'),prior.payload.get('university'),prior.payload.get('university_ad_quote'))!=product):
            continue
        ready,collected,returned=campaigns.funding(prior.payload)
        invoice=finance.contract(prior_identity)
        if not ready or returned or not invoice or collected!=invoice.payload.get('total_kobo'):
            continue
        ends_at=parse_datetime(prior.payload.get('ends_at',''))
        if ends_at is None or timezone.is_naive(ends_at):
            continue
        postings=list(DomainEvent.objects.filter(
            kind=finance.POSTING, payload__campaign=prior_identity,
            payload__operation__in=('receive','provider_receive','provider_allocate'),
        ).order_by('pk')[:101])
        if not postings or len(postings)>100:
            continue
        dates=[parse_datetime(row.payload.get('occurred_at','')) for row in postings]
        if any(value is None or timezone.is_naive(value) for value in dates):
            continue
        paid_at=max(dates)
        if paid_at<=ends_at and paid_at<current_settled_at:
            _audit_once('m26a_prior_campaign_prevents_initial_commission', f'{acquisition.pk}:{product}:{prior_identity}:{current_identity}', {
                'acquisition': acquisition.pk, 'identity_digest': acquisition.business_identity_digest,
                'current_campaign': current_identity, 'prior_campaign': prior_identity,
                'product_type': product, 'prior_settled_at': paid_at.isoformat(),
            })
            return True
    return False


@transaction.atomic
def process_campaign_settlement(campaign_identity):
    """Accrue one fully bank-settled LC02/UAD02 claim, idempotently."""
    lock()
    context = _campaign_settlement(campaign_identity)
    if not context:
        return None
    campaign_row, invoice, settled_at, campaign_created_at = context
    data = campaign_row.payload
    from .university_ad_pricing_m27a import validate_snapshot
    validate_snapshot(data)
    product = product_type(data.get('terms', {}).get('kind'), data.get('university'),data.get('university_ad_quote'))
    if product is None:
        return None
    binding = BusinessAcquisitionAccountM26A.objects.select_for_update(of=('self',)).select_related(
        'acquisition__appointment', 'acquisition__source_lead__policy'
    ).filter(advertiser_id=data['partner']).first()
    if not binding:
        return None
    acquisition = BusinessAcquisitionM26A.objects.select_for_update().get(pk=binding.acquisition_id)
    if acquisition.approved_at > settled_at or acquisition.source_lead.created_at > campaign_created_at:
        return None

    existing = BusinessCampaignCommissionClaimM26A.objects.select_for_update().filter(
        campaign_identity=campaign_identity
    ).first()
    if existing:
        if existing.acquisition_id != acquisition.pk or existing.product_type != product or existing.gross_kobo != invoice.payload['total_kobo']:
            raise ValueError('Campaign commission claim conflicts with verified campaign identity')
        if existing.commission_kobo and not existing.ledger_entry_id:
            _post_claim(existing, acquisition)
        return existing

    policy_version = None
    if product == 'university_ad':
        boundary = DomainEvent.objects.get(key='uad02-r173-policy-v3', kind=UNIVERSITY_AD_POLICY_EVENT)
        policy_version = university_ad_policy_version(campaign_created_at, boundary.created_at)
    renewal_of = data.get('renewal_of')
    if renewal_of:
        prior = BusinessCampaignCommissionClaimM26A.objects.select_for_update().filter(
            campaign_identity=renewal_of, acquisition=acquisition, product_type=product
        ).first()
        if prior:
            if prior.reason == 'cap_exhausted' or (prior.reason == 'window_expired' and policy_version != UNIVERSITY_AD_POLICY_V3):
                return None
            if settled_at < prior.settled_at:
                raise ValueError('Renewal settlement precedes previous verified settlement')
            latest_claim = BusinessCampaignCommissionClaimM26A.objects.select_for_update(of=('self',)).filter(
                acquisition=acquisition, product_type=product
            ).order_by('-ordinal', '-pk').first()
            if not latest_claim or latest_claim.pk != prior.pk:
                return None
            ordinal = prior.ordinal + 1
        else:
            # A renewal can change from a non-targeted event listing to a
            # university-targeted advertising product (or vice versa). Start
            # that product's own sequence only when no earlier paid campaign
            # or claim for that same product exists; never reset its counter.
            if BusinessCampaignCommissionClaimM26A.objects.select_for_update().filter(
                acquisition=acquisition, product_type=product
            ).exists():
                return None
            if _has_prior_paid_product_campaign(acquisition, product, campaign_identity, settled_at):
                return None
            ordinal = 1
    else:
        if BusinessCampaignCommissionClaimM26A.objects.select_for_update().filter(
            acquisition=acquisition, product_type=product
        ).exists():
            return None
        if _has_prior_paid_product_campaign(acquisition, product, campaign_identity, settled_at):
            return None
        ordinal = 1

    gross = invoice.payload['total_kobo']
    commission = 0
    listing_policy = None
    from .university_ad_config_rules_r176 import DEFAULT as uad_default, commission as uad_commission, remaining as uad_remaining
    uad_config=dict(uad_default)
    q=data.get("university_ad_quote") or {}
    if q.get("commission_terms"):
        uad_config.update(q["commission_terms"],base_kobo=q["base_kobo"],additional_unit_kobo=q["additional_unit_kobo"],days=q["days"])
    window_start = window_end = None
    if product == 'listing':
        listing_policy = ListingCommissionPolicyM26A.objects.get(pk=data["listing_commission_policy_id"]) if data.get("listing_commission_policy_id") else current_listing_policy(settled_at)
        if not listing_policy:
            return None
        commission, reason = listing_commission(
            ordinal, listing_policy.initial_kobo, listing_policy.renewal_kobo,
            listing_policy.renewal_limit,
        )
        if commission > gross:
            raise ValueError('Approved listing commission exceeds the settled listing fee')
    elif policy_version == UNIVERSITY_AD_POLICY_V3:
        # New terms use only the verified product ordinal. Existing historical claims stay immutable.
        commission, reason = uad_commission(uad_config,gross,ordinal)
    else:
        if ordinal == 1:
            commission, window_start, _, reason = university_ad_commission(
                gross, ordinal, settled_at, None, None,
            )
            window_end = add_months(settled_at, UNIVERSITY_AD_RENEWAL_MONTHS)
        else:
            root = BusinessCampaignCommissionClaimM26A.objects.select_for_update().filter(
                acquisition=acquisition, product_type='university_ad', ordinal=1
            ).first()
            if not root or not root.window_start or not root.window_end:
                return None
            commission, window_start, window_end, reason = university_ad_commission(
                gross, ordinal, settled_at, root.window_start, root.window_end,
            )
    if commission > gross:
        raise ValueError('Commission exceeds verified settled campaign amount')

    claim = BusinessCampaignCommissionClaimM26A.objects.create(
        acquisition=acquisition, campaign_identity=campaign_identity,
        campaign_event_id=campaign_row.pk, product_type=product,
        ordinal=ordinal, gross_kobo=gross, commission_kobo=commission,
        settled_at=settled_at, window_start=window_start, window_end=window_end,
        listing_policy=listing_policy, reason=reason,
        metadata={
            'renewal_of': renewal_of,
            'university_id': data.get('university'),
            'university_ids': data.get('university_ids',[]),
            'campaign_kind': data.get('terms', {}).get('kind'),
            'settlement_invoice_id': invoice.pk,
            'commission_bps': uad_config['renewal_bps'] if product == 'university_ad' and reason == 'renewal' and policy_version==UNIVERSITY_AD_POLICY_V3 else UNIVERSITY_AD_RENEWAL_BPS if product=='university_ad' and reason=='renewal' else None,
            'university_ad_terms': uad_config if policy_version==UNIVERSITY_AD_POLICY_V3 else None,
            'commission_policy_version': policy_version,
            'remaining_renewals': uad_remaining(uad_config,ordinal) if policy_version == UNIVERSITY_AD_POLICY_V3 else None,
            'commission_policy_id': listing_policy.pk if listing_policy else None,
        },
    )
    if commission:
        _post_claim(claim, acquisition)
    audit('m26a_campaign_commission_claimed', {
        'claim': claim.pk, 'campaign': campaign_identity, 'acquisition': acquisition.pk,
        'product_type': product, 'ordinal': ordinal, 'gross_kobo': gross,
        'commission_kobo': commission, 'reason': reason, 'settled_at': settled_at.isoformat(),
    })
    return claim


def _post_claim(claim, acquisition):
    if claim.ledger_entry_id:
        return claim.ledger_entry
    if claim.commission_kobo <= 0:
        return None
    from .financial_core_m14 import create_accrual
    from .policy_invalidation_m09_r33 import programme_ready
    lead = acquisition.source_lead
    entry = create_accrual(
        category='commercial_commission', beneficiary=acquisition.appointment.user,
        source_key=f'm26a-campaign-commission:{claim.pk}',
        source_type='m26a_campaign_commission', source_id=claim.pk,
        amount_kobo=claim.commission_kobo, policy=lead.policy,
        appointment=acquisition.appointment, university=acquisition.appointment.university,
        occurred_at=claim.settled_at, window_start=claim.window_start,
        window_end=claim.window_end,
        cash_eligible=programme_ready('unified_withdrawals', claim.settled_at),
        metadata={
            'claim_id': claim.pk, 'campaign_identity': claim.campaign_identity,
            'product_type': claim.product_type, 'ordinal': claim.ordinal,
            'gross_kobo': claim.gross_kobo, 'commission_kobo': claim.commission_kobo,
            'listing_policy_id': claim.listing_policy_id,
            **({'commission_policy_version': claim.metadata['commission_policy_version']} if claim.metadata.get('commission_policy_version') else {}),
            'window_start': claim.window_start.isoformat() if claim.window_start else None,
            'window_end': claim.window_end.isoformat() if claim.window_end else None,
        },
    )
    claim.ledger_entry = entry
    claim.save(update_fields=['ledger_entry'])
    return entry


@transaction.atomic
def reconcile_campaign_refund(campaign_identity):
    """Reconcile proportional reversals and restorations after refunds/chargeback reversals."""
    lock()
    claim = BusinessCampaignCommissionClaimM26A.objects.select_for_update(of=('self',)).filter(
        campaign_identity=campaign_identity
    ).select_related('ledger_entry','ledger_entry__policy','acquisition__appointment','acquisition__appointment__university','listing_policy').first()
    if not claim or not claim.ledger_entry_id or claim.commission_kobo <= 0:
        return None
    from . import campaign_finance_r65 as finance
    summary = finance.summary(campaign_identity)
    if not summary:
        return None
    returned = min(claim.gross_kobo, summary['returned'])
    prior_reversed = claim.ledger_entry.reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0
    recovery_entries = list(RewardLedgerEntryM14.objects.filter(
        source_type='m26a_campaign_commission_recovery', source_id=claim.pk
    ).prefetch_related('reversals').order_by('pk')[:101])
    if len(recovery_entries)>100:
        _audit_once('m26a_campaign_commission_recovery_scan_bounded', str(claim.pk), {
            'claim': claim.pk, 'campaign': campaign_identity, 'review_required': True,
            'reason': 'Recovery history exceeds the bounded reconciliation window.',
        })
        return None
    prior_recovered = sum(max(0, entry.amount_kobo-sum(reversal.amount_kobo for reversal in entry.reversals.all())) for entry in recovery_entries)
    net_reversed = max(0, prior_reversed-prior_recovered)
    target_reversed = (claim.commission_kobo*returned)//claim.gross_kobo
    delta = target_reversed-net_reversed
    posting_id=DomainEvent.objects.filter(
        kind=finance.POSTING, payload__campaign=campaign_identity
    ).order_by('-pk').values_list('pk',flat=True).first()
    if posting_id is None:
        return None
    if delta > 0:
        from .financial_core_m14 import reverse_accrual
        from .financial_core_m14 import _entry_net
        entries=[claim.ledger_entry,*recovery_entries]
        remaining=delta; plan=[]
        for entry in entries:
            part=min(remaining,_entry_net(entry))
            if part:plan.append((entry,part));remaining-=part
            if not remaining:break
        if remaining:raise ValueError('Refund exceeds combined campaign accrual and recovery liabilities')
        reversals=[]
        for entry,part in plan:
            row=reverse_accrual(entry,part,
                source_key=f'm26a-campaign-refund:{claim.pk}:{posting_id}:{target_reversed}:{entry.pk}:{prior_reversed}',
                reason='Verified proportional refund or chargeback of the original advertising/listing campaign')
            reversals.append(row)
        audit('m26a_campaign_commission_reversed', {
            'claim': claim.pk, 'campaign': campaign_identity, 'returned_kobo': returned,
            'target_reversal_kobo': target_reversed, 'incremental_reversal_kobo': delta,
            'reversal': reversals[-1].pk, 'reversals': [r.pk for r in reversals],
        })
        return reversals[-1]
    if delta < 0:
        from .financial_core_m14 import create_accrual
        from .policy_invalidation_m09_r33 import programme_ready
        now=timezone.now()
        row=create_accrual(
            category='commercial_commission', beneficiary=claim.acquisition.appointment.user,
            source_key=f'm26a-campaign-recovery:{claim.pk}:{posting_id}:{target_reversed}:{prior_recovered}',
            source_type='m26a_campaign_commission_recovery', source_id=claim.pk,
            amount_kobo=-delta, appointment=claim.acquisition.appointment,
            university=claim.acquisition.appointment.university, policy=claim.ledger_entry.policy,
            occurred_at=now, window_start=claim.window_start, window_end=claim.window_end,
            cash_eligible=programme_ready('unified_withdrawals',now),
            metadata={'claim':claim.pk,'campaign':campaign_identity,'restored_after_refund_or_chargeback_reversal':True,'target_reversal_kobo':target_reversed},
        )
        audit('m26a_campaign_commission_restored', {
            'claim': claim.pk, 'campaign': campaign_identity, 'returned_kobo': returned,
            'target_reversal_kobo': target_reversed, 'restored_kobo': -delta,
            'ledger_entry': row.pk,
        })
        return row
    return None


def process_campaign_settlement_safely(campaign_identity):
    # Commission failures must never roll back a verified advertiser payment.
    try:
        return process_campaign_settlement(campaign_identity)
    except Exception as exc:
        _audit_once('m26a_commission_processing_deferred', f'{campaign_identity}:{type(exc).__name__}', {
            'campaign': str(campaign_identity), 'exception_type': type(exc).__name__,
            'retry_on_next_campaign_event': True,
        })
        return None


def reconcile_campaign_refund_safely(campaign_identity):
    # A reward-reversal issue must not roll back the verified advertiser refund.
    try:
        return reconcile_campaign_refund(campaign_identity)
    except Exception as exc:
        _audit_once('m26a_campaign_commission_reversal_deferred', f'{campaign_identity}:{type(exc).__name__}', {
            'campaign': str(campaign_identity), 'exception_type': type(exc).__name__,
            'review_required': True, 'retry_on_next_financial_event': True,
        })
        return None


def campaign_commissions_for(user, limit=100):
    limit=max(1,min(int(limit),100))
    rows = list(BusinessCampaignCommissionClaimM26A.objects.filter(
        acquisition__appointment__user=user
    ).select_related('ledger_entry','listing_policy','acquisition__source_lead').prefetch_related('ledger_entry__reversals').order_by('-settled_at', '-pk')[:limit])
    claim_ids=[row.pk for row in rows]
    recovery_totals={}
    recovery_cash_totals={}
    for entry in RewardLedgerEntryM14.objects.filter(
        source_type='m26a_campaign_commission_recovery', source_id__in=claim_ids
    ).prefetch_related('reversals').order_by('pk'):
        net_recovery=max(0,entry.amount_kobo-sum(reversal.amount_kobo for reversal in entry.reversals.all()))
        recovery_totals[entry.source_id]=recovery_totals.get(entry.source_id,0)+net_recovery
        if entry.cash_eligible:
            recovery_cash_totals[entry.source_id]=recovery_cash_totals.get(entry.source_id,0)+net_recovery
    result = []
    for row in rows:
        reversed_kobo = sum(reversal.amount_kobo for reversal in row.ledger_entry.reversals.all()) if row.ledger_entry_id else 0
        recovered_kobo = recovery_totals.get(row.pk,0)
        net_kobo = max(0,min(row.commission_kobo,row.commission_kobo-reversed_kobo+recovered_kobo))
        original_cash_kobo=max(0,row.commission_kobo-reversed_kobo) if row.ledger_entry_id and row.ledger_entry.cash_eligible else 0
        recovery_cash_kobo=recovery_cash_totals.get(row.pk,0)
        cash_eligible_kobo=min(net_kobo,original_cash_kobo+recovery_cash_kobo)
        result.append({
            'id': row.pk, 'business_label': row.acquisition.source_lead.title if row.acquisition.source_lead_id else 'Attributed business', 'product_type': row.product_type, 'ordinal': row.ordinal,
            'gross_kobo': row.gross_kobo, 'commission_kobo': row.commission_kobo,
            'net_commission_kobo': net_kobo,
            'recovered_kobo': recovered_kobo,
            'gross_ngn': row.gross_kobo // 100,
            'commission_ngn': row.commission_kobo // 100,
            'net_commission_ngn': net_kobo // 100,
            'commission_payable': net_kobo > 0,
            'settled_at': row.settled_at.isoformat(),
            'window_end': row.window_end.isoformat() if row.window_end else None,
            'reason': row.reason,
            'commission_policy_version': row.metadata.get('commission_policy_version') or (UNIVERSITY_AD_POLICY_LEGACY if row.product_type=='university_ad' else 'LC02'),
            'remaining_renewals': historical_remaining_renewals(row.metadata,row.ordinal) if row.product_type=='university_ad' else (max(0,row.listing_policy.renewal_limit+1-row.ordinal) if row.listing_policy_id else None),
            'cash_eligible': bool(net_kobo > 0 and cash_eligible_kobo >= net_kobo),
        })
    return result
