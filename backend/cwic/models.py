import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.core.exceptions import ValidationError
from django.utils import timezone

class Department(models.Model):
    code=models.SlugField(max_length=80,unique=True)
    name=models.CharField(max_length=160)
    def __str__(self): return self.name

class University(models.Model):
    code=models.SlugField(max_length=80,unique=True)
    name=models.CharField(max_length=200)
    registry_key=models.CharField(max_length=80,unique=True,null=True,blank=True)
    registry_metadata=models.JSONField(default=dict,blank=True)
    def __str__(self): return self.name

class InstitutionCampusR174(models.Model):
    """Optional reviewed campus records; no fabricated seed campuses."""
    institution=models.ForeignKey(University,on_delete=models.PROTECT,related_name='reviewed_campuses_r174')
    code=models.SlugField(max_length=80)
    name=models.CharField(max_length=200)
    location=models.CharField(max_length=200,blank=True)
    source=models.URLField(max_length=1000)
    reviewed_on=models.DateField()
    class Meta:
        constraints=[models.UniqueConstraint(fields=['institution','code'],name='cwic_r174_campus_code')]

class AcademicUnit(models.Model):
    university=models.ForeignKey(University,on_delete=models.PROTECT)
    department=models.ForeignKey(Department,on_delete=models.PROTECT)
    faculty=models.CharField(max_length=120)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['university','department'],name='cwic_unit_unique')]
    def __str__(self): return f'{self.university} / {self.department}'

class AcademicMembership(models.Model):
    # Separate verified authorization binding; existing StudentProfile remains the personal profile.
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    unit=models.ForeignKey(AcademicUnit,on_delete=models.PROTECT)
    level=models.CharField(max_length=40)
    verified=models.BooleanField(default=False)
    updated_at=models.DateTimeField(auto_now=True)

class DepartmentCompatibility(models.Model):
    first=models.ForeignKey(Department,on_delete=models.CASCADE,related_name='+')
    second=models.ForeignKey(Department,on_delete=models.CASCADE,related_name='+')
    approved=models.BooleanField(default=False)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['first','second'],name='cwic_compatible_unique'),models.CheckConstraint(condition=Q(first__lt=models.F('second')),name='cwic_compatible_order')]
    def clean(self):
        if self.first_id and self.second_id and self.first_id>=self.second_id: raise ValidationError('Select distinct departments in ascending ID order.')

class RepresentativeGrant(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    unit=models.ForeignKey(AcademicUnit,on_delete=models.PROTECT)
    level=models.CharField(max_length=40)
    expires_at=models.DateTimeField()
    active=models.BooleanField(default=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','unit','level'],name='cwic_grant_unique')]
        indexes=[models.Index(fields=['active','expires_at','id'],name='cwic_rep_exp_r98')]

class Announcement(models.Model):
    faculty=models.CharField(max_length=120,blank=True)
    course=models.ForeignKey("AcademicCourse",null=True,blank=True,on_delete=models.PROTECT)
    university=models.ForeignKey(University,on_delete=models.PROTECT)
    unit=models.ForeignKey(AcademicUnit,null=True,blank=True,on_delete=models.PROTECT)
    level=models.CharField(max_length=40,blank=True)
    publisher=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    title=models.CharField(max_length=160)
    body=models.TextField(max_length=4000)
    created_at=models.DateTimeField(auto_now_add=True)
    expires_at=models.DateTimeField()
    withdrawn=models.BooleanField(default=False)
    class Meta:
        indexes=[models.Index(fields=['university','withdrawn','-id'],name='cwic_notice_feed')]
    def clean(self):
        if self.unit_id and self.unit.university_id!=self.university_id: raise ValidationError('University mismatch.')
        if self.level and not self.unit_id: raise ValidationError('Level requires a department.')
        if self.course_id and (self.course.unit.university_id!=self.university_id or self.unit_id or self.faculty or self.level):raise ValidationError('Invalid course scope')
        if self.faculty and (self.unit_id or self.level or self.course_id):raise ValidationError('Invalid faculty scope')

class Circle(models.Model):
    private=models.BooleanField(default=False)
    department=models.ForeignKey(Department,on_delete=models.PROTECT)
    university=models.ForeignKey(University,null=True,blank=True,on_delete=models.PROTECT)
    creator=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    title=models.CharField(max_length=120)
    active=models.BooleanField(default=True)
    created_at=models.DateTimeField(auto_now_add=True)

class CircleMembership(models.Model):
    circle=models.ForeignKey(Circle,on_delete=models.CASCADE)
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['circle','user'],name='cwic_circle_member_unique')]

class Opportunity(models.Model):
    target_institutions=models.ManyToManyField(University,blank=True,related_name="targeted_opportunities_r174")
    title=models.CharField(max_length=200)
    source_url=models.URLField(max_length=1000,unique=True)
    evidence=models.TextField(max_length=4000)
    deadline=models.DateTimeField(null=True,blank=True)
    verified_at=models.DateTimeField(null=True,blank=True)
    published=models.BooleanField(default=False)
    owner_blocked_r137=models.BooleanField(default=False)
    category=models.CharField(max_length=40)
    class Meta:
        indexes=[models.Index(fields=['published','deadline','id'],name='cwic_opp_exp_r98')]

class WorkLifeTool(models.Model):
    tool_id=models.SlugField(max_length=80,unique=True)
    name=models.CharField(max_length=120)
    url=models.URLField(max_length=2048)
    category=models.CharField(max_length=80)
    active=models.BooleanField(default=True)
    def clean(self):
        from .policy import safe_worklife_url
        if not safe_worklife_url(self.url): raise ValidationError('Only approved WorkLife canonical HTTPS links.')

class JournalEntry(models.Model):
    reference=models.CharField(max_length=160,unique=True)
    occurred_at=models.DateTimeField()
    description=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes=[models.Index(fields=["occurred_at","id"],name="cw_journal_time_r114")]

class JournalLine(models.Model):
    entry=models.ForeignKey(JournalEntry,on_delete=models.PROTECT,related_name='lines')
    account=models.CharField(max_length=80)
    debit_kobo=models.PositiveBigIntegerField(default=0)
    credit_kobo=models.PositiveBigIntegerField(default=0)
    class Meta:
        constraints=[models.CheckConstraint(condition=(Q(debit_kobo__gt=0,credit_kobo=0)|Q(credit_kobo__gt=0,debit_kobo=0)),name='cwic_journal_one_side')]
        indexes=[models.Index(fields=['account','entry'],name='cw_jline_acct_entry_r114')]

