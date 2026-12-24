"""Server-authoritative access, location and eligibility rules."""
from datetime import timedelta
from django.utils import timezone
from django.db import models
from rest_framework.permissions import BasePermission
from .models import JobOpportunity, JobCandidate

STATES = (
    "Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa", "Benue", "Borno",
    "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti", "Enugu", "Gombe", "Imo",
    "Jigawa", "Kaduna", "Kano", "Katsina", "Kebbi", "Kogi", "Kwara", "Lagos",
    "Nasarawa", "Niger", "Ogun", "Ondo", "Osun", "Oyo", "Plateau", "Rivers",
    "Sokoto", "Taraba", "Yobe", "Zamfara", "FCT",
)


def premium_eligible(user):
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    return fresh_content_state(user,'gigs',paid=True) is not None


class HasGigsPremium(BasePermission):
    message = "An active paid subscription or complimentary pass is required for Campus Gigs."

    def has_permission(self, request, view):
        from accounts.remote_enforcement_rules_r36 import rights_action
        if rights_action(request.path,request.method,getattr(request,'data',None)):
            return bool(request.user.is_authenticated and request.user.is_active and request.user.email_verified)
        return premium_eligible(request.user)


def restrict_publisher_scope(qs, now):
    """Exclude only automatic sources lacking an active publisher grant.

    Positive ID subqueries avoid SQL UNKNOWN for missing JSON keys; ordinary
    partner and ATS evidence without an approval_mode must remain eligible.
    """
    from .models import SourceEvidence037
    from .autonomous_feeds056 import allowed_digests, MODE
    automatic = SourceEvidence037.objects.filter(details__approval_mode=MODE)
    approved = automatic.filter(details__publisher_digest__in=allowed_digests(now))
    return qs.filter(~models.Q(source_id__in=automatic.values('source_id')) |
                     models.Q(source_id__in=approved.values('source_id')))


def publication_catalogue(now, include_experience=False):
    """One verified catalogue for mobile, browser and owner inventory. No legacy bypass."""
    primary=models.Q(paid_confirmed=True) | models.Q(paid_confirmed=False, compensation='Compensation not disclosed', verification036__evidence__compensation_status='undisclosed', verification036__evidence__http_verified=True)
    if include_experience:
        primary |= models.Q(paid_confirmed=False,compensation='Unpaid',arrangement='remote',nigeria_eligibility_status='confirmed',verification036__evidence__compensation_status='unpaid',verification036__evidence__http_verified=True,verification036__observed_at__gte=now-timedelta(days=14),source__distribution_permitted=True,source__terms_checked_at__isnull=False)
    qs = JobOpportunity.objects.filter(
        active=True, undergraduate_eligible=True, reported_closed=False,
        source__enabled=True, source__distribution_permitted=True, source__terms_checked_at__lte=now,
        verification036__evidence__http_verified=True, verification036__observed_at__gte=now-timedelta(days=14),
        verification036__observed_at__lte=now, last_verified__gte=now-timedelta(days=14), last_verified__lte=now,
    ).filter(primary).exclude(source__evidence037__permission_expires__lte=now).exclude(nigeria_eligibility_status="excluded").filter(models.Q(deadline__isnull=True) | models.Q(deadline__gt=now))
    qs=restrict_publisher_scope(qs,now)
    from accounts.employer_publication_r74 import SOURCE, current_publications
    from accounts.models import StudentUser
    from django.conf import settings
    from accounts.group_f_r75 import activation_ready
    if not activation_ready() or not getattr(settings,'CW_GROUP_E_RELEASE_ACCEPTED',False):qs=qs.exclude(source__access_method=SOURCE)
    else:
        # Employer records additionally require the approved employer review path.
        qs=qs.filter(~models.Q(source__access_method=SOURCE)|models.Q(deadline__gt=now,source__distribution_permitted=True,verification036__observed_at__gte=now-timedelta(days=14),verification036__evidence__http_verified=True,verification036__evidence__verification_method='employer_review'))
        from django.db.models.functions import Concat,Cast,Replace
        employer_sources=StudentUser.objects.filter(is_active=True,email_verified=True,is_staff=False,is_superuser=False).annotate(source_label=Concat(models.Value('Verified employer '),Replace(Cast('pk',output_field=models.CharField()),models.Value('-'),models.Value(''))))
        qs=qs.filter(~models.Q(source__access_method=SOURCE)|models.Q(source__name__in=employer_sources.values('source_label')))
        qs=current_publications(qs)
    from .aggregators043a import PROVIDERS
    qs=qs.filter(~models.Q(source__access_method__in=list(PROVIDERS)) | models.Q(last_verified__gte=now-timedelta(days=1),verification036__observed_at__gte=now-timedelta(days=1),verification036__evidence__http_verified=True))
    rejected=JobCandidate.objects.filter(source_name=models.OuterRef("source__name"),source_id=models.OuterRef("external_job_id"),review_status="rejected")
    qs=qs.filter(~models.Exists(rejected))
    remote=models.Q(arrangement="remote") & (models.Q(nigeria_eligibility_status__in=["confirmed","potential"]) | models.Q(nigeria_eligible=True,nigeria_eligibility_status="unknown"))
    return qs.filter(remote | models.Q(arrangement__in=["onsite","hybrid"],state__in=STATES))


def eligible_jobs(state="",include_experience=False,*,user=None):
    qs=publication_catalogue(timezone.now(),include_experience)
    if user is not None:
        from cwic.institution_targeting_r174 import matches_selection
        qs=matches_selection(qs,user)
    if state in STATES:
        return qs.filter(models.Q(arrangement="remote") & (
        models.Q(nigeria_eligibility_status="confirmed") |
        models.Q(nigeria_eligibility_status="potential") |
        models.Q(nigeria_eligible=True, nigeria_eligibility_status="unknown")
    ) | models.Q(arrangement__in=["onsite", "hybrid"], state=state))
    return qs.filter(models.Q(arrangement="remote") & (models.Q(nigeria_eligibility_status__in=["confirmed", "potential"]) | models.Q(nigeria_eligible=True, nigeria_eligibility_status="unknown")))

