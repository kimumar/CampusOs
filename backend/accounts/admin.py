from django.contrib import admin
admin.site.index_template = "admin/campusos_index.html"
admin.site.site_header = "Campus Walk Administration"
admin.site.site_title = "Campus Walk"
admin.site.index_title = "Manage Campus Walk"
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError

def owner_admin_permission(request):
    """Django Admin is an owner-only operational surface (R159 STAFF03)."""
    user = request.user
    return bool(user.is_authenticated and user.is_active and user.is_staff and user.is_superuser)


class RateLimitedAdminAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise self.get_invalid_login_error()

    def clean(self):
        from .auth_throttles import browser_admit, LoginIPThrottle, password_verified
        from .auth_input_r106 import email_value,password_value
        email=email_value(self.cleaned_data.get('username'))
        password=self.cleaned_data.get('password')
        if not email or not password_value(password):
            raise self.get_invalid_login_error()
        adapter,wait=browser_admit(self.request,LoginIPThrottle,email=email,password=True)
        if wait:raise ValidationError('Too many attempts. Please retry later.',code='rate_limited')
        self.cleaned_data["username"]=email
        data=super().clean()
        if self.get_user():password_verified(adapter)
        return data

admin.site.login_form=RateLimitedAdminAuthenticationForm
# Deny existing staff sessions too, including direct model, bulk and password-change routes.
admin.site.has_permission=owner_admin_permission
from django.contrib.auth.admin import UserAdmin
from .models import (StudentUser, StudentProfile, ReferralPartner, PartnerReferralCode,
                     ReferralAttribution, SubscriptionPayment, ReferralReward,
                     CampusBusinessSettings)
from .subscription_service import verify_recorded_payment

class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    extra = 0

@admin.register(StudentUser)
class StudentUserAdmin(UserAdmin):
    model = StudentUser
    ordering = ("email",)
    list_display = ("email", "email_verified", "trial_started_at", "paid_until", "complimentary_lifetime", "complimentary_until", "effective_academic_access", "is_staff", "is_active")
    list_filter = ("email_verified", "is_staff", "is_active")
    search_fields = ("email",)
    readonly_fields = ("id", "last_login", "date_joined", "trial_started_at", "complimentary_until")
    fieldsets = ((None, {"fields": ("email", "password")}), ("Access", {"fields": ("email_verified", "trial_started_at", "trial_duration_days", "trial_expires_at", "paid_until", "complimentary_until", "complimentary_lifetime", "complimentary_reason", "is_active")}), ("Permissions", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")}), ("Audit", {"fields": ("id", "last_login", "date_joined")}))
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2", "is_staff", "is_active")}),)
    inlines = (StudentProfileInline,)
    @admin.action(description="Revoke selected complimentary passes", permissions=["change"])
    def revoke_complimentary(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request,"Owner authorization required",level="error");return
        from .complimentary055j import set_pass
        for pk in queryset.values_list("pk",flat=True).iterator(chunk_size=100):set_pass(request.user,pk,granted=False)
        self.message_user(request,"Selected complimentary passes revoked; paid subscription and trial dates preserved.")

    actions=("revoke_complimentary",)

    def save_model(self, request, obj, form, change):
        # All new complimentary passes are indefinite. Clear the legacy timed
        # field when explicitly granting or revoking; never resurrect expiry.
        from django.db import transaction
        changed=request.user.is_superuser and 'complimentary_lifetime' in form.changed_data
        with transaction.atomic():
            if changed:obj.complimentary_until = None
            super().save_model(request, obj, form, change)
            if changed:
                import uuid
                from cwic.services import record_event
                record_event(key='complimentary:'+uuid.uuid4().hex,kind='subscription.complimentary_changed',payload={'account':str(obj.pk),'actor':str(request.user.pk),'granted':obj.complimentary_lifetime})

    @admin.display(boolean=True, description="Premium access active")
    def effective_academic_access(self, obj):
        return obj.has_academic_access

    def get_readonly_fields(self, request, obj=None):
        base = tuple(super().get_readonly_fields(request, obj))
        if request.user.is_superuser:
            return base
        return base + ("email_verified", "trial_duration_days", "trial_expires_at",
                       "paid_until", "complimentary_until", "complimentary_lifetime",
                       "complimentary_reason", "is_staff", "is_superuser", "groups",
                       "user_permissions")

@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "preferred_name", "institution", "department", "level")
    search_fields = ("user__email", "preferred_name", "institution", "department")

from .models import AcademicRecord
from .models import SupportTicket
@admin.register(AcademicRecord)
class AcademicRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "record_id", "is_deleted", "modified_at")
    list_filter = ("kind", "is_deleted")
    search_fields = ("user__email", "record_id")
    readonly_fields = ("user", "kind", "record_id", "payload", "modified_at", "is_deleted", "server_revision", "sync_managed")
    # Direct edits/deletes bypass the version protocol and can revive tombstones.
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
    def has_add_permission(self, request):
        return False


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "category", "created_at", "is_resolved")
    list_filter = ("category", "is_resolved", "created_at")
    search_fields = ("user__email", "message")
    readonly_fields = ("user", "category", "message", "created_at", "chat_request_id", "chat_topic", "escalated_at")
    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (("is_resolved",) if obj is not None and obj.chat_request_id is not None else ())
    def get_queryset(self, request):
        rows = super().get_queryset(request)
        # Modern private chat and AI incidents are owner-reviewed until the
        # separate delegated support authorization gate is implemented.
        return rows if request.user.is_superuser else rows.exclude(category='ai_response').filter(chat_request_id__isnull=True)

    def has_view_permission(self, request, obj=None):
        if obj is not None and (obj.category == 'ai_response' or obj.chat_request_id is not None) and not request.user.is_superuser:
            return False
        return super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if obj is not None and (obj.category == 'ai_response' or obj.chat_request_id is not None) and not request.user.is_superuser:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and (obj.category == 'ai_response' or obj.chat_request_id is not None):
            # Retention and account deletion still apply through their existing
            # services. Do not use admin deletion to conceal an incident.
            return False
        return super().has_delete_permission(request, obj)

    def delete_queryset(self, request, queryset):
        if queryset.filter(category='ai_response').exists() or queryset.filter(chat_request_id__isnull=False).exists():
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied('Private support threads and AI incident reports cannot be bulk deleted through admin')
        return super().delete_queryset(request, queryset)