class DomainEvent(models.Model):
    key=models.CharField(max_length=160,unique=True)
    kind=models.CharField(max_length=100)
    version=models.PositiveSmallIntegerField(default=1)
    payload=models.JSONField(default=dict)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes=[models.Index(fields=['kind','id'],name='cwic_event_kind_id'),models.Index(fields=['kind','created_at'],name='cwic_event_kind_time')]

class CirclePost(models.Model):
    circle=models.ForeignKey(Circle,on_delete=models.CASCADE)
    author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    body=models.TextField(max_length=2000)
    created_at=models.DateTimeField(auto_now_add=True)
    withdrawn=models.BooleanField(default=False)
    class Meta:
        indexes=[models.Index(fields=['circle','withdrawn','-id'],name='cwic_circle_posts')]

class CircleSession(models.Model):
    circle=models.ForeignKey(Circle,on_delete=models.CASCADE)
    creator=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    title=models.CharField(max_length=120)
    starts_at=models.DateTimeField()
    ends_at=models.DateTimeField()
    closed=models.BooleanField(default=False)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(ends_at__gt=models.F('starts_at')),name='cwic_session_interval')]
        indexes=[models.Index(fields=['circle','ends_at'],name='cwic_session_end'),models.Index(fields=['closed','ends_at','id'],name='cwic_sess_exp_r98')]

class CircleCompletion(models.Model):
    session=models.ForeignKey(CircleSession,on_delete=models.CASCADE)
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    recorded_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['session','user'],name='cwic_completion_once')]

class Report(models.Model):
    reporter=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    post=models.ForeignKey(CirclePost,null=True,blank=True,on_delete=models.PROTECT)
    announcement=models.ForeignKey(Announcement,null=True,blank=True,on_delete=models.PROTECT)
    reason=models.CharField(max_length=400)
    created_at=models.DateTimeField(auto_now_add=True)
    resolved=models.BooleanField(default=False)
    class Meta:
        constraints=[models.CheckConstraint(condition=(Q(post__isnull=False,announcement__isnull=True)|Q(post__isnull=True,announcement__isnull=False)),name='cwic_report_one_target'),models.UniqueConstraint(fields=['reporter','post'],condition=Q(post__isnull=False),name='cwic_report_post_once'),models.UniqueConstraint(fields=['reporter','announcement'],condition=Q(announcement__isnull=False),name='cwic_report_notice_once')]

class UserBlock(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='+')
    blocked=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='+')
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','blocked'],name='cwic_user_block_once'),models.CheckConstraint(condition=~Q(user=models.F('blocked')),name='cwic_no_self_block')]

class PolicyDocument(models.Model):
    key=models.SlugField(max_length=80)
    version=models.PositiveIntegerField()
    title=models.CharField(max_length=180)
    body=models.TextField(max_length=40000)
    published_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['key','version'],name='cwic_policy_version')]

class PolicyAcceptance(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    document=models.ForeignKey(PolicyDocument,on_delete=models.PROTECT)
    accepted_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','document'],name='cwic_policy_accept_once')]

class TrustedDevice(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    key_id=models.CharField(max_length=64)
    public_key=models.CharField(max_length=100)
    label=models.CharField(max_length=80,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    revoked_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','key_id'],name='cwic_device_unique')]
        indexes=[models.Index(fields=['user','revoked_at'],name='cwic_device_active')]

class TrustedSession(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    device=models.ForeignKey(TrustedDevice,on_delete=models.CASCADE)
    refresh_digest=models.CharField(max_length=64)
    password_marker=models.CharField(max_length=64)
    # One bounded recovery record for the immediately preceding device-proven rotation.
    rotation_previous_digest=models.CharField(max_length=64,blank=True,default="")
    rotation_operation_digest=models.CharField(max_length=64,blank=True,default="")
    rotation_encrypted_refresh=models.TextField(blank=True,default="")
    created_at=models.DateTimeField(auto_now_add=True)
    expires_at=models.DateTimeField()
    revoked_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user'],condition=Q(revoked_at__isnull=True),name='cwic_one_online_session')]

class TrustChallenge(models.Model):
    nonce=models.CharField(max_length=43,unique=True)
    key_id=models.CharField(max_length=64)
    purpose=models.CharField(max_length=12)
    expires_at=models.DateTimeField(db_index=True)
    used_at=models.DateTimeField(null=True,blank=True)

class ExternalIdentity(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    provider=models.CharField(max_length=12)
    subject=models.CharField(max_length=255)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['provider','subject'],name='cwic_identity_subject'),models.UniqueConstraint(fields=['provider','user'],name='cwic_identity_user')]

class AcademicCourse(models.Model):
    unit=models.ForeignKey(AcademicUnit,on_delete=models.PROTECT)
    code=models.CharField(max_length=40)
    title=models.CharField(max_length=160)
    session=models.CharField(max_length=40)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['unit','code','session'],name='cwic_course_unique')]
    def __str__(self):return f'{self.code} ({self.session})'

class CourseEnrollment(models.Model):
    member=models.ForeignKey(AcademicMembership,on_delete=models.CASCADE)
    course=models.ForeignKey(AcademicCourse,on_delete=models.PROTECT)
    active=models.BooleanField(default=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['member','course'],name='cwic_enroll_unique')]
    def clean(self):
        if self.member_id and self.course_id and self.member.unit.university_id!=self.course.unit.university_id:raise ValidationError('Cross-university course enrollment denied')

