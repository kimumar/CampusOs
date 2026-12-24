import uuid
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone
from .pricing_m09_r30 import INTRO_KOBO, MONTHLY_KOBO

class StudentUserQuerySet(models.QuerySet):
    def _guard_security_fields(self, fields):
        if getattr(settings, 'CW_TRUST_ENABLED', False):
            from cwic.trust_lifecycle055f import ENTITLEMENT_FIELDS
            if ENTITLEMENT_FIELDS.intersection(fields):
                raise ValidationError('Use the audited per-account Trust change service for security-sensitive writes.')
    def update(self, **kwargs):
        self._guard_security_fields(kwargs)
        if 'browser_security_epoch' in kwargs:raise ValidationError('Browser epoch is managed by account security lifecycle.')
        security = {'password','email','email_verified','is_active','is_staff','is_superuser'}
        if not security.intersection(kwargs):
            return super().update(**kwargs)
        # Legacy compatibility bulk writes must not resurrect sessions after
        # a disable/re-enable or other security transition. Trust mode already
        # rejects direct writes to these fields above.
        from django.db import transaction
        self._for_write = True
        with transaction.atomic(using=self.db):
            ids = list(self.select_for_update().order_by('pk').values_list('pk', flat=True))
            count = super().update(**kwargs, browser_security_epoch=uuid.uuid4())
            if ids:
                now=timezone.now()
                LegacyMobileSession.objects.using(self.db).filter(user_id__in=ids, revoked_at__isnull=True).update(revoked_at=now)
                from django.db import connections
                from cwic.models import TrustedSession, AndroidRestoreCredentialR109
                tables=set(connections[self.db].introspection.table_names())
                for model in (TrustedSession,AndroidRestoreCredentialR109):
                    if model._meta.db_table in tables:
                        model.objects.using(self.db).filter(user_id__in=ids,revoked_at__isnull=True).update(revoked_at=now)
            return count
    def bulk_update(self, objs, fields, *args, **kwargs):
        self._guard_security_fields(fields)
        if 'browser_security_epoch' in fields:raise ValidationError('Browser epoch is managed by account security lifecycle.')
        return super().bulk_update(objs, fields, *args, **kwargs)
    def bulk_create(self, objs, *args, **kwargs):
        if getattr(settings, 'CW_TRUST_ENABLED', False):
            raise ValidationError('Create accounts through verified registration, not bulk_create.')
        return super().bulk_create(objs, *args, **kwargs)

class StudentUserManager(BaseUserManager.from_queryset(StudentUserQuerySet)):
    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user
    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_active", True)
        extra.setdefault("email_verified", True)
        if not extra["is_staff"] or not extra["is_superuser"]:
            raise ValueError("Superuser must have staff and superuser privileges")
        return self.create_user(email, password, **extra)

class StudentUser(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    browser_security_epoch = models.UUIDField(default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True)
    email_verified = models.BooleanField(default=False)
    trial_started_at = models.DateTimeField(null=True, blank=True)
    trial_duration_days = models.PositiveSmallIntegerField(default=3)
    trial_expires_at = models.DateTimeField(null=True, blank=True)
    paid_until = models.DateTimeField(null=True, blank=True)
    google_paid_until = models.DateTimeField(null=True,blank=True,editable=False)
    sponsored_until = models.DateTimeField(null=True,blank=True,editable=False)
    ambassador_until = models.DateTimeField(null=True,blank=True,editable=False)
    complimentary_until = models.DateTimeField(null=True, blank=True)
    complimentary_lifetime = models.BooleanField(default=False)
    complimentary_reason = models.CharField(max_length=160, blank=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = StudentUserManager()
    def _get_session_auth_hash(self, secret=None):
        # Used by Django login, get_user, and SECRET_KEY_FALLBACKS. Do not
        # bind to premium/payment fields; only security changes rotate it.
        from django.utils.crypto import salted_hmac
        return salted_hmac('campuswalk.browser-session.r113',repr((self.password,self.browser_security_epoch,
            self.email,self.email_verified,self.is_active,self.is_staff,self.is_superuser)),secret=secret,algorithm='sha256').hexdigest()

    def _rotate_browser_epoch(self, using):
        self.browser_security_epoch=uuid.uuid4()
        models.QuerySet.update(type(self).objects.using(using).filter(pk=self.pk), browser_security_epoch=self.browser_security_epoch)

    def save(self, *args, **kwargs):
        # Trust is opt-in. Preserve the legacy path while CWIC is disabled.
        if not getattr(settings, 'CW_TRUST_ENABLED', False):
            from django.db import router, transaction
            fields = kwargs.get('update_fields')
            if fields is not None and 'browser_security_epoch' in fields:raise ValidationError('Browser epoch is managed by account security lifecycle.')
            security = {'password','email','email_verified','is_active','is_staff','is_superuser'}
            if fields is not None and not security.intersection(fields):
                return super().save(*args, **kwargs)
            using = kwargs.get('using') or router.db_for_write(type(self), instance=self)
            with transaction.atomic(using=using):
                before = type(self).objects.using(using).select_for_update().filter(pk=self.pk).values(*sorted(security),'browser_security_epoch').first()
                if before is not None:self.browser_security_epoch=before.pop('browser_security_epoch')
                result = super().save(*args, **kwargs)
                if before is not None and before != type(self).objects.using(using).filter(pk=self.pk).values(*sorted(security)).get():
                    self._rotate_browser_epoch(using)
                    LegacyMobileSession.objects.using(using).filter(user_id=self.pk,revoked_at__isnull=True).update(revoked_at=timezone.now())
                    # Turning off trust must not resurrect a previous credential when enabled again.
                    # Table existence keeps pre-CWIC compatibility during historical migration.
                    from django.db import connections
                    from cwic.models import TrustedSession, AndroidRestoreCredentialR109
                    tables = set(connections[using].introspection.table_names())
                    for model in (TrustedSession, AndroidRestoreCredentialR109):
                        if model._meta.db_table in tables:
                            model.objects.using(using).filter(user_id=self.pk,revoked_at__isnull=True).update(revoked_at=timezone.now())
                return result
        from cwic.trust_lifecycle055f import ENTITLEMENT_FIELDS, SESSION_FIELDS, changed_fields
        from django.db import router, transaction
        fields = kwargs.get('update_fields')
        if fields is not None and 'browser_security_epoch' in fields:raise ValidationError('Browser epoch is managed by account security lifecycle.')
        if fields is not None and not ENTITLEMENT_FIELDS.intersection(fields):
            return super().save(*args, **kwargs)
        using = kwargs.get('using') or router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=using):
            before = type(self).objects.using(using).select_for_update().filter(pk=self.pk).values(*sorted(ENTITLEMENT_FIELDS),'browser_security_epoch').first()
            if before is not None:self.browser_security_epoch=before.pop('browser_security_epoch')
            result = super().save(*args, **kwargs)
            if before is not None:
                after = type(self).objects.using(using).filter(pk=self.pk).values(*sorted(ENTITLEMENT_FIELDS)).get()
                changed = changed_fields(before, after, fields)
                if changed:
                    from cwic.account_trust055e import bump_entitlement
                    from cwic.models import TrustedSession, DomainEvent, AndroidRestoreCredentialR109
                    bump_entitlement(self, using=using)
                    if SESSION_FIELDS.intersection(changed):
                        self._rotate_browser_epoch(using)
                        LegacyMobileSession.objects.using(using).filter(user_id=self.pk,revoked_at__isnull=True).update(revoked_at=timezone.now())
                        TrustedSession.objects.using(using).filter(user_id=self.pk, revoked_at__isnull=True).update(revoked_at=timezone.now())
                        AndroidRestoreCredentialR109.objects.using(using).filter(user_id=self.pk,revoked_at__isnull=True).update(revoked_at=timezone.now())
                    DomainEvent.objects.using(using).create(key='trust:account:'+uuid.uuid4().hex,kind='trust.account_security_changed',payload={'account':str(self.pk),'fields':sorted(changed)})
            return result
    @property
    def trial_ends_at(self):
        from cwic.subscription_rules055i import trial_expiry
        return trial_expiry(self)
    @property
    def has_complimentary_access(self):
        from cwic.subscription_rules055i import current_expiry
        now=timezone.now()
        return self.complimentary_lifetime or any(current_expiry(d,now) for d in (self.complimentary_until,self.ambassador_until))
    @property
    def has_academic_access(self):
        from cwic.access056 import decisions
        state=decisions(self,timezone.now())
        return bool(state['academic_access'] and state['features']['academics'])

class StudentProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_profile")
    preferred_name = models.CharField(max_length=100, blank=True)
    institution_type = models.CharField(max_length=60, blank=True)
    institution = models.CharField(max_length=200, blank=True)
    selected_university = models.ForeignKey("cwic.University", null=True, blank=True, on_delete=models.PROTECT, related_name="self_selected_profiles")
    department = models.CharField(max_length=150, blank=True)
    level = models.CharField(max_length=40, blank=True)
    pulse_opt_in = models.BooleanField(default=False)
    managed_r96 = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)


class DashboardLayoutR86(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='dashboard_layout_r86')
    revision = models.PositiveBigIntegerField(default=1)
    layout = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)


class EmailVerificationCode(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="verification_code")
    code_hash = models.CharField(max_length=64)
    sent_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)

from .cloud_models import AcademicRecord, AcademicSyncClockR98


