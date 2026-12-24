import json
from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone
from django.db.models import Q
from accounts.models import StudentUser
from cwic.models import AcademicMembership,PublishingGrant,Opportunity,OptionalConsent055n
from cwic.subscription_rules055i import snapshot
from cwic.operations055n import executive
class Command(BaseCommand):
    help='Read-only integrated policy audit. Outputs counts only, no account IDs or secrets.'
    def handle(self,*args,**opts):
        now=timezone.now();complimentary=StudentUser.objects.filter(is_active=True,email_verified=True,complimentary_lifetime=True)
        violations=sum(1 for u in complimentary.iterator(chunk_size=500) if not all(snapshot(u,now)['features'].values()))
        self.stdout.write(json.dumps({'complimentary_policy_violations':violations,'expired_active_grants':PublishingGrant.objects.filter(active=True,expires_at__lte=now).count(),'published_expired_opportunities':Opportunity.objects.filter(published=True,deadline__lte=now).count(),'verified_memberships':AcademicMembership.objects.filter(verified=True).count(),'optional_consent_events':OptionalConsent055n.objects.count(),'strict_trust_enabled':getattr(settings,'CW_TRUST_REQUIRED',False),'strict_subscription_enabled':getattr(settings,'CW_SUBSCRIPTION_STRICT',False),'operational':executive()},sort_keys=True))