class PublishingGrant(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    university=models.ForeignKey(University,on_delete=models.PROTECT)
    kind=models.CharField(max_length=12,choices=[(x,x.title()) for x in ('university','faculty','department','class','course')])
    faculty=models.CharField(max_length=120,blank=True)
    unit=models.ForeignKey(AcademicUnit,null=True,blank=True,on_delete=models.PROTECT)
    level=models.CharField(max_length=40,blank=True)
    course=models.ForeignKey(AcademicCourse,null=True,blank=True,on_delete=models.PROTECT)
    expires_at=models.DateTimeField()
    active=models.BooleanField(default=True)
    class Meta:
        indexes=[models.Index(fields=['active','expires_at','id'],name='cwic_pub_exp_r98')]
    def clean(self):
        from .academic_scope052 import grant_scope
        try:grant_scope(self)
        except ValueError as e:raise ValidationError(str(e)) from e

class CircleInvitation(models.Model):
    circle=models.ForeignKey(Circle,on_delete=models.CASCADE)
    digest=models.CharField(max_length=64,unique=True)
    invited=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    expires_at=models.DateTimeField()
    used_at=models.DateTimeField(null=True,blank=True)

class OpportunityApplication(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    opportunity=models.ForeignKey(Opportunity,on_delete=models.PROTECT)
    status=models.CharField(max_length=20,default='saved',choices=[(s,s.title()) for s in ('saved','preparing','applied','accepted','rejected','withdrawn')])
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','opportunity'],name='cwic_opp_application_unique')]

class OperationRun(models.Model):
    task=models.CharField(max_length=60,unique=True)
    last_success=models.DateTimeField(null=True,blank=True)
    next_due=models.DateTimeField(db_index=True)
    lease_until=models.DateTimeField(null=True,blank=True)
    lease_id=models.CharField(max_length=64,blank=True)
    # Monotonic database fencing. A stale process cannot complete a newer claim.
    lease_fencing_token=models.PositiveBigIntegerField(default=0)
    lease_host=models.CharField(max_length=64,blank=True)
    lease_host_fencing_token=models.PositiveBigIntegerField(default=0)
    failures=models.PositiveSmallIntegerField(default=0)
    last_error=models.CharField(max_length=100,blank=True)
    summary=models.JSONField(default=dict)

class BankSettlement(models.Model):
    """Owner-confirmed provider settlement matched to independently verified payments."""
    reference=models.CharField(max_length=120,unique=True)
    bank_reference=models.CharField(max_length=120,unique=True,null=True,blank=True)
    settled_at=models.DateTimeField()
    gross_kobo=models.PositiveBigIntegerField()
    fee_kobo=models.PositiveBigIntegerField()
    net_kobo=models.PositiveBigIntegerField()
    deduction_kobo=models.PositiveBigIntegerField(default=0)
    evidence_sha256=models.CharField(max_length=64)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    commercial_batch_movement=models.OneToOneField('BankMovement055m',null=True,blank=True,on_delete=models.PROTECT,related_name='subscription_batch_r72')
    provider_clearing_batch=models.OneToOneField('DomainEvent',null=True,blank=True,on_delete=models.PROTECT,related_name='subscription_zero_clearing_r78')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(gross_kobo=models.F('fee_kobo')+models.F('net_kobo')+models.F('deduction_kobo'),gross_kobo__gt=0),name='cwic_bank_settlement_balanced'),models.CheckConstraint(condition=(Q(provider_clearing_batch__isnull=True,bank_reference__isnull=False)|Q(provider_clearing_batch__isnull=False,bank_reference__isnull=True,commercial_batch_movement__isnull=True)),name='cwic_settlement_source_xor_r78')]

class BankSettlementPayment(models.Model):
    settlement=models.ForeignKey(BankSettlement,on_delete=models.PROTECT,related_name='payments')
    payment=models.OneToOneField('accounts.SubscriptionPayment',on_delete=models.PROTECT)

class ExpenseEvidence(models.Model):
    reference=models.CharField(max_length=120,unique=True)
    supplier=models.CharField(max_length=160)
    account=models.CharField(max_length=80)
    amount_kobo=models.PositiveBigIntegerField()
    paid_at=models.DateTimeField()
    evidence_sha256=models.CharField(max_length=64)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)

class OpportunitySource(models.Model):
    """Manual or bounded automatic publisher-policy approval before ingestion."""
    name=models.CharField(max_length=160)
    feed_url=models.URLField(max_length=1000,unique=True)
    allowed_hosts=models.JSONField(default=list)
    feed_format=models.CharField(max_length=8,choices=[('feed','RSS/Atom'),('json','Canonical JSON'),('hub','Approved HTML hub')],default='feed')
    lead_origin=models.URLField(max_length=1000,blank=True)
    auto_managed=models.BooleanField(default=False)
    owner_blocked=models.BooleanField(default=False)
    permission_digest=models.CharField(max_length=64,blank=True)
    permission_expires=models.DateTimeField(null=True,blank=True)
    qualification_due=models.DateTimeField(null=True,blank=True,db_index=True)
    qualification_score=models.PositiveSmallIntegerField(default=0)
    qualification_reason=models.CharField(max_length=160,blank=True)
    approved=models.BooleanField(default=False)
    refresh_hours=models.PositiveSmallIntegerField(default=24)
    next_due=models.DateTimeField(db_index=True)
    last_success=models.DateTimeField(null=True,blank=True)
    failures=models.PositiveSmallIntegerField(default=0)
    last_error=models.CharField(max_length=100,blank=True)
    discovered=models.PositiveIntegerField(default=0)
    def clean(self):
        from .source_fetch051 import validate_url
        if not isinstance(self.allowed_hosts,list) or not 1<=len(self.allowed_hosts)<=20 or not all(isinstance(h,str) and h and h==h.lower() for h in self.allowed_hosts) or not 6<=self.refresh_hours<=168:raise ValidationError('Invalid allowed hosts or refresh interval')
        try:validate_url(self.feed_url,set(self.allowed_hosts))
        except (ValueError,TypeError) as e:raise ValidationError('Invalid source feed URL') from e

class FinanceAttachment(models.Model):
    sha256=models.CharField(max_length=64,unique=True)
    content=models.BinaryField(editable=False)
    content_type=models.CharField(max_length=32)
    size=models.PositiveIntegerField()
    uploaded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(size__gt=0,size__lte=1048576),name='cwic_finance_attachment_bound')]


class RequestReplay(models.Model):
    session=models.ForeignKey(TrustedSession,on_delete=models.CASCADE)
    nonce=models.CharField(max_length=22)
    expires_at=models.DateTimeField(db_index=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['session','nonce'],name='cwic_request_nonce_once')]

class OpportunityEvidence(models.Model):
    opportunity=models.OneToOneField(Opportunity,on_delete=models.CASCADE,related_name='assessment')
    source=models.ForeignKey(OpportunitySource,on_delete=models.PROTECT)
    checked_at=models.DateTimeField()
    next_due=models.DateTimeField(db_index=True)
    content_sha256=models.CharField(max_length=64,blank=True)
    status=models.CharField(max_length=20,default='review')
    reason=models.CharField(max_length=160,blank=True)
    eligibility_excerpt=models.CharField(max_length=400,blank=True)
    deadline_excerpt=models.CharField(max_length=200,blank=True)
    funding_status=models.CharField(max_length=20,default='unknown')
    funding_excerpt=models.CharField(max_length=400,blank=True)
    auto_published=models.BooleanField(default=False)
    verified_permission_digest=models.CharField(max_length=64,blank=True,default='')
    failures=models.PositiveSmallIntegerField(default=0)