@admin.register(CampusBusinessSettings)
class CampusBusinessSettingsAdmin(admin.ModelAdmin):
    # M09 is the sole owner-editable subscription policy. Partner-specific terms
    # are deliberately separate; these projected fields must not be written here.
    readonly_fields = ("monthly_intro_price_ngn", "monthly_price_ngn", "quarterly_price_ngn",
                       "trial_days", "offline_hours", "monthly_sales_enabled", "quarterly_sales_enabled",
                       "default_referral_commission_ngn", "default_referral_quarterly_commission_ngn")
    def get_form(self, request, obj=None, **kwargs):
        from django import forms
        from cwic.subscription_rules055i import APPROVED, validate_policy
        parent = super().get_form(request, obj, **kwargs)
        class PolicyForm(parent):
            def clean(self):
                data = super().clean()
                if all(k in data for k in APPROVED):
                    try:validate_policy({k:data[k] for k in APPROVED})
                    except ValueError as exc:raise forms.ValidationError(str(exc)) from exc
                return data
        return PolicyForm

    list_display = ("id", "trial_days", "offline_hours", "monthly_intro_price_ngn", "monthly_price_ngn", "quarterly_price_ngn", "monthly_sales_enabled", "quarterly_sales_enabled", "default_referral_commission_ngn", "default_referral_quarterly_commission_ngn")
    def has_add_permission(self, request):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser
    def save_model(self, request, obj, form, change):
        from django.db import transaction
        from .subscription055i import values
        from .models import SubscriptionPolicyRevision, PlanAvailabilityRevision056
        from .plan_rules056 import availability
        from cwic.subscription_rules055i import validate_policy
        obj.pk = 1
        with transaction.atomic():
            old = CampusBusinessSettings.objects.select_for_update().filter(pk=1).first()
            if old is None:
                from django.core.exceptions import ValidationError
                raise ValidationError('Initialize the authoritative business policy through its managed service')
            before = values(old)
            previous_availability = availability(old) if old else None
            if old:
                for field in obj._meta.concrete_fields:
                    if field.name != 'id' and (field.name in self.readonly_fields or field.name not in form.changed_data):
                        setattr(obj, field.name, getattr(old, field.name))
            after = validate_policy(values(obj))
            super().save_model(request, obj, form, change)
            if before != after:
                SubscriptionPolicyRevision.objects.create(before=before or {}, after=after, actor=request.user, reason='Owner admin configuration change')
            if previous_availability != availability(obj):
                PlanAvailabilityRevision056.objects.create(before=previous_availability or {},after=availability(obj),actor=request.user)


