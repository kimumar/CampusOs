from django.conf import settings
from django.db import models
from django.utils import timezone

# Explicit app registration for additive Release 036 models.
from .models036 import JobVerification036, SavedJob036
from .models037 import SourceEvidence037


class JobSource(models.Model):
    name = models.CharField(max_length=120, unique=True)
    base_url = models.URLField(max_length=800)
    access_method = models.CharField(max_length=40, default="official")
    terms_checked_at = models.DateTimeField(null=True, blank=True)
    distribution_permitted = models.BooleanField(default=False)
    enabled = models.BooleanField(default=False)
    last_success = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    def __str__(self):
        return self.name


class CareerCategory(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    academic_families = models.JSONField(default=list, blank=True)

    def __str__(self):
        return self.name


class JobOpportunity(models.Model):
    target_institutions=models.ManyToManyField("cwic.University",blank=True,related_name="targeted_gigs_r174")
    REMOTE, ONSITE, HYBRID = "remote", "onsite", "hybrid"
    ARRANGEMENTS = [(REMOTE, "Remote"), (ONSITE, "On-site"), (HYBRID, "Hybrid")]
    source = models.ForeignKey(JobSource, on_delete=models.PROTECT, related_name="jobs")
    external_job_id = models.CharField(max_length=160)
    title = models.CharField(max_length=240)
    employer = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    arrangement = models.CharField(max_length=12, choices=ARRANGEMENTS)
    state = models.CharField(max_length=64, blank=True)
    city = models.CharField(max_length=120, blank=True)
    nigeria_eligible = models.BooleanField(default=False)  # Legacy explicit evidence field.
    nigeria_eligibility_status = models.CharField(max_length=16, choices=[
        ("confirmed", "Nigeria confirmed"), ("potential", "Nigeria not excluded; confirm with employer"),
        ("excluded", "Nigeria excluded"), ("unknown", "Eligibility not reviewed")
    ], default="unknown", db_index=True)
    paid_confirmed = models.BooleanField(default=False)
    undergraduate_eligible = models.BooleanField(default=False)
    compensation = models.CharField(max_length=160, blank=True)
    application_url = models.URLField(max_length=1200)
    source_evidence = models.TextField(blank=True)
    reported_closed = models.BooleanField(default=False)
    categories = models.ManyToManyField(CareerCategory, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    last_verified = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "external_job_id"], name="gigs_unique_source_job")]
        indexes = [models.Index(fields=["active", "arrangement", "state"], name="gigs_filter_idx"),models.Index(fields=["active","deadline","id"],name="gigs_expiry_r98_idx"),models.Index(fields=["active","last_verified","id"],name="gigs_verified_r98_idx")]

    def __str__(self):
        return f"{self.title} — {self.employer}"


class StudentJobPreference(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_preference")
    residence_state = models.CharField(max_length=64, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class DepartmentCareerMatch(models.Model):
    department_name = models.CharField(max_length=160)
    category = models.ForeignKey(CareerCategory, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["department_name", "category"], name="gigs_department_category")]


class MaintenanceRun(models.Model):
    task = models.CharField(max_length=80)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=24, default="running")
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [models.Index(fields=['task','-id'],name='gigs_task_recent055'),models.Index(fields=['task','started_at'],name='gigs_task_start055'),models.Index(fields=['task','finished_at'],name='gigs_task_finish055')]


class JobCandidate(models.Model):
    """Discovery queue, never visible to students until manually reviewed."""
    source_name = models.CharField(max_length=120)
    source_id = models.CharField(max_length=160)
    employer = models.CharField(max_length=200)
    title = models.CharField(max_length=240)
    location = models.CharField(max_length=160, blank=True)
    description = models.TextField(blank=True)
    application_url = models.URLField(max_length=1200)
    discovered_at = models.DateTimeField(auto_now=True)
    review_status = models.CharField(max_length=24, default="pending")
    class Meta:
        constraints = [models.UniqueConstraint(fields=["source_name", "source_id"], name="gigs_unique_candidate")]
    def __str__(self):
        return f"{self.employer}: {self.title}"


class JobReport055j(models.Model):
    job=models.ForeignKey(JobOpportunity,on_delete=models.PROTECT,related_name='student_reports055j')
    reporter=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='job_reports055j')
    created_at=models.DateTimeField(auto_now_add=True)
    status=models.CharField(max_length=24,default='pending',choices=[('pending','Pending'),('confirmed_closed','Confirmed closed'),('dismissed','Dismissed')])
    reviewed_at=models.DateTimeField(null=True,blank=True)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name='reviewed_job_reports055j')
    class Meta:
        constraints=[models.UniqueConstraint(fields=['job','reporter'],name='gigs055j_report_unique')]
        indexes=[models.Index(fields=['status','created_at'],name='gigs055j_report_queue')]

class JobApplication055k(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    job=models.ForeignKey(JobOpportunity,on_delete=models.PROTECT,related_name='tracked_applications055k')
    status=models.CharField(max_length=20,choices=[('preparing','Preparing'),('applied','Applied'),('interview','Interview'),('offer','Offer'),('closed','Closed')])
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','job'],name='gigs055k_application_unique')]

class LegacyWorkerFenceR98(models.Model):
    scope=models.CharField(max_length=32,primary_key=True)
    generation=models.PositiveBigIntegerField(default=0)