class FinanceClose(models.Model):
    # Single monotonic closed-through boundary serializes all journal posting.
    id=models.PositiveSmallIntegerField(primary_key=True,default=1,editable=False)
    closed_before=models.DateTimeField(null=True,blank=True)
    updated_at=models.DateTimeField(auto_now=True)

class FinanceCloseHistory(models.Model):
    closed_before=models.DateTimeField(unique=True)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    evidence_sha256=models.CharField(max_length=64)
    created_at=models.DateTimeField(auto_now_add=True)

class BankStatementLine(models.Model):
    fingerprint=models.CharField(max_length=64,unique=True)
    bank_reference=models.CharField(max_length=120)
    occurred_at=models.DateTimeField()
    signed_kobo=models.BigIntegerField()
    imported_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    imported_at=models.DateTimeField(auto_now_add=True)
    settlement=models.OneToOneField(BankSettlement,null=True,blank=True,on_delete=models.PROTECT)
    class Meta:
        indexes=[models.Index(fields=['bank_reference','signed_kobo'],name='cwic_stmt_match')]

class PushEndpoint(models.Model):
    session=models.OneToOneField(TrustedSession,on_delete=models.CASCADE)
    token=models.CharField(max_length=1024,unique=True)
    active=models.BooleanField(default=True)
    updated_at=models.DateTimeField(auto_now=True)
    last_sent_at=models.DateTimeField(null=True,blank=True)

class PushCursor(models.Model):
    id=models.PositiveSmallIntegerField(primary_key=True,default=1,editable=False)
    event_id=models.PositiveBigIntegerField(default=0)
    endpoint_id=models.PositiveBigIntegerField(default=0)

class FeatureSwitch(models.Model):
    feature=models.CharField(max_length=40)
    university=models.ForeignKey(University,null=True,blank=True,on_delete=models.PROTECT)
    enabled=models.BooleanField(default=True)
    updated_at=models.DateTimeField(auto_now=True)
    changed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['feature'],condition=Q(university__isnull=True),name='cwic_feature_global_once'),models.UniqueConstraint(fields=['feature','university'],condition=Q(university__isnull=False),name='cwic_feature_scope_once')]

class GovernanceRequest(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    appeal_of=models.ForeignKey('self',null=True,blank=True,on_delete=models.PROTECT,related_name='linked_appeals')
    kind=models.CharField(max_length=30)
    detail=models.CharField(max_length=1500)
    status=models.CharField(max_length=20,default='pending')
    created_at=models.DateTimeField(auto_now_add=True)
    resolved_at=models.DateTimeField(null=True,blank=True)
    resolved_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    resolution=models.CharField(max_length=1000,blank=True)
    class Meta:
        indexes=[models.Index(fields=['status','created_at'],name='cwic_governance_queue')]


class CircleObjective(models.Model):
    circle=models.ForeignKey(Circle,on_delete=models.CASCADE)
    title=models.CharField(max_length=160)
    completed=models.BooleanField(default=False)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['circle','title'],name='cwic_circle_objective_once')]


class NotificationPreference(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    categories=models.JSONField(default=list)
    remote_enabled=models.BooleanField(default=True)
    quiet_start_utc=models.PositiveSmallIntegerField(null=True,blank=True)
    quiet_end_utc=models.PositiveSmallIntegerField(null=True,blank=True)
    updated_at=models.DateTimeField(auto_now=True)

class OpportunityCriteria(models.Model):
    opportunity=models.OneToOneField(Opportunity,on_delete=models.CASCADE,related_name='criteria')
    departments=models.ManyToManyField(Department,blank=True)
    levels=models.JSONField(default=list,blank=True)
    minimum_cgpa=models.DecimalField(max_digits=4,decimal_places=2,null=True,blank=True)
    cgpa_scale=models.DecimalField(max_digits=4,decimal_places=2,null=True,blank=True)
    evidence_excerpt=models.CharField(max_length=1000)
    verified_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    verified_at=models.DateTimeField(auto_now=True)
    def clean(self):
        from .eligibility_rules055 import validate_criteria
        try:validate_criteria(self.levels,self.minimum_cgpa,self.cgpa_scale,self.evidence_excerpt)
        except ValueError as exc:raise ValidationError(str(exc)) from exc

class CirclePersonalProgress(models.Model):
    objective=models.ForeignKey(CircleObjective,on_delete=models.CASCADE)
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    completed=models.BooleanField(default=False)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['objective','user'],name='cwic_personal_objective_once')]

class PayoutBankMatch(models.Model):
    statement=models.OneToOneField(BankStatementLine,on_delete=models.PROTECT)
    reference=models.CharField(max_length=120,unique=True)
    evidence_sha256=models.CharField(max_length=64)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    recorded_at=models.DateTimeField(auto_now_add=True)

class PayoutBankReward(models.Model):
    match=models.ForeignKey(PayoutBankMatch,on_delete=models.PROTECT,related_name='rewards')
    reward=models.OneToOneField('accounts.ReferralReward',on_delete=models.PROTECT)