from .partner_admin034f import enhance_partner_admin

@admin.register(ReferralPartner)
@enhance_partner_admin
class ReferralPartnerAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "university", "referral_link", "unique_visits", "paid_conversions", "active", "commissions_enabled")
    readonly_fields = ("commission_override_ngn", "monthly_commission_override_ngn", "quarterly_commission_override_ngn", "referral_link", "partner_dashboard_url", "unique_visits", "paid_conversions")

    @admin.display(description="TV dashboard login")
    def partner_dashboard_url(self, obj):
        from django.conf import settings
        from django.utils.html import format_html
        from django.urls import reverse
        relative = reverse('partner_login')
        public = getattr(settings, 'CAMPUS_WALK_PUBLIC_URL', '').rstrip('/')
        if not public:
            return format_html('<a href="{}">{}</a> (local only)', relative, relative)
        url = public + relative
        return format_html('<a href="{}">{}</a>', url, url)

    @admin.display(description="Shareable link")
    def referral_link(self, obj):
        if not obj or not obj.pk:
            return "Automatically available after saving"
        from django.conf import settings
        from django.utils.html import format_html
        from django.urls import reverse
        url = getattr(settings, "CAMPUS_WALK_PUBLIC_URL", "").rstrip("/")
        relative = reverse("referral_redirect", args=[obj.code])
        if not url:
            return format_html('<a href="{}">{}</a> (local link; configure CAMPUS_WALK_PUBLIC_URL before sharing)', relative, relative)
        return format_html('<a href="{}">{}</a>', url + relative, url + relative)

    @admin.display(description="Unique browser visits")
    def unique_visits(self, obj):
        return obj.link_visits.count() if obj.pk else 0

    @admin.display(description="Paid referrals")
    def paid_conversions(self, obj):
        from .models import ReferralReward
        return ReferralReward.objects.filter(partner=obj).values("user_id").distinct().count() if obj.pk else 0
    list_filter = ("active", "commissions_enabled", "university")
    search_fields = ("code", "name", "university")
    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser
    def has_add_permission(self, request):
        return request.user.is_superuser
    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(PartnerReferralCode)
class PartnerReferralCodeAdmin(admin.ModelAdmin):
    list_display = ("code", "partner", "active", "created_at")
    list_filter = ("active", "partner")
    search_fields = ("code", "partner__name")
    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser
    def has_add_permission(self, request):
        return request.user.is_superuser
    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(ReferralAttribution)