class SupportTicket(models.Model):
    """Small, private support messages visible to Campus Walk administrators."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    category = models.CharField(max_length=32)
    message = models.TextField(max_length=1500)
    created_at = models.DateTimeField(auto_now_add=True)
    is_resolved = models.BooleanField(default=False)
    chat_request_id = models.UUIDField(null=True, blank=True)
    chat_topic = models.CharField(max_length=32, blank=True, default='')
    escalated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=['-created_at','-id'],name='support_recent_r179')]
        constraints = [models.UniqueConstraint(fields=['user','chat_request_id'],name='support_start_once_r180')]


class SupportMessageR180(models.Model):
    ticket = models.ForeignKey(SupportTicket,on_delete=models.CASCADE,related_name='chat_messages')
    source = models.CharField(max_length=12,choices=[('student','Student'),('automated','Automated'),('owner','Owner')])
    body = models.TextField(max_length=1500)
    request_id = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['ticket','request_id'],name='support_message_once_r180')]
        indexes = [models.Index(fields=['ticket','id'],name='support_thread_order_r180')]



class ReferralPartner(models.Model):
    """One identifiable, active promotional partner per tracking code."""
    code = models.CharField(max_length=24, unique=True, blank=True)
    name = models.CharField(max_length=120)
    university = models.CharField(max_length=160)
    owner_user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                      on_delete=models.SET_NULL, related_name="referral_partner")
    active = models.BooleanField(default=True)
    commissions_enabled = models.BooleanField(default=True)
    reward_program = models.CharField(max_length=16, choices=[("inherit", "Use default"), ("former", "Former programme"), ("extended6", "Six-month programme")], default="inherit")
    commission_override_ngn = models.PositiveIntegerField(null=True, blank=True, help_text="Legacy rate for both plans. Prefer the plan-specific rates below.")
    monthly_commission_override_ngn = models.PositiveIntegerField(null=True, blank=True, verbose_name="Monthly referral reward (₦)", help_text="Leave blank to use the standard rate. Set 0 for no reward.")
    quarterly_commission_override_ngn = models.PositiveIntegerField(null=True, blank=True, verbose_name="Quarterly referral reward (₦)", help_text="Leave blank to use the standard rate. Set 0 for no reward.")
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        self.university = (self.university or '').strip()
        if not self.university:
            raise ValidationError({'university': 'University is required for exclusive partners.'})
        if self.active and ReferralPartner.objects.filter(active=True, university__iexact=self.university).exclude(pk=self.pk).exists():
            raise ValidationError({'university': 'An active WhatsApp TV partner already represents this university.'})

    def save(self, *args, **kwargs):
        if not self.code:
            import secrets
            # Only generate for new partners. Preserve published codes forever.
            for _ in range(20):
                candidate = "CW" + secrets.token_hex(6).upper()
                if not ReferralPartner.objects.filter(code=candidate).exists() and not PartnerReferralCode.objects.filter(code=candidate).exists():
                    self.code = candidate
                    break
            else:
                raise RuntimeError("Unable to allocate a unique partner code")
        self.code = self.code.strip().upper()
        # Admin, scripts and direct model.save() use the same validation.
        # Not a substitute for database locking/constraints under concurrent writes.
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} · {self.name}"


class ReferralLinkVisit(models.Model):
    """Pseudonymous first visit per partner/browser, with no IP or user agent stored."""
    partner = models.ForeignKey(ReferralPartner, on_delete=models.CASCADE, related_name="link_visits")
    visitor_hash = models.CharField(max_length=64)
    code_used = models.CharField(max_length=24)
    first_seen = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["partner", "visitor_hash"], name="cw_unique_partner_visitor")]
        indexes = [models.Index(fields=["partner", "first_seen"], name="cw_partner_visit_date")]


class PartnerReferralCode(models.Model):
    """Optional extra custom codes; old aliases can remain valid when rebranding."""
    code = models.CharField(max_length=24, unique=True)
    partner = models.ForeignKey(ReferralPartner, on_delete=models.CASCADE,
                                related_name="extra_codes")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ReferralAttribution(models.Model):
    """Immutable initial referral; one attribution per student."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    partner = models.ForeignKey(ReferralPartner, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    reward_program = models.CharField(max_length=16, choices=[("former", "Former programme"), ("extended6", "Six-month programme")], default="former", editable=False)

    def save(self, *args, **kwargs):
        if self._state.adding:
            program = self.partner.reward_program
            self.reward_program = CampusBusinessSettings.current().default_reward_program if program == "inherit" else program
            if self.reward_program not in ("former", "extended6"):
                raise ValidationError("Invalid reward programme")
        return super().save(*args, **kwargs)


class SubscriptionPayment(models.Model):
    """Audit record. Only a trusted staff verification activates entitlement."""
    PLAN_CHOICES = [("monthly", "Monthly"), ("quarterly", "Quarterly")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    plan = models.CharField(max_length=16, choices=PLAN_CHOICES)
    external_reference = models.CharField(max_length=120, unique=True)
    amount_ngn = models.PositiveIntegerField()
    quoted_amount_ngn = models.PositiveIntegerField(null=True, blank=True, editable=False)
    pricing_basis = models.CharField(max_length=12, choices=[("legacy", "Legacy recorded price"), ("intro", "First paid month"), ("standard", "Standard monthly")], default="legacy", editable=False)
    checkout_resolution = models.CharField(max_length=16, choices=[('unresolved', 'Unresolved'), ('retryable', 'Confirmed failed'), ('review', 'Owner review'), ('settled', 'Settled')], default='unresolved', editable=False)
    checkout_checked_at = models.DateTimeField(null=True, blank=True, editable=False)
    service_starts_at = models.DateTimeField(null=True, blank=True, editable=False)
    service_ends_at = models.DateTimeField(null=True, blank=True, editable=False)
    verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ReferralReward(models.Model):
    """Immutable commission per qualifying verified payment; monthly max three, quarterly once."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="referral_rewards")
    partner = models.ForeignKey(ReferralPartner, on_delete=models.PROTECT)
    payment = models.OneToOneField(SubscriptionPayment, on_delete=models.PROTECT)
    period_index = models.PositiveSmallIntegerField(default=1, help_text="1, 2, or 3 qualifying paid period")
    amount_ngn = models.DecimalField(max_digits=12, decimal_places=2, default=200)
    paid_out = models.BooleanField(default=False)
    payout_reference = models.CharField(max_length=120, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def payout_due_at(self):
        """Seven weekdays after verified settlement, excluding no public holidays.

        A holiday-aware production payout engine will need a maintained NG holiday calendar.
        """
        from datetime import timedelta
        start = self.payment.verified_at
        if start is None:
            return None
        due = start
        weekdays = 0
        while weekdays < 7:
            due += timedelta(days=1)
            if due.weekday() < 5:
                weekdays += 1
        return due

    @property
    def payout_overdue(self):
        deadline = self.payout_due_at
        return bool(deadline and not self.paid_out and timezone.now() > deadline)

    class Meta:
        ordering = ["-created_at"]


class CampusBusinessSettings(models.Model):
    """Singleton configuration editable by the owner through Django Admin."""
    default_reward_program = models.CharField(max_length=16, choices=[("former", "Former programme"), ("extended6", "Six-month programme")], default="former")
    trial_days = models.PositiveSmallIntegerField(default=3)
    offline_hours = models.PositiveSmallIntegerField(default=24)
    monthly_intro_price_ngn = models.PositiveIntegerField(default=INTRO_KOBO//100)
    monthly_price_ngn = models.PositiveIntegerField(default=MONTHLY_KOBO//100)
    quarterly_price_ngn = models.PositiveIntegerField(default=2700)
    monthly_sales_enabled = models.BooleanField(default=True)
    quarterly_sales_enabled = models.BooleanField(default=False)
    default_referral_commission_ngn = models.PositiveIntegerField(default=300, verbose_name="Default monthly referral reward (₦)")
    default_referral_quarterly_commission_ngn = models.PositiveIntegerField(default=600, verbose_name="Default quarterly referral reward (₦)")
    partner_registration_open = models.BooleanField(default=True)
    announcement = models.CharField(max_length=240, blank=True)

    @classmethod
    def current(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class StudentReferralCode(models.Model):
    """Student invitation identity; optional cash policy is enforced by the separate commerce ledger."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="student_invite")
    code = models.CharField(max_length=24, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)


class StudentReferralAttribution(models.Model):
    """Private and immutable initial invitation attribution."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="invited_by_student")
    referrer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="students_invited")
    created_at = models.DateTimeField(auto_now_add=True)


class SubscriptionEmailPreference(models.Model):
    """Opt-in only: marketing is never assumed from account registration."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscription_email_preferences")
    opted_in = models.BooleanField(default=False)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class SubscriptionPolicyRevision(models.Model):
    """Prospective owner policy changes; historical entitlement dates are never rewritten."""
    before = models.JSONField()
    after = models.JSONField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    reason = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)


class PlanAvailabilityRevision056(models.Model):
    """Prospective sales changes; no mutation of payment or entitlement history."""
    before = models.JSONField()
    after = models.JSONField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class CommerceReceiptM01(models.Model):
    """Provider evidence. Test receipts never enter the existing cash journal."""
    provider = models.CharField(max_length=16)
    reference = models.CharField(max_length=120)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    payment = models.OneToOneField(SubscriptionPayment, null=True, blank=True, on_delete=models.PROTECT)
    sandbox = models.BooleanField(default=True)
    amount_kobo = models.PositiveBigIntegerField(default=0)
    state = models.CharField(max_length=48, default='verified')
    expires_at = models.DateTimeField(null=True, blank=True)
    token_digest = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    checked_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['provider','reference'], name='cw_m01_provider_ref')]


