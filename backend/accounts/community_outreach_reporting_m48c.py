"""Existing Growth Board: bounded owner-only, institution-scoped reporting.

No new data collection, persistent store, financial eligibility or rewards.
Only approved ended events with exact consent and in-window check-in evidence
contribute. D7/D30 measures recorded completed focus, not all app activity.
"""
from datetime import timedelta
from django.db.models import Count, Exists, OuterRef, Q, F, ExpressionWrapper, DateTimeField
from cwic.models import AcademicMembership, AcademicUnit
from .models import (CommunityAmbassadorMembershipM48A as Member,
                     CommunityOutreachEventM48C as Event, GrowthConsentM03,
                     GrowthFocusM03, GrowthCampaignAttributionM03)
from .community_outreach_rules_m48c import CONSENT_DIGEST
from .community_ambassador_rules_m48a import CONSENT_VERSION, CONSENT_SHA256
from .community_outreach_reporting_rules_m48c import summarize_outreach, anonymous_ranking, retention_summary


def outreach_report(actor, university, now, department_code=''):
    if not (actor.is_active and actor.is_staff and actor.is_superuser):
        raise PermissionError('Owner required')
    if not isinstance(department_code,str) or len(department_code)>80:
        raise ValueError('Invalid department code')
    units = AcademicUnit.objects.filter(university=university)
    if department_code:
        units=units.filter(department__code=department_code)
        if not units.exists(): raise ValueError('Unknown department in selected institution')
    # One selected department, or first 100 registered departments. No silent total claim.
    page=list(units.order_by('department__code').values('pk','department__code','department__name')[:101])
    truncated=len(page)>100; page=page[:100]
    unit_ids=[u['pk'] for u in page]
    # Historical event counts are tied to the recorded organiser unit, not a later transfer.
    events=Event.objects.filter(membership__cohort__university=university,
        membership__academic_unit__university=university,membership__academic_unit_id__in=unit_ids,
        scope='department',state='approved',reviewed_by__isnull=False,reviewed_at__lte=F('starts_at'),
        ends_at__lte=now,ends_at__gt=now-timedelta(days=30))
    valid_checkin=Q(attendance__consent_sha256=CONSENT_DIGEST,
        attendance__recorded_at__gte=F('starts_at'),attendance__recorded_at__lt=F('ends_at'))
    grouped={v['membership__academic_unit_id']:v for v in events.values('membership__academic_unit_id').annotate(
        events=Count('pk',distinct=True),checkins=Count('attendance',filter=valid_checkin,distinct=True),
        participants=Count('attendance__user_id',filter=valid_checkin,distinct=True))}
    rows=summarize_outreach([{'department_code':u['department__code'],'department':u['department__name'],
        **{k:grouped.get(u['pk'],{}).get(k,0) for k in ('events','checkins','participants')}} for u in page])
    # Rankings restricted to currently active, verified and matching members.
    bound=AcademicMembership.objects.filter(user_id=OuterRef('user_id'),unit_id=OuterRef('academic_unit_id'),verified=True,
        user__is_active=True,user__email_verified=True,user__is_staff=False)
    members=Member.objects.filter(cohort__university=university,cohort__enabled=True,state='active',
        academic_unit__university=university,consent_version=CONSENT_VERSION,consent_sha256=CONSENT_SHA256).filter(Exists(bound))
    if department_code:members=members.filter(academic_unit_id__in=unit_ids)
    # Match the exact currently eligible membership, exclude campus events for departmental rankings.
    eligible_event=Q(outreach_events__state='approved',outreach_events__reviewed_by__isnull=False,
        outreach_events__reviewed_at__lte=F('outreach_events__starts_at'),outreach_events__ends_at__lte=now,
        outreach_events__ends_at__gt=now-timedelta(days=30))
    if department_code:eligible_event &= Q(outreach_events__scope='department')
    valid_attendance=eligible_event & Q(outreach_events__attendance__consent_sha256=CONSENT_DIGEST,
        outreach_events__attendance__recorded_at__gte=F('outreach_events__starts_at'),
        outreach_events__attendance__recorded_at__lt=F('outreach_events__ends_at'))
    ranked=members.values('pk').annotate(events=Count('outreach_events',filter=eligible_event,distinct=True),
        checkins=Count('outreach_events__attendance',filter=valid_attendance,distinct=True)).order_by('pk')
    leaderboard=anonymous_ranking(({'member':r['pk'],'events':r['events'],'checkins':r['checkins']} for r in ranked.iterator(chunk_size=500)))
    return {'departments':rows,'truncated':truncated,'leaderboard':leaderboard,'department_code':department_code}