class FinancialReportGrant(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    granted_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    starts_at=models.DateTimeField()
    expires_at=models.DateTimeField()
    period_start=models.DateTimeField()
    period_end=models.DateTimeField()
    active=models.BooleanField(default=True)
    def clean(self):
        from django.utils import timezone
        from datetime import timedelta
        if not all((self.starts_at,self.expires_at,self.period_start,self.period_end)) or any(timezone.is_naive(x) for x in (self.starts_at,self.expires_at,self.period_start,self.period_end)):
            raise ValidationError('Timezone-aware access and accounting periods required')
        if not self.starts_at<self.expires_at<=self.starts_at+timedelta(days=30) or not self.period_start<self.period_end<=timezone.now() or self.period_end-self.period_start>timedelta(days=366):
            raise ValidationError('Maximum 30-day grant and 366-day historical accounting period')
        if not self.user_id or not self.user.is_active or not self.user.email_verified or self.user.is_superuser:
            raise ValidationError('Grant only to an active verified non-owner account')

class MembershipTransition(models.Model):
    membership=models.ForeignKey(AcademicMembership,on_delete=models.PROTECT)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    previous_scope=models.JSONField(default=dict)
    new_scope=models.JSONField(default=dict)
    reason=models.CharField(max_length=500)
    created_at=models.DateTimeField(auto_now_add=True)


class InstitutionalNoticeSource(models.Model):
    university=models.ForeignKey(University,on_delete=models.PROTECT)
    name=models.CharField(max_length=160)
    feed_url=models.URLField(max_length=1000,unique=True)
    allowed_hosts=models.JSONField(default=list)
    permission_note=models.CharField(max_length=500)
    approved=models.BooleanField(default=False)
    next_due=models.DateTimeField(default=timezone.now,db_index=True)
    refresh_hours=models.PositiveSmallIntegerField(default=24)
    last_success=models.DateTimeField(null=True,blank=True)
    failures=models.PositiveSmallIntegerField(default=0)
    last_error=models.CharField(max_length=100,blank=True)
    def clean(self):
        from .source_fetch051 import validate_url
        if not isinstance(self.allowed_hosts,list) or not 1<=len(self.allowed_hosts)<=20 or any(not isinstance(h,str) or not h or h!=h.lower() for h in self.allowed_hosts) or not 6<=self.refresh_hours<=168 or not self.permission_note.strip():raise ValidationError('Reviewed host, permission evidence and refresh interval required')
        try:validate_url(self.feed_url,set(self.allowed_hosts))
        except (TypeError,ValueError) as exc:raise ValidationError('Invalid feed URL') from exc
    def __str__(self):return self.name

class InstitutionalNoticeCandidate(models.Model):
    source=models.ForeignKey(InstitutionalNoticeSource,on_delete=models.PROTECT)
    source_url=models.URLField(max_length=1000)
    title=models.CharField(max_length=160)
    body=models.TextField(max_length=3900)
    content_sha256=models.CharField(max_length=64)
    fetched_at=models.DateTimeField()
    status=models.CharField(max_length=20,default='review')
    announcement=models.ForeignKey(Announcement,null=True,blank=True,on_delete=models.PROTECT)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['source','source_url'],name='cwic_institution_notice_once')]
        indexes=[models.Index(fields=['status','fetched_at'],name='cwic_institution_review')]


class TrustIntegrity(models.Model):
    session=models.OneToOneField(TrustedSession,on_delete=models.CASCADE)
    provider=models.CharField(max_length=12)
    expires_at=models.DateTimeField(db_index=True)
    checked_at=models.DateTimeField(auto_now=True)
    evidence=models.JSONField(default=dict)

class AppleAttestedKey(models.Model):
    device=models.OneToOneField(TrustedDevice,on_delete=models.CASCADE)
    key_id=models.CharField(max_length=100,unique=True)
    public_key=models.TextField()
    counter=models.PositiveBigIntegerField(default=0)
    created_at=models.DateTimeField(auto_now_add=True)

class DeviceRecovery(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    key_id=models.CharField(max_length=64)
    digest=models.CharField(max_length=64)
    password_marker=models.CharField(max_length=64)
    expires_at=models.DateTimeField()
    issued_at=models.DateTimeField()
    attempts=models.PositiveSmallIntegerField(default=0)

class OwnerMFA(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    encrypted_secret=models.TextField()
    recovery_hashes=models.JSONField(default=list)
    last_step=models.BigIntegerField(default=-1)
    failures=models.PositiveSmallIntegerField(default=0)
    locked_until=models.DateTimeField(null=True,blank=True)
    generation=models.UUIDField(default=uuid.uuid4,editable=False)
    created_at=models.DateTimeField(auto_now_add=True)


class TrustAccountState(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    entitlement_version=models.PositiveBigIntegerField(default=1)

class OwnerMFABootstrap(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    digest=models.CharField(max_length=64)
    expires_at=models.DateTimeField()
    attempts=models.PositiveSmallIntegerField(default=0)
    created_at=models.DateTimeField(auto_now=True)


class AndroidKeyAttestation(models.Model):
    key_id=models.CharField(max_length=64,unique=True)
    level=models.CharField(max_length=12)
    serials=models.JSONField(default=list)
    expires_at=models.DateTimeField(db_index=True)
    checked_at=models.DateTimeField(auto_now=True)
    enrollment_nonce=models.CharField(max_length=43,blank=True)
    policy_digest=models.CharField(max_length=64,blank=True)


class TrialIdentity(models.Model):
    digest=models.CharField(max_length=64,unique=True)
    first_account=models.UUIDField()
    created_at=models.DateTimeField(auto_now_add=True)


class BrowserIdentityFlow(models.Model):
    nonce=models.CharField(max_length=43,unique=True)
    state=models.CharField(max_length=43,unique=True)
    provider=models.CharField(max_length=12)
    key_id=models.CharField(max_length=64)
    poll_digest=models.CharField(max_length=64)
    verifier=models.CharField(max_length=100,blank=True)
    encrypted_token=models.TextField(blank=True)
    status=models.CharField(max_length=12,default='pending')
    expires_at=models.DateTimeField(db_index=True)


class AppleRiskReceipt(models.Model):
    key=models.OneToOneField(AppleAttestedKey,on_delete=models.CASCADE)
    encrypted_receipt=models.TextField()
    created_at=models.DateTimeField()
    expires_at=models.DateTimeField(db_index=True)
    next_due=models.DateTimeField(db_index=True)
    metric=models.PositiveIntegerField(null=True,blank=True)
    failures=models.PositiveSmallIntegerField(default=0)
    last_error=models.CharField(max_length=60,blank=True)


class SecurityIncident(models.Model):
    account_id=models.UUIDField()
    day=models.DateField()
    first_event_id=models.PositiveBigIntegerField()
    last_event_id=models.PositiveBigIntegerField(default=0)
    last_seen=models.DateTimeField(null=True)
    score=models.PositiveSmallIntegerField(default=0)
    signal_count=models.PositiveBigIntegerField(default=0)
    status=models.CharField(max_length=12,default='open')
    class Meta:
        constraints=[models.UniqueConstraint(fields=['account_id','day'],name='cwic_security_incident_day')]
        indexes=[models.Index(fields=['-last_seen'],name='cwic_incident_recent')]

class SecurityIncidentCursor(models.Model):
    name=models.CharField(max_length=32,unique=True)
    last_event_id=models.PositiveBigIntegerField(default=0)


class TrialKeyContinuity(models.Model):
    name=models.CharField(max_length=32,unique=True)
    fingerprints=models.JSONField(default=list)
    retired_fingerprints=models.JSONField(default=list)


class TrialRetirementProof(models.Model):
    digest=models.CharField(max_length=64,primary_key=True)
    successor=models.CharField(max_length=64)


class DeviceKeyLifecycle(models.Model):
    key_id=models.CharField(max_length=64,primary_key=True)
    retired_at=models.DateTimeField(null=True,blank=True)


class SecurityIncidentSignal(models.Model):
    event=models.OneToOneField(DomainEvent,on_delete=models.CASCADE)

class PaymentReversal055k(models.Model):
    """Immutable owner-reviewed confirmed refund or lost dispute, not an instruction to refund."""
    reference=models.CharField(max_length=120,unique=True)
    payment=models.ForeignKey('accounts.SubscriptionPayment',on_delete=models.PROTECT,related_name='reversals055k')
    kind=models.CharField(max_length=16,choices=[('refund','Refund'),('chargeback','Lost chargeback')])
    amount_kobo=models.PositiveBigIntegerField()
    revenue_kobo=models.PositiveBigIntegerField()
    deferred_kobo=models.PositiveBigIntegerField()
    commission_kobo=models.PositiveBigIntegerField(default=0)
    commission_paid=models.BooleanField(default=False)
    clearing=models.CharField(max_length=24,default='provider_clearing')
    evidence_sha256=models.CharField(max_length=64)
    occurred_at=models.DateTimeField()
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    recorded_at=models.DateTimeField(auto_now_add=True)
    entitlement_result=models.CharField(max_length=40,blank=True)

class FinancialAdjustment055k(models.Model):
    reference=models.CharField(max_length=120,unique=True)
    reason=models.CharField(max_length=240)
    evidence_sha256=models.CharField(max_length=64)
    journal=models.OneToOneField(JournalEntry,on_delete=models.PROTECT)
    recorded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    recorded_at=models.DateTimeField(auto_now_add=True)


class ProviderCase055l(models.Model):
    kind=models.CharField(max_length=16)
    provider_id=models.CharField(max_length=40)
    event=models.CharField(max_length=40)
    event_digest=models.CharField(max_length=64)
    status=models.CharField(max_length=24,default='queued')
    snapshot=models.JSONField(default=dict,blank=True)
    next_due=models.DateTimeField(db_index=True)
    attempts=models.PositiveSmallIntegerField(default=0)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['kind','provider_id'],name='cwic_provider_case055l_unique')]

class BankDebitReview055l(models.Model):
    statement=models.OneToOneField(BankStatementLine,on_delete=models.PROTECT)
    expense=models.OneToOneField(ExpenseEvidence,null=True,blank=True,on_delete=models.PROTECT)
    reversal=models.OneToOneField(PaymentReversal055k,null=True,blank=True,on_delete=models.PROTECT)
    evidence_sha256=models.CharField(max_length=64)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(expense__isnull=False,reversal__isnull=True)|Q(expense__isnull=True,reversal__isnull=False),name='cwic_bank_debit055l_one_source')]