class CommerceRenewalM01(models.Model):
    """Durable reservation and retained historical agreements."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    receipt = models.ForeignKey(CommerceReceiptM01, on_delete=models.PROTECT)
    provider_code = models.CharField(max_length=120, blank=True)
    plan_amount_kobo = models.PositiveBigIntegerField(default=MONTHLY_KOBO, editable=False)
    # False for pre-M10 rows until the exact live provider subscription is read back.
    plan_amount_verified = models.BooleanField(default=False, editable=False)
    state = models.CharField(max_length=24, default='creating')
    consent_at = models.DateTimeField(auto_now_add=True)
    checked_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['user'], condition=~models.Q(state='cancelled'), name='cw_m01_one_live_agreement'), models.UniqueConstraint(fields=['provider_code'], condition=~models.Q(provider_code=''), name='cw_m01_unique_agreement_code')]


class StudentCommissionM01(models.Model):
    receipt = models.OneToOneField(CommerceReceiptM01, on_delete=models.PROTECT)
    policy_binding = models.ForeignKey('ReferralPolicyBindingM13', null=True, blank=True, on_delete=models.PROTECT, related_name='+', editable=False)
    referrer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='cash_commissions_m01')
    period = models.PositiveSmallIntegerField()
    amount_kobo = models.PositiveIntegerField()
    state = models.CharField(max_length=24, default='pending_settlement')
    created_at = models.DateTimeField(auto_now_add=True)


class StudentWithdrawalM01(models.Model):
    """Manual bank payout reservation. No provider transfer or bank credentials."""
    referrer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='cash_withdrawals_m01')
    amount_kobo = models.PositiveBigIntegerField()
    request_key = models.UUIDField()
    minimum_kobo_at_request = models.PositiveBigIntegerField(default=100000,editable=False)
    minimum_activation = models.ForeignKey('WithdrawalMinimumActivationM14',null=True,blank=True,on_delete=models.PROTECT,related_name='+',editable=False)
    destination_digest = models.CharField(max_length=64, blank=True, editable=False)
    destination_bank = models.CharField(max_length=6, blank=True, editable=False)
    destination_last4 = models.CharField(max_length=4, blank=True, editable=False)
    destination_evidence = models.CharField(max_length=64, blank=True, editable=False)
    state = models.CharField(max_length=16, default='requested', choices=[('requested','Requested'),('approved','Approved'),('paid','Paid'),('cancelled','Cancelled')])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='approved_student_payouts_m01')
    bank_movement = models.OneToOneField('cwic.BankMovement055m', on_delete=models.PROTECT, null=True, blank=True)
    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_kobo__gte=models.F('minimum_kobo_at_request'),minimum_kobo_at_request__gte=1), name='m14_withdraw_minimum'),
            models.CheckConstraint(condition=(models.Q(minimum_activation__isnull=False)|models.Q(minimum_kobo_at_request=100000)),name='m14_withdraw_legacy_floor'),
            models.UniqueConstraint(fields=['referrer','request_key'], name='cw_m01_withdraw_idempotency'),
            models.UniqueConstraint(fields=['referrer'], condition=models.Q(state__in=['requested','approved']), name='cw_m01_withdraw_one_open'),
            models.CheckConstraint(condition=(models.Q(state='paid',bank_movement__isnull=False)|models.Q(state__in=['requested','approved','cancelled'],bank_movement__isnull=True)),name='cw_m01_withdraw_paid_evidence'),
        ]


class GoogleNotificationM01(models.Model):
    """Durable sandbox notification inbox; never grants live access."""
    event_key = models.CharField(max_length=64,unique=True)
    receipt = models.ForeignKey(CommerceReceiptM01,on_delete=models.PROTECT)
    ciphertext = models.TextField(blank=True,editable=False)
    kind = models.CharField(max_length=32)
    state = models.CharField(max_length=16,default='pending')
    attempts = models.PositiveSmallIntegerField(default=0)
    due_at = models.DateTimeField(db_index=True)
    lease_id = models.CharField(max_length=32,blank=True)
    lease_until = models.DateTimeField(null=True,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class PaystackRenewalInvoiceM01(models.Model):
    """Minimal durable live invoice signal; no card or authorization secrets."""
    invoice_code = models.CharField(max_length=120,unique=True)
    transaction_reference = models.CharField(max_length=120,unique=True)
    renewal = models.ForeignKey(CommerceRenewalM01,on_delete=models.PROTECT)
    payment = models.OneToOneField(SubscriptionPayment,null=True,blank=True,on_delete=models.PROTECT)
    provider_paid_at = models.DateTimeField(null=True,blank=True)
    state = models.CharField(max_length=16,default='pending')
    attempts = models.PositiveSmallIntegerField(default=0)
    due_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class GooglePurchaseReservationM01(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    offer = models.CharField(max_length=40,blank=True)
    policy = models.ForeignKey('BusinessPolicyM09',null=True,blank=True,on_delete=models.PROTECT,related_name='google_purchase_reservations')
    intro_price_kobo = models.PositiveBigIntegerField(default=30000)
    monthly_price_kobo = models.PositiveBigIntegerField(default=MONTHLY_KOBO)
    provider_readback_sha256 = models.CharField(max_length=64,blank=True)
    state = models.CharField(max_length=16,default='open')
    created_at = models.DateTimeField(auto_now_add=True)
    purchase_digest = models.CharField(max_length=64,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user'],condition=models.Q(state='open'),name='cw_m01_one_google_open')]


class GooglePurchaseM01(models.Model):
    receipt = models.OneToOneField(CommerceReceiptM01,on_delete=models.PROTECT)
    ciphertext = models.TextField(editable=False)
    checked_at = models.DateTimeField(auto_now=True,db_index=True)
    latest_order = models.CharField(max_length=120,blank=True)
    superseded_by = models.ForeignKey('self',on_delete=models.PROTECT,null=True,blank=True,related_name='replaced_purchases')


class GoogleOrderM01(models.Model):
    purchase = models.ForeignKey(GooglePurchaseM01,on_delete=models.PROTECT)
    order_id = models.CharField(max_length=120,unique=True)
    amount_kobo = models.PositiveBigIntegerField()
    tax_kobo = models.PositiveBigIntegerField(default=0)
    developer_net_kobo = models.PositiveBigIntegerField(null=True,blank=True)
    refund_kobo = models.PositiveBigIntegerField(default=0)
    state = models.CharField(max_length=24)
    intro = models.BooleanField(default=False)
    service_start = models.DateTimeField()
    service_end = models.DateTimeField()
    event_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    reconciled_at = models.DateTimeField(null=True,blank=True,db_index=True)
    reconciliation_attempt_at = models.DateTimeField(null=True,blank=True,db_index=True)


class ProviderPlanIntentM01(models.Model):
    """A single durable provisioning intent per mode; unknown POST outcomes are read-only."""
    mode = models.CharField(max_length=8,unique=True)
    name = models.CharField(max_length=100,unique=True)
    provider_code = models.CharField(max_length=120,blank=True)
    state = models.CharField(max_length=16,default='new')
    created_at = models.DateTimeField(auto_now_add=True)
    checked_at = models.DateTimeField(auto_now=True)


class CommerceRecoveryCaseM01(models.Model):
    """Provider evidence triage. Digests only; no raw tokens or card data."""
    key = models.CharField(max_length=64, unique=True)
    provider = models.CharField(max_length=16)
    kind = models.CharField(max_length=40)
    identity_digest = models.CharField(max_length=64)
    reference = models.CharField(max_length=120, blank=True)
    state = models.CharField(max_length=16, default='open', db_index=True)
    occurrences = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class CommerceScanCursorM01(models.Model):
    name = models.CharField(max_length=40, primary_key=True)
    cursor = models.TextField(blank=True, editable=False)
    window_start = models.BigIntegerField(default=0)
    window_end = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


class GoogleSettlementAllocationM01(models.Model):
    """One reviewed NGN order allocation to an independently imported bank credit."""
    order = models.OneToOneField(GoogleOrderM01,on_delete=models.PROTECT)
    movement = models.ForeignKey('cwic.BankMovement055m',on_delete=models.PROTECT)
    gross_kobo = models.PositiveBigIntegerField()
    net_kobo = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(gross_kobo__gte=models.F('net_kobo'),net_kobo__gt=0),name='cw_m01_google_allocation_amount')]


class StudentRecoveryReceiptM01(models.Model):
    """Actually returned referral cash, separately matched to an imported bank credit."""
    referrer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    movement = models.OneToOneField('cwic.BankMovement055m',on_delete=models.PROTECT)
    amount_kobo = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class UnmatchedGoogleNotificationM01(models.Model):
    """Authenticated push evidence, not permission to bind a purchase to a user."""
    event_key = models.CharField(max_length=64, unique=True)
    token_digest = models.CharField(max_length=64, db_index=True)
    sandbox = models.BooleanField()
    kind = models.CharField(max_length=32)
    ciphertext = models.TextField(blank=True, editable=False)
    state = models.CharField(max_length=16, default='waiting')
    attempts = models.PositiveSmallIntegerField(default=0)
    due_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class InstitutionalQuestionM02(models.Model):
    """Immutable content after creation; owner separately publishes or revokes."""
    course = models.ForeignKey('cwic.AcademicCourse', on_delete=models.PROTECT)
    topic = models.CharField(max_length=160)
    question = models.TextField(max_length=2000)
    options = models.JSONField()
    correct_index = models.PositiveSmallIntegerField()
    explanation = models.TextField(max_length=2000)
    source = models.CharField(max_length=500)
    permission_evidence_sha256 = models.CharField(max_length=64)
    permission_note = models.CharField(max_length=500)
    state = models.CharField(max_length=12, default='draft', db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(correct_index__lte=3), name='m02_question_answer_range'),
                       models.CheckConstraint(condition=models.Q(state__in=['draft','published','revoked']), name='m02_question_state_valid')]
        indexes = [models.Index(fields=['course','state','id'], name='m02_question_feed')]


class InstitutionalQuestionEventM02(models.Model):
    question = models.ForeignKey(InstitutionalQuestionM02, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=12)
    note = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)


class GrowthEnrollmentM03(models.Model):
    """Server-managed personal goal, never a financial or entitlement award."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=16)
    start_day = models.DateField()
    end_day = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','kind','start_day'], name='m03_goal_one_start_day'),
                       models.CheckConstraint(condition=models.Q(end_day__gte=models.F('start_day')), name='m03_goal_valid_window'),
                       models.CheckConstraint(condition=models.Q(kind__in=['consistency','comeback','hours']), name='m03_goal_known_kind')]


class GrowthFocusM03(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    started_at = models.DateTimeField()
    study_day = models.DateField()
    finished_at = models.DateTimeField(null=True, blank=True)
    state = models.CharField(max_length=12, default='open')
    credited_minutes = models.PositiveSmallIntegerField(default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['user'], condition=models.Q(state='open'), name='m03_one_open_focus'),
                       models.CheckConstraint(condition=models.Q(state__in=['open','complete','cancelled']), name='m03_focus_known_state'),
                       models.CheckConstraint(condition=models.Q(credited_minutes__in=[0,25]), name='m03_focus_fixed_credit')]
        indexes = [models.Index(fields=['user','study_day'], name='m03_focus_user_day')]