def focus_retention(actor, university, now, *, registration_cohort=False):
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')
    # Last 90 days of canonical non-self organic attribution; current verified institution binding.
    current=AcademicMembership.objects.filter(user_id=OuterRef('user_id'),unit__university=university,verified=True,
        user__is_active=True,user__email_verified=True,user__is_staff=False)
    cohort=GrowthCampaignAttributionM03.objects.filter(campaign__unit__university=university,
        campaign__promoter__isnull=False,created_at__gte=now-timedelta(days=90),created_at__lte=now).exclude(user_id=F('campaign__promoter_id')).filter(Exists(current))
    if registration_cohort:
        # Current verified institution, not reconstructed historical affiliation.
        cohort=AcademicMembership.objects.filter(unit__university=university,verified=True,user__is_active=True,
            user__email_verified=True,user__is_staff=False,user__date_joined__gte=now-timedelta(days=90),user__date_joined__lte=now).annotate(created_at=F('user__date_joined'))
    consent=GrowthConsentM03.objects.filter(user_id=OuterRef('user_id'),opted_in=True,consent_changed_at__lte=OuterRef('window_start'))
    result=[]
    for day in (7,30):
        mature=cohort.filter(created_at__lte=now-timedelta(days=day+1)).annotate(
            window_start=ExpressionWrapper(F('created_at')+timedelta(days=day),output_field=DateTimeField()),
            window_end=ExpressionWrapper(F('created_at')+timedelta(days=day+1),output_field=DateTimeField()))
        focus=GrowthFocusM03.objects.filter(user_id=OuterRef('user_id'),state='complete',credited_minutes=25,
            finished_at__gte=OuterRef('window_start'),finished_at__lt=OuterRef('window_end'))
        counts=mature.annotate(consent_observable=Exists(consent),focus_returned=Exists(focus)).aggregate(
            mature=Count('pk'),observable=Count('pk',filter=Q(consent_observable=True)),returned=Count('pk',filter=Q(consent_observable=True,focus_returned=True)))
        result.append({'day':day,**retention_summary(**counts)})
    return result


def settled_renewal_review(actor, university, now, *, registration_cohort=False):
    """Explicit owner review of at most 100 recent attributed paid candidates.

    Use the canonical exact local payment history/reversal evaluator; never call
    a provider, award money, or convert unresolved evidence into a nonrenewal.
    """
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')
    from django.db import transaction
    from django.core.exceptions import ObjectDoesNotExist, ValidationError
    from .models import CampusBusinessSettings, SettledPaymentEvidenceM13, SubscriptionPayment, GoogleOrderM01
    from .settled_evidence_m13 import complete_current_history
    from .financial_core_m14 import _refund_gross
    from .community_outreach_reporting_rules_m48c import renewal_outcome, renewal_summary
    bound=AcademicMembership.objects.filter(user_id=OuterRef('user_id'),unit__university=university,verified=True,
        user__is_active=True,user__email_verified=True,user__is_staff=False)
    cohort=GrowthCampaignAttributionM03.objects.filter(campaign__unit__university=university,
        campaign__promoter__isnull=False,created_at__gte=now-timedelta(days=90),created_at__lte=now).exclude(user_id=F('campaign__promoter_id')).filter(Exists(bound))
    if registration_cohort:
        # Current verified institution, not reconstructed historical affiliation.
        cohort=AcademicMembership.objects.filter(unit__university=university,verified=True,user__is_active=True,
            user__email_verified=True,user__is_staff=False,user__date_joined__gte=now-timedelta(days=90),user__date_joined__lte=now).annotate(created_at=F('user__date_joined'))
    candidates=list(cohort.filter(Q(user_id__in=SubscriptionPayment.objects.filter(verified=True).values('user_id'))|
        Q(user_id__in=GoogleOrderM01.objects.filter(purchase__receipt__sandbox=False).values('purchase__receipt__user_id'))|
        Q(user_id__in=SettledPaymentEvidenceM13.objects.values('user_id'))).order_by('pk').values('user_id','created_at')[:101])
    if len(candidates)>100:return {'available':False,'reason':'More than 100 paid candidates in this reporting window; no partial percentage published.'}
    outcomes=[]
    for row in candidates:
        try:
            with transaction.atomic():
                # Prevent the canonical helper's get_or_create from initializing absent settings.
                if not CampusBusinessSettings.objects.select_for_update().filter(pk=1).exists():raise ValueError('Existing business settings required')
                history=complete_current_history(row['user_id'],allow_refunds=True,reporting_refunds=True)
                refunds={(p['provider'],p['source_id']):_refund_gross(SettledPaymentEvidenceM13.objects.get(
                    provider=p['provider'],source_id=p['source_id'],user_id=row['user_id'])) for p in history}
                if not AcademicMembership.objects.filter(user_id=row['user_id'],unit__university=university,verified=True,user__is_active=True,user__email_verified=True,user__is_staff=False).exists():raise ValueError('Institution scope changed')
                outcome=renewal_outcome(history,refunds,now,row['created_at'])
        except (ValueError,ObjectDoesNotExist,ValidationError,KeyError,PermissionError):outcome='unknown'
        outcomes.append(outcome)
    return {'available':True,**renewal_summary(outcomes)}