class ReferralAttributionAdmin(admin.ModelAdmin):
    list_display = ("user", "partner", "created_at")
    readonly_fields = ("user", "partner", "created_at", "reward_program")
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(SubscriptionPayment)
class SubscriptionPaymentAdmin(admin.ModelAdmin):
    list_display = ("external_reference", "user", "plan", "amount_ngn", "verified", "verified_at", "checkout_resolution", "checkout_checked_at")
    list_filter = ("plan", "verified", "checkout_resolution")
    search_fields = ("external_reference", "user__email")
    readonly_fields = ("verified", "verified_at", "created_at", "pricing_basis", "checkout_resolution", "checkout_checked_at")
    actions = ["activate_verified_settlements"]
    def get_form(self,request,obj=None,**kwargs):
        from django import forms
        from .plan_rules056 import new_sale_price
        parent=super().get_form(request,obj,**kwargs)
        class PaymentForm(parent):
            def clean(self):
                data=super().clean()
                if not self.instance.pk and data.get('plan'):
                    try:new_sale_price(CampusBusinessSettings.current(),data['plan'])
                    except ValueError as exc:raise forms.ValidationError(str(exc)) from exc
                return data
        return PaymentForm
    @admin.action(description="Activate ONLY payments independently verified as settled")
    def activate_verified_settlements(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, "Only the owner can activate subscriptions.", level="error")
            return
        for payment in queryset:
            try:
                verify_recorded_payment(payment.pk)
            except Exception as error:
                self.message_user(request, f"{payment.external_reference}: {error}", level="error")
    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "user", "plan", "external_reference", "amount_ngn") if obj and (obj.verified or obj.quoted_amount_ngn is not None) else self.readonly_fields
    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser
    def has_add_permission(self, request):
        from django.conf import settings
        return request.user.is_superuser and not getattr(settings,"CW_SUBSCRIPTION_PROVIDER_ONLY",False)
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReferralReward)
class ReferralRewardAdmin(admin.ModelAdmin):
    list_display = ("partner", "user", "payment_reference", "plan", "period_index", "amount_ngn", "paid_out", "payout_reference", "paid_at", "payout_due_date", "payout_overdue_flag")
    list_filter = ("partner", "period_index", "paid_out", "payment__plan")
    search_fields = ("partner__code", "partner__name", "user__email", "payment__external_reference", "payout_reference")
    readonly_fields = ("user", "partner", "payment", "period_index", "amount_ngn", "created_at", "paid_out", "paid_at")
    list_select_related = ("partner", "user", "payment")
    actions = ["confirm_paid_with_reference"]

    @admin.display(description="Payout deadline (weekdays)")
    def payout_due_date(self, obj):
        return obj.payout_due_at

    @admin.display(boolean=True, description="Overdue payout")
    def payout_overdue_flag(self, obj):
        return obj.payout_overdue

    @admin.display(description="Payment ID")
    def payment_reference(self, obj):
        return obj.payment.external_reference

    @admin.display(description="Plan")
    def plan(self, obj):
        return obj.payment.plan

    @admin.action(description="Confirm bank-paid rewards with recorded payout references")
    def confirm_paid_with_reference(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, "Only the owner can confirm payouts.", level="error")
            return
        from django.conf import settings
        if getattr(settings,'CWIC_CANDIDATE_ENABLED',False):
            self.message_user(request,'Use the Finance console to confirm actual bank debits and net commission payouts.',level='error')
            return
        from django.utils import timezone
        confirmed = 0
        for reward in queryset:
            # Lock and validate each row inside its own transaction.
            from django.db import transaction
            with transaction.atomic():
                obj = ReferralReward.objects.select_for_update().get(pk=reward.pk)
                if obj.paid_out or not obj.payout_reference.strip():
                    continue
                obj.paid_out = True
                obj.paid_at = timezone.now()
                obj.save(update_fields=["paid_out", "paid_at"])
                confirmed += 1
        self.message_user(request, f"Confirmed {confirmed} payout(s). Entries without payout references were skipped.")

    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False
    def has_change_permission(self, request, obj=None): return request.user.is_superuser


from .models import StudentReferralCode, StudentReferralAttribution

@admin.register(StudentReferralCode)
class StudentReferralCodeAdmin(admin.ModelAdmin):
    list_display = ('code','user','created_at')
    search_fields = ('code','user__email')
    readonly_fields = ('user','code','created_at')
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(StudentReferralAttribution)
class StudentReferralAttributionAdmin(admin.ModelAdmin):
    list_display = ('user','referrer','created_at')
    search_fields = ('user__email','referrer__email')
    readonly_fields = ('user','referrer','created_at')
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False


from .models import SubscriptionPolicyRevision

@admin.register(SubscriptionPolicyRevision)
class SubscriptionPolicyRevisionAdmin(admin.ModelAdmin):
    list_display = ('id','created_at','actor','reason')
    readonly_fields = ('before','after','actor','reason','created_at')
    ordering = ('-id',)
    def has_view_permission(self, request, obj=None):return request.user.is_active and request.user.is_superuser
    def has_add_permission(self, request):return False
    def has_change_permission(self, request, obj=None):return False
    def has_delete_permission(self, request, obj=None):return False


from .models import PlanAvailabilityRevision056
@admin.register(PlanAvailabilityRevision056)
class PlanAvailabilityRevision056Admin(admin.ModelAdmin):
    list_display=('id','created_at','actor')
    readonly_fields=('before','after','actor','created_at')
    def has_view_permission(self,request,obj=None):return request.user.is_superuser
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False
    def has_delete_permission(self,request,obj=None):return False