class BankBalanceProof055m(models.Model):
    """Owner-attested balances from the external statement; one consolidated NGN bank scope."""
    period_start=models.DateTimeField()
    period_end=models.DateTimeField(unique=True)
    opening_kobo=models.BigIntegerField()
    closing_kobo=models.BigIntegerField()
    movement_kobo=models.BigIntegerField()
    statement_digest=models.CharField(max_length=64)
    evidence_sha256=models.CharField(max_length=64)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(period_start__lt=models.F('period_end')),name='cwic_bankproof055m_period')]

class BankMovement055m(models.Model):
    statement=models.OneToOneField(BankStatementLine,on_delete=models.PROTECT)
    journal=models.OneToOneField(JournalEntry,on_delete=models.PROTECT)
    kind=models.CharField(max_length=32)
    partner=models.ForeignKey('accounts.ReferralPartner',null=True,blank=True,on_delete=models.PROTECT)
    evidence_sha256=models.CharField(max_length=64)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)

class ExpenseFX055m(models.Model):
    expense=models.OneToOneField(ExpenseEvidence,on_delete=models.PROTECT)
    currency=models.CharField(max_length=3)
    original_amount=models.CharField(max_length=24)
    rate_ngn=models.CharField(max_length=24)
    evidence_sha256=models.CharField(max_length=64)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)

class PayoutApproval055m(models.Model):
    reference=models.CharField(max_length=80,unique=True)
    partner=models.ForeignKey('accounts.ReferralPartner',on_delete=models.PROTECT)
    items=models.JSONField(default=list)
    amount_kobo=models.PositiveBigIntegerField()
    recipient_code=models.CharField(max_length=84,blank=True)
    state=models.CharField(max_length=24,default='approved')
    provider_snapshot=models.JSONField(default=dict,blank=True)
    evidence_sha256=models.CharField(max_length=64)
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    bank_match=models.OneToOneField(PayoutBankMatch,null=True,blank=True,on_delete=models.PROTECT)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['partner'],condition=Q(state__in=['approved','provider_verified']),name='cwic_payout055m_one_open')]

class ReversalPosting055m(models.Model):
    reversal=models.OneToOneField(PaymentReversal055k,on_delete=models.PROTECT)
    posting_at=models.DateTimeField()
    reason=models.CharField(max_length=240)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)

class SettlementReversal055m(models.Model):
    settlement=models.ForeignKey(BankSettlement,on_delete=models.PROTECT,related_name='deductions055m')
    reversal=models.OneToOneField(PaymentReversal055k,on_delete=models.PROTECT)


class OptionalConsent055n(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    document=models.ForeignKey(PolicyDocument,on_delete=models.PROTECT)
    granted=models.BooleanField()
    recorded_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes=[models.Index(fields=['user','document','-id'],name='cwic_consent055n_latest')]


class RepresentativeInvite055n(models.Model):
    grant=models.OneToOneField(PublishingGrant,on_delete=models.CASCADE)
    digest=models.CharField(max_length=64,unique=True)
    issued_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    expires_at=models.DateTimeField()
    used_at=models.DateTimeField(null=True,blank=True)

class Mentorship055n(models.Model):
    circle=models.ForeignKey(Circle,on_delete=models.CASCADE)
    learner=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='+')
    mentor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='+')
    objective=models.CharField(max_length=160)
    status=models.CharField(max_length=12,default='requested')
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=~Q(learner=models.F('mentor')),name='cwic_mentor055n_distinct'),models.UniqueConstraint(fields=['circle','learner','mentor'],condition=Q(status__in=['requested','accepted']),name='cwic_mentor055n_active')]
        indexes=[models.Index(fields=['circle','learner','-id'],name='cwic_mentor055n_learner'),models.Index(fields=['circle','mentor','-id'],name='cwic_mentor055n_mentor')]

