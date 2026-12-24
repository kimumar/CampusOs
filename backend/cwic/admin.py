from django.contrib import admin
from . import models

class OwnerOnly(admin.ModelAdmin):
    def has_module_permission(self,request): return request.user.is_active and request.user.is_superuser
    def has_view_permission(self,request,obj=None): return self.has_module_permission(request)
    def has_add_permission(self,request): return self.has_module_permission(request)
    def has_change_permission(self,request,obj=None): return self.has_module_permission(request)
    def has_delete_permission(self,request,obj=None): return False


class OpportunityAdmin(OwnerOnly):
    list_display=('title','published','owner_blocked_r137','verified_at','deadline')
    def save_model(self,request,obj,form,change):
        from django.db import transaction
        from django.utils import timezone
        with transaction.atomic():
            if change:
                evidence=models.OpportunityEvidence.objects.filter(opportunity_id=obj.pk)
                list(evidence.select_for_update().values_list('pk',flat=True))
                old=models.Opportunity.objects.select_for_update().get(pk=obj.pk)
                if old.published and not obj.published:obj.owner_blocked_r137=True
                if obj.owner_blocked_r137:
                    obj.published=False
                    evidence.update(status='owner_blocked',reason='Owner unpublished',verified_permission_digest='',next_due=timezone.now())
                elif any(k in form.changed_data for k in ('source_url','title','deadline','category','evidence','published','owner_blocked_r137')) and evidence.exists():
                    # Changes require new official-page evidence, not an edited timestamp.
                    obj.published=False
                    evidence.update(status='review',reason='Owner revised listing; requalification required',verified_permission_digest='',next_due=timezone.now())
            if obj.owner_blocked_r137:obj.published=False
            super().save_model(request,obj,form,change)
admin.site.register(models.Opportunity,OpportunityAdmin)

class ReadOnly(OwnerOnly):
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False

for model in (models.Department,models.University,models.AcademicUnit,models.AcademicMembership,models.DepartmentCompatibility,models.WorkLifeTool):
    admin.site.register(model,OwnerOnly)
for model in (models.JournalEntry,models.JournalLine,models.DomainEvent,models.Circle,models.CircleMembership,models.Announcement,models.RepresentativeGrant,models.PublishingGrant):
    admin.site.register(model,ReadOnly)

class ReviewOnly(OwnerOnly):
    def has_add_permission(self,request):return False
    def get_readonly_fields(self,request,obj=None):
        editable={'resolved','withdrawn','active'}
        return tuple(f.name for f in self.model._meta.fields if f.name not in editable)

for model in (models.CirclePost,models.Report):admin.site.register(model,ReviewOnly)
for model in (models.CircleSession,models.CircleCompletion,models.UserBlock,models.PolicyAcceptance):admin.site.register(model,ReadOnly)
class PolicyAdmin(OwnerOnly):
    # Core legal documents use the serialized publication service. Optional
    # consent drafts retain their existing distinct owner approval workflow.
    def get_readonly_fields(self,request,obj=None):
        return ('key','version','title','body','published_at') if obj and (obj.published_at or not obj.key.startswith('optional-')) else ()
    def save_model(self,request,obj,form,change):
        from django.core.exceptions import PermissionDenied
        if not obj.key.startswith('optional-'):
            raise PermissionDenied('Core legal documents must use Owner Release Control')
        from accounts.remote_m11_r12 import locked
        from django.db import transaction
        with transaction.atomic():
            locked();super().save_model(request,obj,form,change)
admin.site.register(models.PolicyDocument,PolicyAdmin)
admin.site.unregister(models.Announcement)
admin.site.register(models.Announcement,ReviewOnly)
admin.site.unregister(models.Circle)
admin.site.register(models.Circle,ReviewOnly)

class SafeSessionAdmin(ReadOnly):
    exclude=('refresh_digest','password_marker','rotation_previous_digest','rotation_operation_digest','rotation_encrypted_refresh')
    list_display=('id','user','device','created_at','expires_at','revoked_at')
admin.site.register(models.TrustedSession,SafeSessionAdmin)
for model in (models.TrustedDevice,models.ExternalIdentity,models.TrustIntegrity):admin.site.register(model,ReadOnly)

for model in (models.AcademicCourse,models.CourseEnrollment):admin.site.register(model,OwnerOnly)

for model in (models.OperationRun,models.CircleInvitation,models.OpportunityApplication):admin.site.register(model,ReadOnly)
for model in (models.BankSettlement,models.BankSettlementPayment,models.ExpenseEvidence):admin.site.register(model,ReadOnly)