# M14 financial evidence is visible to the owner but cannot be edited or deleted
# through Django admin; changes go through audited service workflows.
from .models import (RewardEvidenceCaptureAttemptM13, RewardProgrammeActivationM14, RewardLedgerEntryM14,
    RewardLedgerReversalM14, RewardWithdrawalAllocationM14, RewardReviewCaseM14,
    RewardEvidenceProcessingM14, AchievementSubscriberCreditM14,
    CampusRevenueBatchM14, AnnualProfitShareCloseM14,
    AnnualProfitShareAllocationM14, RewardRecoveryM14)

class M14ReadOnlyAdmin(admin.ModelAdmin):
    def has_view_permission(self, request, obj=None): return request.user.is_active and request.user.is_superuser
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(RewardProgrammeActivationM14)
class RewardProgrammeActivationM14Admin(M14ReadOnlyAdmin):
    list_display=('id','programme','policy','enabled','effective_at','actor')
    readonly_fields=tuple(f.name for f in RewardProgrammeActivationM14._meta.fields)

@admin.register(RewardLedgerEntryM14)
class RewardLedgerEntryM14Admin(M14ReadOnlyAdmin):
    list_display=('id','category','beneficiary','amount_kobo','cash_eligible','created_at')
    search_fields=('beneficiary__email','source_key')
    readonly_fields=tuple(f.name for f in RewardLedgerEntryM14._meta.fields)

@admin.register(RewardLedgerReversalM14)
class RewardLedgerReversalM14Admin(M14ReadOnlyAdmin):
    list_display=('id','entry','amount_kobo','recovery_required','created_at')
    readonly_fields=tuple(f.name for f in RewardLedgerReversalM14._meta.fields)

@admin.register(RewardWithdrawalAllocationM14)
class RewardWithdrawalAllocationM14Admin(M14ReadOnlyAdmin):
    list_display=('id','withdrawal','entry','amount_kobo','created_at')
    readonly_fields=tuple(f.name for f in RewardWithdrawalAllocationM14._meta.fields)

@admin.register(RewardReviewCaseM14)
class RewardReviewCaseM14Admin(M14ReadOnlyAdmin):
    list_display=('id','beneficiary','entry','state','created_at')
    readonly_fields=tuple(f.name for f in RewardReviewCaseM14._meta.fields)

@admin.register(RewardEvidenceProcessingM14)
class RewardEvidenceProcessingM14Admin(M14ReadOnlyAdmin):
    list_display=('id','evidence','state','processed_at')
    readonly_fields=tuple(f.name for f in RewardEvidenceProcessingM14._meta.fields)

@admin.register(AchievementSubscriberCreditM14)
class AchievementSubscriberCreditM14Admin(M14ReadOnlyAdmin):
    list_display=('id','appointment','referred_user','state','window_start')
    readonly_fields=tuple(f.name for f in AchievementSubscriberCreditM14._meta.fields)

@admin.register(CampusRevenueBatchM14)
class CampusRevenueBatchM14Admin(M14ReadOnlyAdmin):
    list_display=('id','university','net_kobo','pool_kobo','unallocated_kobo','created_at')
    readonly_fields=tuple(f.name for f in CampusRevenueBatchM14._meta.fields)

@admin.register(AnnualProfitShareCloseM14)
class AnnualProfitShareCloseM14Admin(M14ReadOnlyAdmin):
    list_display=('id','period_start','period_end','pool_kobo','state','created_at')
    readonly_fields=tuple(f.name for f in AnnualProfitShareCloseM14._meta.fields)

@admin.register(AnnualProfitShareAllocationM14)
class AnnualProfitShareAllocationM14Admin(M14ReadOnlyAdmin):
    list_display=('id','close','appointment','beneficiary','amount_kobo')
    readonly_fields=tuple(f.name for f in AnnualProfitShareAllocationM14._meta.fields)

@admin.register(RewardRecoveryM14)
class RewardRecoveryM14Admin(M14ReadOnlyAdmin):
    list_display=('id','withdrawal','amount_kobo','created_at')
    readonly_fields=tuple(f.name for f in RewardRecoveryM14._meta.fields)

@admin.register(RewardEvidenceCaptureAttemptM13)
class RewardEvidenceCaptureAttemptM13Admin(M14ReadOnlyAdmin):
    list_display=('id','provider','settlement_id','state','attempts','last_attempt_at')
    readonly_fields=tuple(f.name for f in RewardEvidenceCaptureAttemptM13._meta.fields)
