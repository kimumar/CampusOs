"""Bounded operations, with no external calls or irreversible data deletion."""
from datetime import timedelta
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from .models import Announcement, Circle, CircleSession, DomainEvent, Opportunity, RepresentativeGrant, PublishingGrant, Report, GovernanceRequest, BankStatementLine

@transaction.atomic
def maintenance(now=None):
    now=now or timezone.now()
    # Set-based and idempotent; keep old records for review. No automatic purge.
    from accounts.conversion_analytics_r174 import expire
    return {'expired_internal_analytics':expire(now),'expired_publishing_grants':PublishingGrant.objects.filter(active=True,expires_at__lte=now).update(active=False),
            'expired_grants':RepresentativeGrant.objects.filter(active=True,expires_at__lte=now).update(active=False),
            'expired_opportunities':Opportunity.objects.filter(published=True,deadline__lte=now).update(published=False),
            'closed_sessions':CircleSession.objects.filter(closed=False,ends_at__lte=now).update(closed=True)}

def overview():
    now=timezone.now()
    from .models import OperationRun,OpportunityEvidence,OpportunitySource,TrustedSession
    from .career_visibility056 import visible
    from accounts.models import SubscriptionPayment,ReferralReward
    return {'failed_tasks':OperationRun.objects.filter(failures__gt=0).count(),
            'overdue_unleased_tasks':OperationRun.objects.filter(next_due__lt=now-timedelta(minutes=15)).filter(Q(lease_until__isnull=True)|Q(lease_until__lte=now)).count(),
            'active_trusted_sessions':TrustedSession.objects.filter(revoked_at__isnull=True,expires_at__gt=now,device__revoked_at__isnull=True).count(),
            'approved_opportunity_sources':OpportunitySource.objects.filter(approved=True).count(),
            'opportunities_needing_review':OpportunityEvidence.objects.filter(status='review').count(),
            'verified_payments_missing_intervals':SubscriptionPayment.objects.filter(verified=True).filter(Q(service_starts_at__isnull=True)|Q(service_ends_at__isnull=True)).count(),
            'payouts_missing_dates':ReferralReward.objects.filter(paid_out=True,paid_at__isnull=True).count(),
            'active_announcements':Announcement.objects.filter(withdrawn=False,expires_at__gt=now).count(),
            'active_circles':Circle.objects.filter(active=True).count(),
            'published_opportunities':visible(now).count(),
            'legacy_representative_grant_flags':RepresentativeGrant.objects.filter(active=True,expires_at__gt=now).count(),
            'open_reports':Report.objects.filter(resolved=False).count(),
            'pending_governance_requests':GovernanceRequest.objects.filter(status='pending').count(),
            'unmatched_bank_credits':BankStatementLine.objects.filter(signed_kobo__gt=0,settlement__isnull=True).count(),
            'recorded_events':DomainEvent.objects.count()}