class OpportunitySourceAdmin(OwnerOnly):
    list_display=('name','feed_format','approved','auto_managed','owner_blocked','qualification_score','next_due','last_success','failures','discovered')
    list_filter=('approved','auto_managed','owner_blocked')
    readonly_fields=('last_success','failures','last_error','discovered','lead_origin','auto_managed','qualification_score','qualification_reason','qualification_due','permission_expires','permission_digest')
    def save_model(self,request,obj,form,change):
        if obj.auto_managed and (obj.owner_blocked or 'approved' in form.changed_data or any(k in form.changed_data for k in ('feed_url','feed_format','allowed_hosts'))):
            if 'approved' in form.changed_data and not obj.approved:obj.owner_blocked=True
            obj.approved=False;obj.permission_digest='';obj.permission_expires=None
            from django.utils import timezone
            obj.qualification_due=timezone.now()
        from django.db import transaction
        from django.utils import timezone
        with transaction.atomic():
            super().save_model(request,obj,form,change)
            if change and any(k in form.changed_data for k in ('feed_url','feed_format','allowed_hosts','approved','owner_blocked')):
                models.OpportunityEvidence.objects.filter(source=obj).exclude(status='owner_blocked').update(status='review',verified_permission_digest='',next_due=timezone.now())
admin.site.register(models.OpportunitySource,OpportunitySourceAdmin)

admin.site.register(models.FinanceAttachment,ReadOnly)

for model in (models.OpportunityEvidence,models.BankStatementLine,models.FinanceClose,models.FinanceCloseHistory):admin.site.register(model,ReadOnly)

for model in (models.FeatureSwitch,models.GovernanceRequest):admin.site.register(model,ReadOnly)

class OpportunityCriteriaAdmin(OwnerOnly):
    exclude=('verified_by',)
    def save_model(self,request,obj,form,change):
        obj.verified_by=request.user
        super().save_model(request,obj,form,change)
admin.site.register(models.OpportunityCriteria,OpportunityCriteriaAdmin)

from django import forms
class MembershipReviewForm(forms.ModelForm):
    review_reason=forms.CharField(required=False,max_length=500,help_text='Required when changing an existing academic scope or verification status.')
    class Meta:
        model=models.AcademicMembership
        fields='__all__'
    def clean(self):
        data=super().clean()
        if self.instance.pk and {'unit','level','verified'}.intersection(self.changed_data) and not data.get('review_reason','').strip():raise forms.ValidationError('Record the reason for the membership transition.')
        return data

class MembershipReviewAdmin(OwnerOnly):
    form=MembershipReviewForm
    list_display=('user','unit','level','verified','updated_at')
    list_filter=('verified','unit__university')
    search_fields=('user__email','unit__university__name','unit__department__name')
    def get_readonly_fields(self,request,obj=None):return ('user',) if obj else ()
    def save_model(self,request,obj,form,change):
        if change:
            if {'unit','level','verified'}.intersection(form.changed_data):
                from .membership055c import transition
                transition(actor=request.user,member_id=obj.pk,unit=obj.unit,level=obj.level,verified=obj.verified,reason=form.cleaned_data['review_reason'])
        else:super().save_model(request,obj,form,change)
admin.site.unregister(models.AcademicMembership)
admin.site.register(models.AcademicMembership,MembershipReviewAdmin)

class ReportGrantAdmin(OwnerOnly):
    exclude=('granted_by',)
    list_display=('user','starts_at','expires_at','active')
    def save_model(self,request,obj,form,change):
        obj.granted_by=request.user
        super().save_model(request,obj,form,change)
admin.site.register(models.FinancialReportGrant,ReportGrantAdmin)
for model in (models.PayoutBankMatch,models.PayoutBankReward,models.MembershipTransition):admin.site.register(model,ReadOnly)


class InstitutionalSourceAdmin(OwnerOnly):
    list_display=('name','university','approved','next_due','last_success','failures')
    readonly_fields=('last_success','failures','last_error')
    def get_readonly_fields(self,request,obj=None):
        return self.readonly_fields+('university',) if obj else self.readonly_fields
admin.site.register(models.InstitutionalNoticeSource,InstitutionalSourceAdmin)

class NoticeCandidateAdmin(ReadOnly):
    list_display=('title','source','status','fetched_at')
    list_filter=('status','source')
admin.site.register(models.InstitutionalNoticeCandidate,NoticeCandidateAdmin)


for model in (models.PaymentReversal055k,models.FinancialAdjustment055k):admin.site.register(model,ReadOnly)

for model in (models.BankBalanceProof055m,models.BankMovement055m,models.ExpenseFX055m,models.PayoutApproval055m,models.ReversalPosting055m,models.SettlementReversal055m):admin.site.register(model,ReadOnly)


class DailyInsightAdmin056(OwnerOnly):
    list_display=('title','publisher','published_at','expires_at','approved')
    list_filter=('approved',)
    search_fields=('title','publisher')
admin.site.register(models.DailyInsight056,DailyInsightAdmin056)
