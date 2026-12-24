from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse,HttpResponseForbidden
from django.utils import timezone
from django.views.decorators.http import require_GET
from django.views.decorators.cache import never_cache
from django.shortcuts import render
from .models import OpportunitySource,InstitutionalNoticeSource,WorkLifeTool,PublicSourceCache056
from campus_gigs.models import SourceEvidence037

def counts(now):
    jobs=SourceEvidence037.objects.filter(source__enabled=True,source__distribution_permitted=True,source__terms_checked_at__isnull=False,permission_expires__gt=now).exclude(permission_note='').exclude(permission_url='')
    from .publisher_directory056 import metrics
    discovery=metrics(now)
    return {'directory_configured':discovery['configured'],'directory_current':discovery['current'],'directory_publishers':discovery['publishers'],'directory_rejected':discovery['rejected'],'directory_errors':discovery['error'],'recruitment_permission_evidence_records':jobs.count(),'approved_opportunity_sources':OpportunitySource.objects.filter(approved=True).count(),'opportunity_feed_leads':OpportunitySource.objects.filter(approved=False).exclude(lead_origin='').count(),'approved_institutional_sources':InstitutionalNoticeSource.objects.filter(approved=True).count(),'active_worklife_tools':WorkLifeTool.objects.filter(active=True).count(),'public_cache_slots':PublicSourceCache056.objects.count(),'auto_opportunity_sources':OpportunitySource.objects.filter(auto_managed=True,approved=True,owner_blocked=False,permission_expires__gt=now).count(),'opportunity_qualification_backlog':OpportunitySource.objects.filter(auto_managed=True,approved=False,owner_blocked=False).exclude(qualification_reason__startswith='Excluded automatically: ').count(),'opportunity_auto_excluded':OpportunitySource.objects.filter(auto_managed=True,approved=False,owner_blocked=False,qualification_reason__startswith='Excluded automatically: ').count(),'auto_recruitment_sources':jobs.filter(details__approval_mode='automatic_publisher_scope056').count(),'scope':'Recorded approvals and independently scoped automatic publisher qualification; not live external verification.'}

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def registry(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    response=JsonResponse(counts(timezone.now()));response['Cache-Control']='private, no-store';return response

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def registry_board(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    now=timezone.now(); data=counts(now)
    return render(request,'accounts/owner_domain056.html',{'board_key':'sources','refreshed056':now,'metrics056':[{'label':label,'value':data[key],'basis':data['scope'],'target':target} for key,label,target in [('recruitment_permission_evidence_records','Recruitment permission evidence','jobs'),('approved_opportunity_sources','Approved opportunity sources','opportunity_sources'),('opportunity_feed_leads','Unapproved discovered opportunity feeds','opportunity_sources'),('auto_opportunity_sources','Automatically qualified opportunity sources','opportunity_sources'),('opportunity_qualification_backlog','Automatic qualification backlog','opportunity_sources'),('opportunity_auto_excluded','Automatically excluded sources (scheduled reconsideration)','opportunity_sources'),('auto_recruitment_sources','Automatically qualified employer feeds','jobs'),('approved_institutional_sources','Approved institutional sources','institution_sources'),('active_worklife_tools','Active WorkLife tools','worklife'),('public_cache_slots','Occupied public retrieval cache slots (max 32)','events'),('directory_configured','Configured trusted publisher directories','task_health'),('directory_current','Current publisher directory snapshots','task_health'),('directory_publishers','Publisher identities in current snapshots','opportunity_sources'),('directory_rejected','Rejected publisher declarations in current snapshots','sources'),('directory_errors','Directories with retrieval errors','task_health')]]})