class ResourceAdmissionR119(models.Model):
    """Stable cross-process serialization anchors; no evidence deletion."""
    key=models.CharField(max_length=96,primary_key=True)
    window=models.BigIntegerField(default=0)
    reserved_bytes=models.PositiveBigIntegerField(default=0)
    inference_meta=models.JSONField(default=dict,blank=True)  # fixed inference slots and shared compute contingency only

class EventDelivery056(models.Model):
    """One durable processing receipt per existing outbox event and DB consumer."""
    event=models.ForeignKey(DomainEvent,on_delete=models.PROTECT,related_name='deliveries056')
    consumer=models.SlugField(max_length=80)
    status=models.CharField(max_length=12,default='pending')
    attempts=models.PositiveSmallIntegerField(default=0)
    next_due=models.DateTimeField(default=timezone.now)
    lease_id=models.CharField(max_length=32,blank=True)
    lease_until=models.DateTimeField(null=True,blank=True)
    last_error=models.CharField(max_length=100,blank=True)
    completed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['event','consumer'],name='cwic_event056_once'),
                     models.CheckConstraint(condition=Q(status__in=['pending','running','done','dead']),name='cwic_event056_status')]
        indexes=[models.Index(fields=['consumer','status','next_due'],name='cwic_event056_due')]

class MentorshipMilestone056(models.Model):
    mentorship=models.ForeignKey(Mentorship055n,on_delete=models.CASCADE,related_name='milestones056')
    title=models.CharField(max_length=160)
    completed=models.BooleanField(default=False)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['mentorship','title'],name='cwic_mentor056_milestone_once')]

class PublicSourceCache056(models.Model):
    """Fixed-slot public response cache, never an authorization or publication record."""
    slot=models.PositiveSmallIntegerField(primary_key=True)
    key=models.CharField(max_length=64)
    body=models.BinaryField(editable=False)
    digest=models.CharField(max_length=64)
    etag=models.CharField(max_length=512,blank=True)
    last_modified=models.CharField(max_length=512,blank=True)
    checked_at=models.DateTimeField()
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(slot__lt=32),name='cwic_public_cache056_slot_bound')]

class FixedAsset056(models.Model):
    """Immutable reviewed terms attached to an already posted equipment purchase."""
    movement=models.OneToOneField(BankMovement055m,on_delete=models.PROTECT)
    label=models.CharField(max_length=160)
    cost_kobo=models.PositiveBigIntegerField()
    residual_kobo=models.PositiveBigIntegerField(default=0)
    useful_life_days=models.PositiveIntegerField()
    available_at=models.DateTimeField()
    evidence_sha256=models.CharField(max_length=64)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(cost_kobo__gt=models.F('residual_kobo'),useful_life_days__gt=0,useful_life_days__lte=36525),name='cwic_asset056_terms')]

class AssetDepreciation056(models.Model):
    asset=models.ForeignKey(FixedAsset056,on_delete=models.PROTECT,related_name='depreciation_posts')
    cutoff=models.DateTimeField()
    journal=models.OneToOneField(JournalEntry,on_delete=models.PROTECT)
    amount_kobo=models.PositiveBigIntegerField()
    evidence_sha256=models.CharField(max_length=64)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['asset','cutoff'],name='cwic_asset056_cutoff'),models.CheckConstraint(condition=Q(amount_kobo__gt=0),name='cwic_asset056_positive')]

class AssetDisposal056(models.Model):
    """One terminal, evidence-reviewed disposal. No transfer or bank receipt is initiated."""
    asset=models.OneToOneField(FixedAsset056,on_delete=models.PROTECT,related_name='disposal')
    journal=models.OneToOneField(JournalEntry,on_delete=models.PROTECT)
    bank_movement=models.OneToOneField(BankMovement055m,null=True,blank=True,on_delete=models.PROTECT)
    disposed_at=models.DateTimeField()
    proceeds_kobo=models.PositiveBigIntegerField(default=0)
    depreciation_kobo=models.PositiveBigIntegerField()
    evidence_sha256=models.CharField(max_length=64)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)


class OperationalEventDay056(models.Model):
    """Daily UTC operational counts only. No event payload, user ID or private content."""
    day = models.DateField()
    kind = models.CharField(max_length=100)
    count = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['day', 'kind'], name='cwic_op_event_day056_once')]


class AutopilotCycle056(models.Model):
    """Fixed singleton cycle marker, not a process liveness guarantee."""
    id=models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    token=models.CharField(max_length=32)
    started_at=models.DateTimeField()
    finished_at=models.DateTimeField(null=True, blank=True)


class TaskRecovery056(models.Model):
    """Latest observed failure episode per registered task, no sensitive payloads."""
    task=models.CharField(max_length=60, unique=True)
    observed_at=models.DateTimeField()
    diagnosis=models.CharField(max_length=40)
    verified_at=models.DateTimeField(null=True, blank=True)
    success_at=models.DateTimeField(null=True, blank=True)


class ReplayApproval056(models.Model):
    """At most one owner-authorized replay per aggregate receipt."""
    receipt=models.OneToOneField(EventDelivery056,on_delete=models.PROTECT)
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    approved_at=models.DateTimeField(default=timezone.now)
    verified_at=models.DateTimeField(null=True,blank=True)


class CareerPublisherDirectory056(models.Model):
    """Bounded public publisher declarations; never a cache of private student data."""
    key=models.CharField(max_length=64,primary_key=True)
    url=models.URLField(max_length=2048)
    declarations=models.JSONField(default=list)
    attempted_at=models.DateTimeField(null=True,blank=True)
    checked_at=models.DateTimeField(null=True,blank=True)
    valid_until=models.DateTimeField(null=True,blank=True)
    publisher_count=models.PositiveSmallIntegerField(default=0)
    rejected_count=models.PositiveSmallIntegerField(default=0)
    last_error=models.CharField(max_length=100,blank=True)
    probe_token=models.CharField(max_length=32,blank=True)
    lease_until=models.DateTimeField(null=True,blank=True)