class GrowthConsentM03(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    opted_in = models.BooleanField(default=False)
    consent_changed_at = models.DateTimeField()
    last_activity_at = models.DateTimeField(null=True, blank=True)
    next_review_at = models.DateTimeField(db_index=True)
    prompt_code = models.CharField(max_length=24, blank=True, default='')


class GrowthCampaignM03(models.Model):
    """Owner-approved organic campaign. No publishing power or cash entitlement."""
    code = models.CharField(max_length=32, unique=True, editable=False)
    promoter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    unit = models.ForeignKey('cwic.AcademicUnit', on_delete=models.PROTECT)
    level = models.CharField(max_length=40)
    role = models.CharField(max_length=16)
    title = models.CharField(max_length=120)
    state = models.CharField(max_length=12, default='pending')
    expires_at = models.DateTimeField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(role__in=['ambassador','representative']),name='m03_campaign_role'),models.CheckConstraint(condition=models.Q(state__in=['pending','active','revoked']),name='m03_campaign_state')]
        indexes = [models.Index(fields=['promoter','state','expires_at'],name='m03_campaign_promoter')]


class GrowthCampaignAttributionM03(models.Model):
    """One initial non-financial web acquisition attribution per new account."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    campaign = models.ForeignKey(GrowthCampaignM03, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class SponsorM05(models.Model):
    name=models.CharField(max_length=160)
    reference=models.CharField(max_length=80,unique=True)
    active=models.BooleanField(default=True)
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.SET_NULL,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)


class SponsorshipAgreementM05(models.Model):
    sponsor=models.ForeignKey(SponsorM05,on_delete=models.PROTECT,related_name='agreements')
    university=models.ForeignKey('cwic.University',on_delete=models.PROTECT)
    reference=models.CharField(max_length=80,unique=True)
    seat_count=models.PositiveIntegerField()
    unit_kobo=models.PositiveBigIntegerField()
    contract_evidence=models.CharField(max_length=64)
    state=models.CharField(max_length=12,default='draft')
    starts_at=models.DateTimeField(null=True,blank=True)
    ends_at=models.DateTimeField(null=True,blank=True)
    # One bank statement may settle several reviewed provider allocations.
    # Legacy standalone funding retains its database-level exclusivity.
    movement=models.ForeignKey('cwic.BankMovement055m',null=True,blank=True,on_delete=models.PROTECT)
    grouped_funding=models.BooleanField(default=False)
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.SET_NULL,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    revoked_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(seat_count__gte=1,seat_count__lte=1000,unit_kobo__gt=0,unit_kobo__lte=100000000),name='m05_contract_bounds'),models.CheckConstraint(condition=models.Q(state__in=['draft','active','revoked']),name='m05_contract_state'),models.UniqueConstraint(fields=['movement'],condition=models.Q(grouped_funding=False),name='r351_sponsor_legacy_movement_once'),models.CheckConstraint(condition=models.Q(grouped_funding=False)|models.Q(movement__isnull=False),name='r351_sponsor_grouped_has_movement')]


class SponsoredSeatM05(models.Model):
    agreement=models.ForeignKey(SponsorshipAgreementM05,on_delete=models.PROTECT,related_name='seats')
    user=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.SET_NULL,related_name='+')
    allocated_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.SET_NULL,related_name='+')
    allocated_at=models.DateTimeField(auto_now_add=True)
    revoked_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['agreement','user'],name='m05_seat_once')]
        indexes=[models.Index(fields=['user','revoked_at'],name='m05_seat_user_active')]


class BusinessPolicyM09(models.Model):
    """Immutable planning revision. Does not authorize monetary processing."""
    configuration=models.JSONField()
    effective_at=models.DateTimeField(db_index=True)
    created_at=models.DateTimeField(auto_now_add=True)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    previous=models.ForeignKey('self',null=True,blank=True,on_delete=models.PROTECT,related_name='+')


class AmbassadorAppointmentM12(models.Model):
    """Separate consented designation; only owner-activated service grants Plus, never cash."""
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    university=models.ForeignKey('cwic.University',on_delete=models.PROTECT)
    role=models.CharField(max_length=16)
    cohort=models.CharField(max_length=32,default='lagos-founding')
    state=models.CharField(max_length=12,default='invited')
    agreement_text=models.TextField()
    agreement_digest=models.CharField(max_length=64)
    appointed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    accepted_at=models.DateTimeField(null=True,blank=True)
    ended_at=models.DateTimeField(null=True,blank=True)
    activated_at=models.DateTimeField(null=True,blank=True)
    service_until=models.DateTimeField(null=True,blank=True)
    policy=models.ForeignKey(BusinessPolicyM09,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(role__in=['lead','growth','media','partnerships','community']),name='m12_known_role'),
                     models.CheckConstraint(condition=models.Q(state__in=['invited','accepted','active','suspended','ended']),name='m12_known_state'),
                     models.UniqueConstraint(fields=['user'],condition=models.Q(state__in=['invited','accepted','active','suspended']),name='m12_one_open_user'),
                     models.UniqueConstraint(fields=['university','cohort','role'],condition=models.Q(state__in=['invited','accepted','active','suspended']),name='m12_one_open_slot')]


class CommercialLeadM15(models.Model):
    """Non-binding opportunity register. No bank or commission postings."""
    appointment=models.ForeignKey(AmbassadorAppointmentM12,on_delete=models.PROTECT)
    title=models.CharField(max_length=160)
    category=models.CharField(max_length=32)
    description=models.TextField(max_length=2000)
    proposed_net_kobo=models.PositiveBigIntegerField()
    policy=models.ForeignKey(BusinessPolicyM09,null=True,blank=True,on_delete=models.PROTECT)
    rate_bps=models.PositiveIntegerField()
    state=models.CharField(max_length=12,default='submitted')
    created_at=models.DateTimeField(auto_now_add=True)
    reviewed_at=models.DateTimeField(null=True,blank=True)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    review_note=models.CharField(max_length=240,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(rate_bps__lte=10000),name='m15_rate_bounded'),models.CheckConstraint(condition=models.Q(state__in=['submitted','reviewed','rejected']),name='m15_lead_state')]


class AmbassadorApplicationM12(models.Model):
    """One founding application per account; screening is not appointment or cash."""
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    university=models.ForeignKey('cwic.University',on_delete=models.PROTECT)
    preferred_role=models.CharField(max_length=16)
    motivation=models.TextField(max_length=2000)
    state=models.CharField(max_length=16,default='submitted')
    score=models.PositiveSmallIntegerField(null=True,blank=True)
    age_reviewed=models.BooleanField(default=False)
    review_note=models.CharField(max_length=240,blank=True)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+',null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    reviewed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(preferred_role__in=['lead','growth','media','partnerships','community']),name='m12_application_role'),models.CheckConstraint(condition=models.Q(state__in=['submitted','shortlisted','reserve','selected','rejected','withdrawn']),name='m12_application_state'),models.CheckConstraint(condition=models.Q(score__isnull=True)|models.Q(score__lte=100),name='m12_application_score')]


class CommunityAmbassadorCohortM48A(models.Model):
    """Owner-configured non-financial enrolment cohort, separate from founding seats."""
    university=models.OneToOneField('cwic.University',on_delete=models.PROTECT,related_name='+')
    region=models.CharField(max_length=100)
    capacity=models.PositiveIntegerField()
    enabled=models.BooleanField(default=False)
    revision=models.PositiveIntegerField(default=1)
    changed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(capacity__gte=1,capacity__lte=10000),name='m48a_community_cap')]


class CommunityAmbassadorMembershipM48A(models.Model):
    """Consent-bearing membership history. Not consumed by billing, rewards or appointments."""
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='+')
    cohort=models.ForeignKey(CommunityAmbassadorCohortM48A,on_delete=models.PROTECT,related_name='memberships')
    academic_unit=models.ForeignKey('cwic.AcademicUnit',on_delete=models.PROTECT,related_name='+')
    consent_version=models.CharField(max_length=40)
    consent_sha256=models.CharField(max_length=64)
    consent_text=models.TextField()
    state=models.CharField(max_length=12,default='active')
    joined_at=models.DateTimeField(auto_now_add=True)
    ended_at=models.DateTimeField(null=True,blank=True)
    revision=models.PositiveIntegerField(default=1)
    role=models.CharField(max_length=16,blank=True,default='')
    role_scope=models.CharField(max_length=12,blank=True,default='')
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(state__in=['active','withdrawn','suspended','alumni']),name='m48a_community_state'),models.UniqueConstraint(fields=['user'],condition=models.Q(state__in=['active','suspended']),name='m48a_one_open_community'),
                     models.CheckConstraint(condition=models.Q(role='',role_scope='')|models.Q(state='active',role__in=['lead','growth','media','partnerships','community'],role_scope__in=['campus','department']),name='m48a_community_role_valid'),
                     models.UniqueConstraint(fields=['cohort','role'],condition=models.Q(state='active',role_scope='campus'),name='m48a_campus_role_unique'),
                     models.UniqueConstraint(fields=['cohort','academic_unit','role'],condition=models.Q(state='active',role_scope='department'),name='m48a_dept_role_unique')]
        indexes=[models.Index(fields=['cohort','state'],name='m48a_community_state_idx')]


class CommunityTrainingProgressM48B(models.Model):
    """Private completion evidence, never a credential or commercial entitlement."""
    membership=models.ForeignKey(CommunityAmbassadorMembershipM48A,on_delete=models.CASCADE,related_name='training_progress',null=True,blank=True)
    appointment=models.ForeignKey(AmbassadorAppointmentM12,on_delete=models.PROTECT,related_name='training_progress',null=True,blank=True)
    module=models.CharField(max_length=40)
    content_sha256=models.CharField(max_length=64)
    attempts=models.PositiveIntegerField(default=0)
    last_score=models.PositiveSmallIntegerField(default=0)
    completed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['membership','module','content_sha256'],name='m48b_training_version_unique'),models.CheckConstraint(condition=models.Q(last_score__lte=3),name='m48b_training_score_bound'),models.UniqueConstraint(fields=['appointment','module','content_sha256'],name='m48b_founding_training_version'),models.CheckConstraint(condition=(models.Q(membership__isnull=False,appointment__isnull=True)|models.Q(membership__isnull=True,appointment__isnull=False)),name='m48b_training_one_context')]


class CommunityTrainingCredentialM48B(models.Model):
    """Owner-issued internal learning record; no paid privileges or accredited claim."""
    membership=models.ForeignKey(CommunityAmbassadorMembershipM48A,on_delete=models.CASCADE,related_name='training_credentials',null=True,blank=True)
    appointment=models.ForeignKey(AmbassadorAppointmentM12,on_delete=models.CASCADE,related_name='professional_credentials',null=True,blank=True)
    appointment_snapshot=models.JSONField(default=dict)
    reference=models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    curriculum_version=models.CharField(max_length=40)
    curriculum_sha256=models.CharField(max_length=64)
    institution_label=models.CharField(max_length=200)
    completed_modules=models.JSONField(default=list)
    issued_at=models.DateTimeField(auto_now_add=True)
    issued_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    issue_reason=models.CharField(max_length=240)
    revoked_at=models.DateTimeField(null=True,blank=True)
    revoked_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    revoke_reason=models.CharField(max_length=240,blank=True)
    public_token=models.CharField(max_length=48,null=True,blank=True,unique=True)
    public_consent_at=models.DateTimeField(null=True,blank=True)
    revision=models.PositiveIntegerField(default=1)
    supersedes=models.ForeignKey('self',null=True,blank=True,on_delete=models.SET_NULL,related_name='+')
    class Meta:
        constraints=[models.UniqueConstraint(fields=['membership','curriculum_sha256'],condition=models.Q(revoked_at__isnull=True),name='m48b_one_current_credential'),models.UniqueConstraint(fields=['appointment'],condition=models.Q(revoked_at__isnull=True,appointment__isnull=False,curriculum_version='AMB1-appointment-v1'),name='m48b_one_current_appointment_credential'),models.UniqueConstraint(fields=['appointment','curriculum_sha256'],condition=models.Q(revoked_at__isnull=True,appointment__isnull=False)&~models.Q(curriculum_version='AMB1-appointment-v1'),name='m48b_founding_training_credential'),models.CheckConstraint(condition=models.Q(membership__isnull=False,appointment__isnull=True)|models.Q(membership__isnull=True,appointment__isnull=False),name='m48b_exact_credential_subject'),models.CheckConstraint(condition=models.Q(public_token__isnull=True,public_consent_at__isnull=True)|models.Q(public_token__isnull=False,public_consent_at__isnull=False),name='m48b_public_consent_bound')]


class CommunityOutreachEventM48C(models.Model):
    """Nonfinancial event proposal; owner approval never creates a campaign or reward."""
    membership=models.ForeignKey(CommunityAmbassadorMembershipM48A,on_delete=models.PROTECT,related_name='outreach_events')
    scope=models.CharField(max_length=12)
    kind=models.CharField(max_length=24)
    title=models.CharField(max_length=120)
    venue=models.CharField(max_length=160)
    starts_at=models.DateTimeField()
    ends_at=models.DateTimeField()
    capacity=models.PositiveIntegerField()
    state=models.CharField(max_length=12,default='proposed')
    revision=models.PositiveIntegerField(default=1)
    checkin_token=models.CharField(max_length=32,blank=True,default='')
    campaign=models.ForeignKey(GrowthCampaignM03,on_delete=models.SET_NULL,null=True,blank=True,related_name='outreach_events')
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='+')
    review_reason=models.CharField(max_length=240,blank=True)
    reviewed_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(scope__in=['campus','department'],kind__in=['orientation','academic_advocacy','exam_preparation','outreach'],state__in=['proposed','approved','rejected','cancelled']),name='m48c_outreach_choices'),models.CheckConstraint(condition=models.Q(ends_at__gt=models.F('starts_at'),capacity__gte=1,capacity__lte=1000),name='m48c_outreach_bounds'),models.CheckConstraint(condition=models.Q(state='approved') & ~models.Q(checkin_token='') | (~models.Q(state='approved') & models.Q(checkin_token='')),name='m48c_outreach_token')]
        indexes=[models.Index(fields=['state','ends_at'],name='m48c_outreach_state_end')]


class CommunityOutreachAttendanceM48C(models.Model):
    """Code-confirmed voluntary check-in; not verified physical presence or acquisition."""
    event=models.ForeignKey(CommunityOutreachEventM48C,on_delete=models.CASCADE,related_name='attendance')
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='+')
    consent_sha256=models.CharField(max_length=64)
    recorded_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['event','user'],name='m48c_outreach_attendance_once')]


class RewardEvidenceCaptureAttemptM13(models.Model):
    PROVIDERS=(('paystack','Paystack'),('google','Google Play'),('opay','OPay'))
    STATES=(('pending','Pending'),('review','Review'),('captured','Captured'))
    provider=models.CharField(max_length=12,choices=PROVIDERS)
    settlement_id=models.PositiveBigIntegerField()
    state=models.CharField(max_length=12,choices=STATES,default='pending')
    attempts=models.PositiveSmallIntegerField(default=0)
    last_attempt_at=models.DateTimeField(null=True,blank=True,db_index=True)
    reason=models.CharField(max_length=240,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['provider','settlement_id'],name='m13_reward_capture_unique'),
                     models.CheckConstraint(condition=models.Q(settlement_id__gt=0),name='m13_reward_capture_settlement_positive')]
        indexes=[models.Index(fields=['state','last_attempt_at'],name='m13_capture_retry_idx')]


class SettledPaymentEvidenceM13(models.Model):
    """Immutable exact settlement snapshot; not an accrual or wallet balance."""
    provider=models.CharField(max_length=12)
    source_id=models.PositiveBigIntegerField()
    settlement_id=models.PositiveBigIntegerField()
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    gross_kobo=models.PositiveBigIntegerField()
    net_kobo=models.PositiveBigIntegerField()
    service_start=models.DateTimeField()
    service_end=models.DateTimeField()
    bank_at=models.DateTimeField()
    # Campus attribution is snapshotted only when verified membership predates
    # the paid service interval. Later membership edits never rewrite history.
    university=models.ForeignKey('cwic.University',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    membership_verified_at=models.DateTimeField(null=True,blank=True)
    campus_attribution_verified=models.BooleanField(default=False)
    captured_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['provider','source_id'],name='m13_evidence_once'),models.CheckConstraint(condition=models.Q(provider__in=['paystack','google','opay']),name='m13_known_provider'),models.CheckConstraint(condition=models.Q(net_kobo__gt=0,net_kobo__lte=models.F('gross_kobo'),service_end__gt=models.F('service_start')),name='m13_evidence_bounds')]


class ReferralPolicyBindingM13(models.Model):
    """Prospective registration-time policy evidence. No cash entitlement by itself."""
    attribution=models.OneToOneField(StudentReferralAttribution,on_delete=models.PROTECT,related_name='policy_binding_m13')
    appointment=models.ForeignKey(AmbassadorAppointmentM12,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    policy=models.ForeignKey(BusinessPolicyM09,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    kind=models.CharField(max_length=12)
    configuration=models.JSONField()
    bound_at=models.DateTimeField()
    personal_activation=models.ForeignKey('PersonalPolicyActivationM13',null=True,blank=True,on_delete=models.PROTECT,related_name='+',editable=False)
    class Meta:
        constraints=[models.CheckConstraint(condition=(models.Q(kind='ordinary',appointment__isnull=True,policy__isnull=True)|models.Q(kind='ambassador',appointment__isnull=False,policy__isnull=False)),name='m13_binding_identity')]


class WithdrawalMinimumActivationM14(models.Model):
    """Explicit owner publication of the withdrawal component of a policy revision."""
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    minimum_kobo=models.PositiveBigIntegerField()
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    activated_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(minimum_kobo__gte=1,minimum_kobo__lte=1000000000),name='m14_minimum_activation_bounds')]


class AmbassadorServicePeriodM12(models.Model):
    """Prospective service interval. Never infer pre-migration history."""
    appointment=models.ForeignKey(AmbassadorAppointmentM12,on_delete=models.PROTECT,related_name='service_periods')
    starts_at=models.DateTimeField()
    expires_at=models.DateTimeField()
    closed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(expires_at__gt=models.F('starts_at')),name='m12_period_positive'),models.CheckConstraint(condition=models.Q(closed_at__isnull=True)|models.Q(closed_at__gte=models.F('starts_at'),closed_at__lte=models.F('expires_at')),name='m12_period_close_bounds'),models.UniqueConstraint(fields=['appointment'],condition=models.Q(closed_at__isnull=True),name='m12_period_open_once')]


class AmbassadorRosterChangeM12(models.Model):
    previous=models.OneToOneField(AmbassadorAppointmentM12,on_delete=models.PROTECT,related_name='roster_successor')
    successor=models.OneToOneField(AmbassadorAppointmentM12,on_delete=models.PROTECT,related_name='roster_predecessor')
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    kind=models.CharField(max_length=12)
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(kind__in=['transfer','replacement']),name='m12_roster_change_kind')]


class CommercialAgreementM15(models.Model):
    """Reviewed single-delivery NGN contract; terms are frozen at signing."""
    lead=models.OneToOneField(CommercialLeadM15,on_delete=models.PROTECT,related_name='signed_agreement')
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    amount_kobo=models.PositiveBigIntegerField()
    rate_bps=models.PositiveIntegerField()
    contract_sha256=models.CharField(max_length=64,unique=True)
    signed_at=models.DateTimeField()
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0,rate_bps__lte=10000),name='m15_signed_amount_bounds')]


class CommercialSettlementM15(models.Model):
    """One exact collection allocation under a signed agreement; a batch may share its bank movement."""
    agreement=models.ForeignKey(CommercialAgreementM15,on_delete=models.PROTECT,related_name='settlements')
    movement=models.ForeignKey('cwic.BankMovement055m',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    zero_advance=models.OneToOneField('cwic.DomainEvent',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    tax_movement=models.OneToOneField('cwic.BankMovement055m',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    direct_cost_movement=models.OneToOneField('cwic.BankMovement055m',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    delivery_sha256=models.CharField(max_length=64,unique=True)
    amount_kobo=models.PositiveBigIntegerField()
    tax_kobo=models.PositiveBigIntegerField(default=0)
    direct_cost_kobo=models.PositiveBigIntegerField(default=0)
    eligible_net_kobo=models.PositiveBigIntegerField(default=0)
    commission_kobo=models.PositiveBigIntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0,tax_kobo__lte=models.F('amount_kobo'),direct_cost_kobo__lte=models.F('amount_kobo'),eligible_net_kobo__lte=models.F('amount_kobo'),commission_kobo__lte=models.F('eligible_net_kobo')),name='m15_collected_amount_bounds'),models.UniqueConstraint(fields=['agreement','movement'],name='m15_agreement_movement_once'),models.CheckConstraint(condition=(models.Q(movement__isnull=False,zero_advance__isnull=True)|models.Q(movement__isnull=True,zero_advance__isnull=False)),name='m15_collection_exact_source_r87')]


class CommercialRefundM15(models.Model):
    settlement=models.ForeignKey(CommercialSettlementM15,on_delete=models.PROTECT,related_name='refunds')
    movement=models.ForeignKey('cwic.BankMovement055m',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    zero_batch=models.ForeignKey('cwic.DomainEvent',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    amount_kobo=models.PositiveBigIntegerField()
    commission_reversed_kobo=models.PositiveBigIntegerField()
    provider_case=models.ForeignKey('cwic.ProviderCase055l',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0,commission_reversed_kobo__lte=models.F('amount_kobo')),name='m15_refund_amount_bounds'),models.UniqueConstraint(fields=['settlement','movement'],condition=models.Q(provider_case__isnull=True),name='m15_refund_legacy_movement_once'),models.UniqueConstraint(fields=['settlement','movement','provider_case'],condition=models.Q(provider_case__isnull=False),name='m15_refund_case_movement_once'),models.CheckConstraint(condition=(models.Q(movement__isnull=False,zero_batch__isnull=True)|models.Q(movement__isnull=True,zero_batch__isnull=False,provider_case__isnull=False)),name='m15_refund_exact_source_r86'),models.UniqueConstraint(fields=['settlement','zero_batch','provider_case'],condition=models.Q(zero_batch__isnull=False),name='m15_refund_zero_case_r86')]


class ScheduledFeatureChangeM11(models.Model):
    """Versioned pending change to an existing restrictive feature switch."""
    feature=models.CharField(max_length=40)
    university=models.ForeignKey('cwic.University',null=True,blank=True,on_delete=models.PROTECT)
    enabled=models.BooleanField()
    expected_marker=models.CharField(max_length=80,blank=True)
    effective_at=models.DateTimeField(db_index=True)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    state=models.CharField(max_length=12,default='pending',db_index=True)
    created_at=models.DateTimeField(auto_now_add=True)
    resolved_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(state__in=['pending','applied','cancelled','stale']),name='m11_schedule_state'),models.UniqueConstraint(fields=['feature'],condition=models.Q(university__isnull=True,state='pending'),name='m11_pending_global_once'),models.UniqueConstraint(fields=['feature','university'],condition=models.Q(university__isnull=False,state='pending'),name='m11_pending_scope_once')]


class PersonalPolicyActivationM13(models.Model):
    """Explicit prospective activation of the personal commission component only."""
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    activated_at=models.DateTimeField(auto_now_add=True)


class RewardProgrammeActivationM14(models.Model):
    """Owner-published, version-bound activation for each financial programme."""
    PROGRAMMES=[('achievement','Annual achievement bonuses'),('campus','Monthly campus sharing'),
                ('profit','Annual founding profit sharing'),('personal_ledger','Personal commission liability ledger'),
                ('unified_withdrawals','Unified reward withdrawals')]
    programme=models.CharField(max_length=24,choices=PROGRAMMES)
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    enabled=models.BooleanField(default=True)
    effective_at=models.DateTimeField(db_index=True)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes=[models.Index(fields=['programme','effective_at','-id'],name='m14_reward_activation')]


class RewardLedgerEntryM14(models.Model):
    """Append-only earned reward liability. One source key can be booked once."""
    CATEGORIES=[('personal_commission','Personal subscription commission'),('achievement_bonus','Annual achievement bonus'),
                ('campus_revenue','Monthly campus revenue share'),('commercial_commission','Commercial commission'),
                ('annual_profit_share','Annual founding profit share'),('university_month_profit','Monthly university eligible profit share')]
    category=models.CharField(max_length=24,choices=CATEGORIES)
    beneficiary=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='reward_ledger_m14')
    source_key=models.CharField(max_length=180,unique=True)
    source_type=models.CharField(max_length=40)
    source_id=models.PositiveBigIntegerField()
    amount_kobo=models.PositiveBigIntegerField()
    policy=models.ForeignKey(BusinessPolicyM09,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    appointment=models.ForeignKey(AmbassadorAppointmentM12,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    university=models.ForeignKey('cwic.University',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    window_start=models.DateTimeField(null=True,blank=True)
    window_end=models.DateTimeField(null=True,blank=True)
    journal_entry=models.ForeignKey('cwic.JournalEntry',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    cash_eligible=models.BooleanField(default=False)
    metadata=models.JSONField(default=dict)
    last_reconciled_at=models.DateTimeField(null=True,blank=True,db_index=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='m14_reward_positive'),
                     models.CheckConstraint(condition=models.Q(category__in=['personal_commission','achievement_bonus','campus_revenue','commercial_commission','annual_profit_share','university_month_profit']),name='m14_reward_category')]
        indexes=[models.Index(fields=['beneficiary','category','created_at'],name='m14_reward_beneficiary')]


class ListingCommissionPolicyM26A(models.Model):
    """Prospective, owner-versioned LC02 fixed listing commission terms."""
    initial_kobo=models.PositiveBigIntegerField(default=200000)
    renewal_kobo=models.PositiveBigIntegerField(default=100000)
    renewal_limit=models.PositiveSmallIntegerField(default=4)
    effective_at=models.DateTimeField(db_index=True)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[
            models.CheckConstraint(condition=models.Q(renewal_limit__lte=120),name='m26a_listing_renewal_cap'),
            models.CheckConstraint(condition=models.Q(initial_kobo__lte=1000000000),name='m26a_listing_initial_bound'),
            models.CheckConstraint(condition=models.Q(renewal_kobo__lte=1000000000),name='m26a_listing_renewal_bound'),
        ]
        indexes=[models.Index(fields=['effective_at','-id'],name='m26a_listing_policy_eff')]


class BusinessAcquisitionM26A(models.Model):
    """One owner-verified genuine business identity and its acquiring ambassador."""
    business_identity_digest=models.CharField(max_length=64,unique=True)
    appointment=models.ForeignKey(AmbassadorAppointmentM12,on_delete=models.PROTECT,related_name='business_acquisitions_m26a')
    source_lead=models.OneToOneField(CommercialLeadM15,on_delete=models.PROTECT,related_name='business_acquisition_m26a')
    verification_evidence_sha256=models.CharField(max_length=64)
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    approved_at=models.DateTimeField()
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes=[models.Index(fields=['appointment','created_at'],name='m26a_acq_appointment')]


class BusinessAcquisitionAccountM26A(models.Model):
    """Owner-verified advertiser account alias; aliases cannot reset a business commission sequence."""
    acquisition=models.ForeignKey(BusinessAcquisitionM26A,on_delete=models.PROTECT,related_name='accounts')
    advertiser=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='business_acquisition_account_m26a')
    verification_evidence_sha256=models.CharField(max_length=64)
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes=[models.Index(fields=['acquisition','created_at'],name='m26a_acq_accounts')]


class BusinessCampaignCommissionClaimM26A(models.Model):
    """Immutable per-campaign commission claim, including historical zero-value UAD02 first-payment anchors."""
    PRODUCT_TYPES=[('listing','LC02 business/event listing'),('university_ad','UAD02 university-targeted advertising')]
    REASONS=[('initial','Initial qualifying payment'),('renewal','Qualifying renewal'),('window_expired','Renewal outside UAD02 window'),('cap_exhausted','LC02 renewal cap exhausted')]
    acquisition=models.ForeignKey(BusinessAcquisitionM26A,on_delete=models.PROTECT,related_name='commission_claims')
    campaign_identity=models.CharField(max_length=32,unique=True)
    campaign_event_id=models.PositiveBigIntegerField(unique=True)
    product_type=models.CharField(max_length=20,choices=PRODUCT_TYPES)
    ordinal=models.PositiveSmallIntegerField()
    gross_kobo=models.PositiveBigIntegerField()
    commission_kobo=models.PositiveBigIntegerField(default=0)
    settled_at=models.DateTimeField()
    window_start=models.DateTimeField(null=True,blank=True)
    window_end=models.DateTimeField(null=True,blank=True)
    listing_policy=models.ForeignKey(ListingCommissionPolicyM26A,null=True,blank=True,on_delete=models.PROTECT,related_name='claims')
    ledger_entry=models.OneToOneField(RewardLedgerEntryM14,null=True,blank=True,on_delete=models.PROTECT,related_name='m26a_campaign_claim')
    reason=models.CharField(max_length=24,choices=REASONS)
    metadata=models.JSONField(default=dict)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes=[models.Index(fields=['acquisition','settled_at'],name='m26a_claim_acq_date')]
        constraints=[
            models.UniqueConstraint(fields=['acquisition','product_type','ordinal'],name='m26a_acq_product_ordinal'),
            models.CheckConstraint(condition=models.Q(ordinal__gte=1),name='m26a_claim_ordinal_positive'),
            models.CheckConstraint(condition=models.Q(gross_kobo__gt=0),name='m26a_claim_gross_positive'),
            models.CheckConstraint(condition=models.Q(commission_kobo__lte=models.F('gross_kobo')),name='m26a_claim_commission_bound'),
            models.CheckConstraint(condition=(models.Q(product_type='listing',listing_policy__isnull=False,window_start__isnull=True,window_end__isnull=True)|(models.Q(product_type='university_ad',listing_policy__isnull=True,window_start__isnull=False,window_end__gt=models.F('window_start'))|models.Q(product_type='university_ad',listing_policy__isnull=True,window_start__isnull=True,window_end__isnull=True))),name='m26a_claim_policy_window'),
        ]


class RewardLedgerReversalM14(models.Model):
    """Append-only reversal against an earned reward; never edits the accrual."""
    entry=models.ForeignKey(RewardLedgerEntryM14,on_delete=models.PROTECT,related_name='reversals')
    source_key=models.CharField(max_length=180,unique=True)
    amount_kobo=models.PositiveBigIntegerField()
    # Portion of this reversal that exceeds the remaining unpaid payable and
    # therefore creates a recoverable receivable from a previously paid reward.
    receivable_kobo=models.PositiveBigIntegerField(default=0)
    reason=models.CharField(max_length=240)
    journal_entry=models.ForeignKey('cwic.JournalEntry',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    recovery_required=models.BooleanField(default=False)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='m14_reward_reversal_positive')]


class RewardWithdrawalAllocationM14(models.Model):
    """Maps an existing student withdrawal to exact reward-liability sources."""
    withdrawal=models.ForeignKey(StudentWithdrawalM01,on_delete=models.PROTECT,related_name='reward_allocations_m14')
    entry=models.ForeignKey(RewardLedgerEntryM14,on_delete=models.PROTECT,related_name='withdrawal_allocations')
    amount_kobo=models.PositiveBigIntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['withdrawal','entry'],name='m14_withdrawal_entry_once'),
                     models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='m14_withdrawal_allocation_positive')]


class RewardReviewCaseM14(models.Model):
    """Fail-closed exception when a reversal conflicts with reserved or paid cash."""
    beneficiary=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    entry=models.ForeignKey(RewardLedgerEntryM14,on_delete=models.PROTECT,related_name='review_cases')
    source_key=models.CharField(max_length=180,unique=True)
    reason=models.CharField(max_length=240)
    state=models.CharField(max_length=12,default='open')
    resolution=models.CharField(max_length=240,blank=True)
    resolved_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    resolved_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(state__in=['open','resolved']),name='m14_review_case_state')]


class RewardEvidenceProcessingM14(models.Model):
    evidence=models.OneToOneField(SettledPaymentEvidenceM13,on_delete=models.PROTECT,related_name='reward_processing')
    state=models.CharField(max_length=12,default='pending')
    details=models.JSONField(default=dict)
    reason=models.CharField(max_length=240,blank=True)
    attempts=models.PositiveSmallIntegerField(default=0)
    last_attempt_at=models.DateTimeField(null=True,blank=True,db_index=True)
    processed_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(state__in=['pending','processed','review']),name='m14_evidence_processing_state')]


class AchievementSubscriberCreditM14(models.Model):
    """One new paid subscriber credit per ambassador and programme window."""
    appointment=models.ForeignKey(AmbassadorAppointmentM12,on_delete=models.PROTECT,related_name='achievement_credits_m14')
    referred_user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    evidence=models.ForeignKey(SettledPaymentEvidenceM13,on_delete=models.PROTECT,related_name='+')
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    activation=models.ForeignKey(RewardProgrammeActivationM14,on_delete=models.PROTECT,related_name='+')
    window_start=models.DateTimeField()
    window_end=models.DateTimeField()
    state=models.CharField(max_length=12,default='valid')
    refund_checked_at=models.DateTimeField(null=True,blank=True,db_index=True)
    created_at=models.DateTimeField(auto_now_add=True)
    reversed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['appointment','referred_user','window_start'],name='m14_achievement_subscriber_once'),
                     models.CheckConstraint(condition=models.Q(state__in=['valid','reversed']),name='m14_achievement_credit_state'),
                     models.CheckConstraint(condition=models.Q(window_end__gt=models.F('window_start')),name='m14_achievement_window')]


class CampusRevenueBatchM14(models.Model):
    """Frozen university attribution and role allocation for one exact settlement row."""
    evidence=models.OneToOneField(SettledPaymentEvidenceM13,on_delete=models.PROTECT,related_name='campus_reward_batch')
    university=models.ForeignKey('cwic.University',on_delete=models.PROTECT,related_name='+')
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    net_kobo=models.PositiveBigIntegerField()
    pool_kobo=models.PositiveBigIntegerField()
    unallocated_kobo=models.PositiveBigIntegerField(default=0)
    allocations=models.JSONField(default=list)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(net_kobo__gt=0,pool_kobo__lte=models.F('net_kobo'),unallocated_kobo__lte=models.F('pool_kobo')),name='m14_campus_batch_bounds')]


class AnnualProfitShareCloseM14(models.Model):
    """Closed-period 7.5% pool; no beneficiary allocation until owner approves it."""
    period_start=models.DateTimeField()
    period_end=models.DateTimeField()
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    eligible_profit_kobo=models.BigIntegerField()
    reserve_kobo=models.PositiveBigIntegerField()
    pool_kobo=models.PositiveBigIntegerField()
    state=models.CharField(max_length=12,default='prepared')
    evidence_sha256=models.CharField(max_length=64)
    journal_entry=models.ForeignKey('cwic.JournalEntry',null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    prepared_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    approved_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['period_start','period_end'],name='m14_profit_period_once'),
                     models.CheckConstraint(condition=models.Q(period_end__gt=models.F('period_start')),name='m14_profit_period_bounds'),
                     models.CheckConstraint(condition=models.Q(state__in=['prepared','approved','allocated','void']),name='m14_profit_close_state')]


class AnnualProfitShareAllocationM14(models.Model):
    close=models.ForeignKey(AnnualProfitShareCloseM14,on_delete=models.PROTECT,related_name='allocations')
    appointment=models.ForeignKey(AmbassadorAppointmentM12,on_delete=models.PROTECT,related_name='+')
    beneficiary=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    amount_kobo=models.PositiveBigIntegerField()
    ledger_entry=models.OneToOneField(RewardLedgerEntryM14,on_delete=models.PROTECT,related_name='+')
    allocated_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['close','appointment'],name='m14_profit_appointment_once'),
                     models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='m14_profit_allocation_positive')]


class RewardRecoveryM14(models.Model):
    """Bank-evidenced partial/full return with exact source allocation."""
    withdrawal=models.ForeignKey(StudentWithdrawalM01,on_delete=models.PROTECT,related_name='reward_recoveries_m14')
    movement=models.OneToOneField('cwic.BankMovement055m',on_delete=models.PROTECT,related_name='+')
    amount_kobo=models.PositiveBigIntegerField()
    allocations=models.JSONField(default=list)
    legacy_kobo=models.PositiveBigIntegerField(default=0)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='m14_reward_recovery_positive'),
                     models.CheckConstraint(condition=models.Q(legacy_kobo__lte=models.F('amount_kobo')),name='m14_recovery_legacy_bound')]


class BusinessPolicySyncM09(models.Model):
    """Durable per-consumer acknowledgement for one immutable business policy."""
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='consumer_syncs')
    consumer=models.CharField(max_length=24)
    configuration_sha256=models.CharField(max_length=64)
    projection_sha256=models.CharField(max_length=64,blank=True)
    state=models.CharField(max_length=12,default='pending',db_index=True)
    attempts=models.PositiveSmallIntegerField(default=0)
    last_error=models.CharField(max_length=120,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    synced_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['policy','consumer'],name='m09_policy_consumer_once'),models.CheckConstraint(condition=models.Q(state__in=['pending','synced','review']),name='m09_policy_sync_state')]
        indexes=[models.Index(fields=['state','created_at'],name='m09_policy_sync_pending')]


class ProviderPriceChangeM10(models.Model):
    """Owner-requested provider price write with readback; planning never changes checkout."""
    PROVIDERS=(('google','Google Play'),('paystack','Paystack'))
    STATES=(('prepared','Prepared'),('applying','Applying'),('confirmed','Confirmed'),('review','Review'),('failed','Failed'),('migration_requested','Legacy cohort migration requested'))
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='provider_price_changes')
    provider=models.CharField(max_length=12,choices=PROVIDERS)
    state=models.CharField(max_length=24,choices=STATES,default='prepared',db_index=True)
    requested_intro_kobo=models.PositiveBigIntegerField()
    requested_monthly_kobo=models.PositiveBigIntegerField()
    before_snapshot=models.JSONField(default=dict)
    after_snapshot=models.JSONField(default=dict)
    provider_response_sha256=models.CharField(max_length=64,blank=True)
    readback_sha256=models.CharField(max_length=64,blank=True)
    reason=models.CharField(max_length=240)
    error_class=models.CharField(max_length=100,blank=True)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    applied_at=models.DateTimeField(null=True,blank=True)
    verified_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['policy','provider'],name='m10_provider_policy_once'),models.CheckConstraint(condition=models.Q(requested_intro_kobo__gt=0,requested_monthly_kobo__gt=0,requested_intro_kobo__lte=models.F('requested_monthly_kobo')),name='m10_price_bounds'),models.CheckConstraint(condition=models.Q(state__in=['prepared','applying','confirmed','review','failed','migration_requested']),name='m10_price_state')]
        indexes=[models.Index(fields=['provider','state','created_at'],name='m10_provider_price_state')]


class CommercialPromotionM15(models.Model):
    """Budget-controlled Paystack web checkout promotion; Google Play discounts use Play offers."""
    STATES=(('draft','Draft'),('active','Active'),('paused','Paused'),('ended','Ended'))
    code=models.CharField(max_length=32,unique=True)
    title=models.CharField(max_length=120)
    policy=models.ForeignKey(BusinessPolicyM09,on_delete=models.PROTECT,related_name='+')
    discount_bps=models.PositiveSmallIntegerField(default=0)
    fixed_discount_kobo=models.PositiveBigIntegerField(default=0)
    budget_kobo=models.PositiveBigIntegerField()
    reserved_kobo=models.PositiveBigIntegerField(default=0)
    spent_kobo=models.PositiveBigIntegerField(default=0)
    max_redemptions=models.PositiveIntegerField(default=1)
    max_per_user=models.PositiveSmallIntegerField(default=1)
    starts_at=models.DateTimeField()
    ends_at=models.DateTimeField()
    state=models.CharField(max_length=12,choices=STATES,default='draft',db_index=True)
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(discount_bps__lte=10000),name='m15_promo_bps_bounds'),models.CheckConstraint(condition=models.Q(max_redemptions__gt=0,max_per_user__gt=0),name='m15_promo_count_bounds'),models.CheckConstraint(condition=models.Q(ends_at__gt=models.F('starts_at')),name='m15_promo_window'),models.CheckConstraint(condition=models.Q(spent_kobo__lte=models.F('budget_kobo'),reserved_kobo__lte=models.F('budget_kobo')),name='m15_promo_budget_bounds'),models.CheckConstraint(condition=models.Q(state__in=['draft','active','paused','ended']),name='m15_promo_state')]
        indexes=[models.Index(fields=['state','starts_at','ends_at'],name='m15_promo_live_idx')]


class CommercialPromotionRedemptionM15(models.Model):
    STATES=(('reserved','Reserved'),('settled','Settled'),('released','Released'),('reversed','Reversed'),('review','Review'))
    campaign=models.ForeignKey(CommercialPromotionM15,on_delete=models.PROTECT,related_name='redemptions')
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
    payment=models.OneToOneField(SubscriptionPayment,null=True,blank=True,on_delete=models.PROTECT,related_name='+')
    reference=models.CharField(max_length=120,unique=True)
    base_amount_kobo=models.PositiveBigIntegerField()
    discount_kobo=models.PositiveBigIntegerField()
    charged_amount_kobo=models.PositiveBigIntegerField()
    reversed_kobo=models.PositiveBigIntegerField(default=0)
    state=models.CharField(max_length=12,choices=STATES,default='reserved',db_index=True)
    expires_at=models.DateTimeField()
    created_at=models.DateTimeField(auto_now_add=True)
    settled_at=models.DateTimeField(null=True,blank=True)
    last_reconciled_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(base_amount_kobo__gt=0,discount_kobo__gt=0,discount_kobo__lt=models.F('base_amount_kobo'),charged_amount_kobo__gt=0),name='m15_promo_redemption_amounts'),models.CheckConstraint(condition=models.Q(reversed_kobo__lte=models.F('discount_kobo')),name='m15_promo_reversal_bound'),models.CheckConstraint(condition=models.Q(state__in=['reserved','settled','released','reversed','review']),name='m15_promo_redemption_state')]
        indexes=[models.Index(fields=['state','expires_at'],name='m15_promo_reserved_idx')]


class ProviderHistoryScanM13(models.Model):
    """Bounded Paystack history-discovery cursor for one live recurring agreement."""
    renewal=models.OneToOneField(CommerceRenewalM01,on_delete=models.PROTECT,related_name='history_scan')
    next_page=models.PositiveIntegerField(default=1)
    state=models.CharField(max_length=12,default='active',db_index=True)
    last_error=models.CharField(max_length=100,blank=True)
    last_scanned_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(next_page__gt=0),name='m13_history_page_positive'),models.CheckConstraint(condition=models.Q(state__in=['active','review','complete']),name='m13_history_scan_state')]
        indexes=[models.Index(fields=['state','updated_at'],name='m13_history_scan_state_idx')]


class ProviderHistoryObservationM13(models.Model):
    """Sanitized provider-side transaction not yet represented by local invoice/payment evidence."""
    STATES=(('review','Review'),('imported','Invoice queued for verification'),('ignored','Already represented'))
    renewal=models.ForeignKey(CommerceRenewalM01,on_delete=models.PROTECT,related_name='history_observations')
    provider=models.CharField(max_length=12,default='paystack')
    external_reference=models.CharField(max_length=120)
    amount_kobo=models.PositiveBigIntegerField(default=0)
    provider_paid_at=models.DateTimeField(null=True,blank=True)
    customer_sha256=models.CharField(max_length=64)
    plan_sha256=models.CharField(max_length=64)
    snapshot_sha256=models.CharField(max_length=64)
    invoice_sha256=models.CharField(max_length=64,blank=True)
    state=models.CharField(max_length=12,choices=STATES,default='review',db_index=True)
    reason=models.CharField(max_length=120)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['provider','external_reference'],name='m13_history_ref_once'),models.CheckConstraint(condition=models.Q(state__in=['review','imported','ignored']),name='m13_history_observation_state')]
        indexes=[models.Index(fields=['state','created_at'],name='m13_history_obs_state_idx')]


class LegacyMobileSession(models.Model):
    """Revocable non-device-bound compatibility session; no raw tokens stored."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='legacy_mobile_sessions')
    refresh_digest = models.CharField(max_length=64)
    password_marker = models.CharField(max_length=64)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AcademicQuotaPolicyM24(models.Model):
    configuration = models.JSONField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    reason = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)


