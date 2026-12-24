from django.contrib import admin, messages
from django.utils import timezone
from .models import CareerCategory, DepartmentCareerMatch, JobOpportunity, JobSource, MaintenanceRun, StudentJobPreference, JobCandidate

@admin.register(JobOpportunity)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "employer", "arrangement", "state", "paid_confirmed", "undergraduate_eligible", "nigeria_eligibility_status", "active", "reported_closed", "last_verified")
    list_filter = ("active", "reported_closed", "paid_confirmed", "undergraduate_eligible", "nigeria_eligibility_status", "arrangement", "state")
    search_fields = ("title", "employer", "external_job_id")

admin.site.register([CareerCategory, DepartmentCareerMatch, MaintenanceRun, StudentJobPreference])

@admin.register(JobSource)
class JobSourceAdmin(admin.ModelAdmin):
    list_display=('name','access_method','enabled','distribution_permitted','last_success')
    def save_model(self,request,obj,form,change):
        from .models import SourceEvidence037
        from .autonomous_feeds056 import MODE
        ev=SourceEvidence037.objects.filter(source_id=obj.pk).first() if change else None
        if ev and (ev.details or {}).get('approval_mode')==MODE:
            if any(k in form.changed_data for k in ('enabled','distribution_permitted','base_url','access_method','terms_checked_at')):
                obj.enabled=False;obj.distribution_permitted=False
                ev.status='disabled';ev.details={**ev.details,'owner_disabled':True};ev.save(update_fields=['status','details'])
        super().save_model(request,obj,form,change)

@admin.register(JobCandidate)
class JobCandidateAdmin(admin.ModelAdmin):
    list_display = ("title", "employer", "source_name", "location", "review_status", "discovered_at")
    list_filter = ("review_status", "source_name")
    search_fields = ("title", "employer", "source_name")
    readonly_fields = ("source_name", "source_id", "employer", "title", "location", "description", "application_url", "discovered_at")
    actions = ("create_unpublished_drafts",)

    @admin.action(description="Create unpublished job drafts for manual verification")
    def create_unpublished_drafts(self, request, queryset):
        created = 0
        for candidate in queryset.filter(review_status="pending"):
            source = JobSource.objects.filter(name=candidate.source_name, enabled=True).first()
            if not source:
                continue
            _, was_created = JobOpportunity.objects.get_or_create(
                source=source, external_job_id=candidate.source_id,
                defaults={"title": candidate.title, "employer": candidate.employer,
                          "description": candidate.description if source.distribution_permitted else "",
                          "application_url": candidate.application_url,
                          "arrangement": JobOpportunity.REMOTE,
                          "nigeria_eligible": False, "paid_confirmed": False,
                          "undergraduate_eligible": False, "active": False},
            )
            if was_created:
                candidate.review_status = "draft_created"
                candidate.save(update_fields=["review_status"])
                created += 1
        self.message_user(request, f"Created {created} unpublished drafts. Verify pay, Nigeria eligibility, work arrangement, degree rules, source permissions and links before publishing.", messages.INFO)


from .models import JobReport055j
@admin.register(JobReport055j)
class JobReportAdmin055j(admin.ModelAdmin):
    list_display=('job','status','created_at','reviewed_at')
    list_filter=('status',)
    readonly_fields=('job','reporter','status','created_at','reviewed_by','reviewed_at')
    actions=('confirm_closed','dismiss')
    def has_module_permission(self,request):return request.user.is_superuser
    def has_view_permission(self,request,obj=None):return request.user.is_superuser
    def has_change_permission(self,request,obj=None):return request.user.is_superuser
    def has_add_permission(self,request):return False
    def has_delete_permission(self,request,obj=None):return False
    def _review(self,request,queryset,closed):
        if not request.user.is_superuser:return
        from .reporting055j import review
        count=0
        for pk in queryset.filter(status='pending').values_list('pk',flat=True).iterator(chunk_size=100):count+=int(review(pk,request.user,closed=closed))
        self.message_user(request,f'{count} reports reviewed.')
    @admin.action(description='Confirm closure after checking original source')
    def confirm_closed(self,request,queryset):self._review(request,queryset,True)
    @admin.action(description='Dismiss unsubstantiated reports')
    def dismiss(self,request,queryset):self._review(request,queryset,False)
