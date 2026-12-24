"""Read-only owner institution analytics over canonical existing records.
Activity is an opted-in growth record, not universal platform use or a measure of churn.
No identifiers, additional tracking, financial attribution or incentives are produced.
"""
from datetime import timedelta
from django.db.models import Exists, OuterRef, F, Count, Q, Subquery
from cwic.models import AcademicMembership, University
from .models import GrowthConsentM03, GrowthCampaignAttributionM03, CommunityAmbassadorMembershipM48A, AmbassadorAppointmentM12, StudentReferralAttribution, ReferralAttribution
from .community_growth_rules_m48c import activity_breakdown
from .ambassador_operations_rules_r351 import acquisition_overlap,founding_status


def institution_report(actor, code, now, department_code="", review_renewals=False):
    if not (actor.is_active and actor.is_staff and actor.is_superuser):
        raise PermissionError('Owner required')
    if not isinstance(code, str) or not 1 <= len(code) <= 80:
        raise ValueError('Select an institution')
    uni=University.objects.filter(code=code).first()
    if uni is None:
        raise ValueError('Unknown institution')
    base=AcademicMembership.objects.filter(unit__university=uni, verified=True,
        user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False)
    consent=GrowthConsentM03.objects.filter(user_id=OuterRef('user_id'),opted_in=True,consent_changed_at__lte=now)
    recent=consent.filter(last_activity_at__gte=now-timedelta(days=30),last_activity_at__lte=now).filter(last_activity_at__gte=F('consent_changed_at'))
    def counts(qs):
        # Single aggregate statement so the numerator and denominator share a snapshot.
        v=qs.annotate(observable=Exists(consent),recent=Exists(recent)).aggregate(
            total=Count('pk'),consented=Count('pk',filter=Q(observable=True)),observed=Count('pk',filter=Q(recent=True)))
        return activity_breakdown(v['total'],v['consented'],v['observed'])
    # Require current matching verified membership; avoid stale community roles after a transfer.
    current_binding=base.filter(user_id=OuterRef('user_id'),unit_id=OuterRef('academic_unit_id'))
    community=CommunityAmbassadorMembershipM48A.objects.filter(cohort__university=uni,cohort__enabled=True,state='active').filter(Exists(current_binding))
    from .community_ambassador_rules_m48a import CONSENT_VERSION, CONSENT_SHA256
    community=community.filter(consent_version=CONSENT_VERSION,consent_sha256=CONSENT_SHA256)
    # Canonical organic attribution is one row per account; exclude self-attribution and missing promoter.
    attributions=GrowthCampaignAttributionM03.objects.filter(campaign__unit__university=uni,
        created_at__lte=now,campaign__promoter__isnull=False).exclude(user_id=F('campaign__promoter_id'))
    current_destination=base.filter(user_id=OuterRef('user_id'))
    a=attributions.annotate(current_destination=Exists(current_destination)).aggregate(
        attributed=Count('user_id',distinct=True),current_bound=Count('user_id',filter=Q(current_destination=True),distinct=True))
    # Current recipient institution only: direct referrals have no historical
    # university proof. An organic campaign is retained separately by origin.
    direct=StudentReferralAttribution.objects.filter(user_id=OuterRef('user_id'),created_at__lte=now).exclude(user_id=F('referrer_id'))
    organic=attributions.filter(user_id=OuterRef('user_id'))
    partner=ReferralAttribution.objects.filter(user_id=OuterRef('user_id'),created_at__lte=now)
    flags=base.annotate(direct=Exists(direct),organic=Exists(organic),partner=Exists(partner),
        direct_promoter=Subquery(direct.values('referrer_id')[:1]),
        organic_promoter=Subquery(organic.values('campaign__promoter_id')[:1]))
    overlap=flags.aggregate(d=Count('pk',filter=Q(direct=True)),o=Count('pk',filter=Q(organic=True)),
        b=Count('pk',filter=Q(direct=True,organic=True)),
        s=Count('pk',filter=Q(direct=True,organic=True,direct_promoter=F('organic_promoter'))),
        p=Count('pk',filter=Q(direct=True,partner=True)))
    attribution=acquisition_overlap(direct=overlap['d'],organic=overlap['o'],both=overlap['b'],same_promoter=overlap['s'],partner_conflicts=overlap['p'])
    # Service records may become ineligible before a scheduled supervisor
    # sees them. Never display such records as currently active. Aggregate
    # on a single statement; no private student identities or activity logs.
    founding=AmbassadorAppointmentM12.objects.filter(university=uni,state__in=('invited','accepted','active','suspended'),created_at__lte=now)
    eligible=base.filter(user_id=OuterRef('user_id'))
    current=Q(state='active',eligible=True,service_until__gt=now,policy__isnull=False,accepted_at__isnull=False)
    status=founding.annotate(eligible=Exists(eligible),observable=Exists(consent),recent=Exists(recent)).aggregate(
        invited=Count('pk',filter=Q(state='invited')),accepted=Count('pk',filter=Q(state='accepted')),
        suspended=Count('pk',filter=Q(state='suspended')),
        stale=Count('pk',filter=Q(state='active')&~current),
        active=Count('pk',filter=current),consented=Count('pk',filter=current&Q(observable=True)),
        observed=Count('pk',filter=current&Q(recent=True)))
    founding_review=founding_status(invited=status['invited'],accepted=status['accepted'],suspended=status['suspended'],
        expired_or_ineligible=status['stale'],active=status['active'],consented=status['consented'],observed=status['observed'])
    from .community_outreach_reporting_m48c import outreach_report, focus_retention
    outreach=outreach_report(actor,uni,now,department_code)
    retention=focus_retention(actor,uni,now)
    registration_retention=focus_retention(actor,uni,now,registration_cohort=True)
    renewals=None
    registration_renewals=None
    if review_renewals is True:
        from .community_outreach_reporting_m48c import settled_renewal_review
        renewals=settled_renewal_review(actor,uni,now)
        registration_renewals=settled_renewal_review(actor,uni,now,registration_cohort=True)
    return {'outreach':outreach,'focus_retention':retention,'registration_retention':registration_retention,'renewals':renewals,'registration_renewals':registration_renewals,'institution':uni.name,'as_of':now,'accounts':counts(base),'community':counts(community),
            'founding_review':founding_review,'acquisition_overlap':attribution,'attributed_registrations':a['attributed'],'currently_bound_attributed':a['current_bound'],
            'institution_population':None,'population_penetration':None}