class AcademicUsageM24(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='academic_usage_m24')
    feature = models.CharField(max_length=40)
    window_start = models.DateField()
    operation = models.CharField(max_length=64)
    amount = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','feature','operation'],name='m24_usage_operation_once')]
        indexes = [models.Index(fields=['user','feature','window_start'],name='m24_usage_window_idx')]


class AIQuotaBucketM25B(models.Model):
    """Compact fixed-window Campus AI quota counter with bounded request hashes."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_quota_buckets_m25b')
    kind = models.CharField(max_length=24)
    window_start = models.DateField()
    used = models.PositiveSmallIntegerField(default=0)
    request_hashes = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user','kind','window_start'], name='m25b_ai_quota_bucket_once'),
            models.CheckConstraint(condition=models.Q(kind__in=['core_daily','generation_daily','generation_monthly']), name='m25b_ai_quota_kind'),
            models.CheckConstraint(condition=(models.Q(kind='core_daily', used__lte=500) | (~models.Q(kind='core_daily') & models.Q(used__lte=200))), name='m25b_ai_quota_used_bound'),
        ]


class ProviderCreditMonthR94(models.Model):
    """Month-specific owner-attested free-credit allowance; no automatic renewal."""
    provider = models.CharField(max_length=24)
    month = models.DateField()
    daily_limit = models.PositiveIntegerField()
    monthly_limit = models.PositiveIntegerField()
    consumed = models.PositiveIntegerField(default=0)
    enabled = models.BooleanField(default=False)
    zero_charge = models.BooleanField(default=False)
    evidence = models.CharField(max_length=240)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['provider','month'], name='r94_provider_month_once')]


class ProviderCreditDayR94(models.Model):
    month = models.ForeignKey(ProviderCreditMonthR94, on_delete=models.PROTECT, related_name='days')
    day = models.DateField()
    consumed = models.PositiveIntegerField(default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['month','day'], name='r94_provider_day_once')]


class AuthThrottleBucketR95(models.Model):
    """Short-lived HMAC-keyed authentication counter or rolling window."""
    key = models.CharField(max_length=64, primary_key=True, serialize=False)
    expires_at = models.DateTimeField(db_index=True)
    count = models.PositiveIntegerField(default=0)
    events = models.JSONField(default=list)


class InfrastructureObservationR96(models.Model):
    """Owner-attested invoice/commitment snapshot, not a payment or ledger entry."""
    month = models.DateField(db_index=True)
    observed_at = models.DateTimeField(db_index=True)
    actual_kobo = models.PositiveBigIntegerField()
    committed_kobo = models.PositiveBigIntegerField()
    reserved_kobo = models.PositiveBigIntegerField()
    projected_kobo = models.PositiveBigIntegerField()
    reconciliation_r112 = models.JSONField(null=True, default=None, editable=False)
    evidence = models.CharField(max_length=240)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=['month','-observed_at','-id'],name='r96_infra_latest_idx')]


class ProviderObservationR96(models.Model):
    """Append-only observation: never refund attempts, restore credit or grant paid use."""
    allowance = models.ForeignKey(ProviderCreditMonthR94,on_delete=models.PROTECT,related_name='observations_r96')
    observed_at = models.DateTimeField()
    remaining_credits = models.PositiveIntegerField()
    local_consumed = models.PositiveIntegerField()
    effective_limit = models.PositiveIntegerField()
    hard_cap_confirmed = models.BooleanField(default=False)
    evidence = models.CharField(max_length=240)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=['allowance','-observed_at','-id'],name='r96_provider_latest_idx')]


class InfrastructureGateR97(models.Model):
    """Single DB write-lock anchor for infrastructure authorization decisions."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    version = models.PositiveBigIntegerField(default=0)