class WorkLifeLinkDay056(models.Model):
    """Latest observation of a public catalogue link per UTC day; no student data."""
    tool=models.ForeignKey(WorkLifeTool,on_delete=models.CASCADE)
    day=models.DateField()
    checked_at=models.DateTimeField()
    url_digest=models.CharField(max_length=64)
    status=models.CharField(max_length=16)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['tool','day'],name='cwic_worklife_day056_once')]


class DailyInsight056(models.Model):
    """Owner-reviewed factual summary with original publisher reference; no student data."""
    title=models.CharField(max_length=64)
    body=models.CharField(max_length=160)
    publisher=models.CharField(max_length=80)
    source_url=models.URLField(max_length=2048)
    published_at=models.DateTimeField()
    expires_at=models.DateTimeField()
    approved=models.BooleanField(default=False)
    def clean(self):
        from django.core.exceptions import ValidationError
        from .insight_rules056 import valid_brief
        if self.approved and not valid_brief(self.title,self.body,self.publisher,self.source_url,self.published_at,self.expires_at,timezone.now()):
            raise ValidationError('Approved briefs require a fresh, dated HTTPS source, concise original factual summary and expiry within 48 hours.')


class KnowledgeSnapshot056(models.Model):
    """Latest bounded public publisher snapshot; no personal data or automatic permission grants."""
    feed_key=models.CharField(max_length=64,primary_key=True)
    grant=models.CharField(max_length=64)
    publisher=models.CharField(max_length=60)
    checked_at=models.DateTimeField()
    status=models.CharField(max_length=16)
    rows=models.JSONField(default=list)
    rejected=models.PositiveIntegerField(default=0)

class OpportunityPublisherGrant056Y(models.Model):
    """Reviewed source-level authorization; not an opportunity or a publisher claim."""
    digest=models.CharField(max_length=64,unique=True)
    declaration=models.JSONField(default=dict)
    active=models.BooleanField(default=True)
    created_at=models.DateTimeField(auto_now_add=True)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True)


class HostSupervisorLeaseM17(models.Model):
    """Database-coordinated host/supervisor lease with a monotonic fencing token."""
    scope=models.CharField(max_length=96,unique=True)
    host_id=models.CharField(max_length=64,db_index=True)
    process_id=models.PositiveBigIntegerField()
    instance_id=models.CharField(max_length=64)
    lease_id=models.CharField(max_length=64)
    fencing_token=models.PositiveBigIntegerField(default=0)
    heartbeat_at=models.DateTimeField(db_index=True)
    lease_until=models.DateTimeField(db_index=True)
    state=models.CharField(max_length=12,default='active',choices=[('active','Active'),('released','Released')])
    metadata=models.JSONField(default=dict)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[
            models.CheckConstraint(condition=Q(fencing_token__gte=1),name='cwic_host_m17_fence_positive'),
            models.CheckConstraint(condition=Q(state__in=['active','released']),name='cwic_host_m17_state'),
        ]
        indexes=[models.Index(fields=['state','lease_until'],name='cwic_host_m17_live')]


class AndroidRestoreCredentialR109(models.Model):
    credential_id = models.CharField(max_length=1024, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    device = models.ForeignKey(TrustedDevice, on_delete=models.CASCADE)
    source_session = models.ForeignKey(TrustedSession, on_delete=models.CASCADE)
    public_key = models.BinaryField()
    account_marker = models.CharField(max_length=64)
    sign_count = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        indexes = [models.Index(fields=['user','device','revoked_at'], name='cw_restore_active_r109')]

class CareerAISelectionR139(models.Model):
    """Fixed partitioned slots; only source-bound citation offsets, no raw prose."""
    slot=models.PositiveSmallIntegerField(primary_key=True)
    key=models.CharField(max_length=64)
    outcome=models.CharField(max_length=8)
    start=models.PositiveSmallIntegerField(default=0)
    length=models.PositiveSmallIntegerField(default=0)
    expires_at=models.DateTimeField()
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(slot__lt=256,start__lte=3200,length__lte=360,outcome__in=['selected','none','retry']),name='cwic_career_ai_r139_bounds')]

class ClassMembershipR182(models.Model):
    """Self-confirmed class audience only; never grants academic verification."""
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    unit=models.ForeignKey(AcademicUnit,on_delete=models.PROTECT)
    level=models.CharField(max_length=40)
    joined_at=models.DateTimeField(auto_now_add=True)

class ClassInviteR182(models.Model):
    token_sha256=models.CharField(max_length=64,unique=True)
    grant=models.ForeignKey(PublishingGrant,on_delete=models.CASCADE)
    unit=models.ForeignKey(AcademicUnit,on_delete=models.PROTECT)
    level=models.CharField(max_length=40)
    created_at=models.DateTimeField(auto_now_add=True)
    expires_at=models.DateTimeField()
    revoked_at=models.DateTimeField(null=True,blank=True)
    uses=models.PositiveIntegerField(default=0)
    class Meta:
        indexes=[models.Index(fields=['grant','expires_at'],name='cwic_class_invite_r182')]

class ClassDelegateR351(models.Model):
    """Target-bound delegation under an existing owner-reviewed principal grant."""
    grant=models.OneToOneField(PublishingGrant,on_delete=models.CASCADE,related_name='class_delegate_r351')
    principal_grant=models.ForeignKey(PublishingGrant,on_delete=models.CASCADE,related_name='class_delegations_r351')
    target_membership=models.ForeignKey(AcademicMembership,on_delete=models.CASCADE)
    membership_revision=models.DateTimeField()
    invite_expires_at=models.DateTimeField()
    accepted_at=models.DateTimeField(null=True,blank=True)
    revoked_at=models.DateTimeField(null=True,blank=True)
    announcements=models.BooleanField(default=False)
    invitations=models.BooleanField(default=False)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[
            models.CheckConstraint(condition=Q(announcements=True)|Q(invitations=True),name='cwic_delegate351_permission'),
            models.CheckConstraint(condition=~Q(grant=models.F('principal_grant')),name='cwic_delegate351_distinct'),
        ]
        indexes=[models.Index(fields=['principal_grant','revoked_at','invite_expires_at'],name='cwic_delegate351_slots')]