class InfrastructureReservationR97(models.Model):
    """Evidence of an already-authorized infrastructure obligation; never a payment instruction."""
    key = models.CharField(max_length=80, primary_key=True)
    month = models.DateField(db_index=True)
    amount_kobo = models.PositiveBigIntegerField()
    purpose = models.CharField(max_length=120)
    evidence = models.CharField(max_length=240)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    state = models.CharField(max_length=12, default='pending')
    settled_kobo = models.PositiveBigIntegerField(null=True)
    settlement_evidence = models.CharField(max_length=240,blank=True)
    settled_at = models.DateTimeField(null=True)
    settled_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,related_name='+')
    class Meta:
        indexes = [models.Index(fields=['state','month'],name='r97_infra_state_month_idx')]
        constraints = [models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name='r97_infra_positive'),
            models.CheckConstraint(condition=models.Q(state='pending',settled_kobo__isnull=True,settled_at__isnull=True)|models.Q(state='settled',settled_kobo__isnull=False,settled_at__isnull=False),name='r97_infra_state_valid')]


class AcademicOfflineGrantR99(models.Model):
    """A prepaid private academic allowance; no financial or achievement value."""
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='+')
    feature=models.CharField(max_length=40)
    operation=models.CharField(max_length=36)
    window_start=models.DateField()
    device_key_id=models.CharField(max_length=64)
    amount=models.PositiveIntegerField()
    certificate=models.TextField(editable=False)
    reported_spent=models.PositiveIntegerField(default=0,editable=False)
    expires_at=models.DateTimeField(db_index=True)
    entitlement_version=models.PositiveBigIntegerField()
    policy_revision=models.PositiveBigIntegerField()
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','feature','window_start','operation'],name='r99_offline_grant_once')]
