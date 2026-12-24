import csv
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.http import HttpResponseForbidden,HttpResponse,JsonResponse
from django.shortcuts import render,redirect
from django.utils import timezone
from django.db.models import Count,Q
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from .models import JobOpportunity,JobSource,JobCandidate,MaintenanceRun
from .policy import eligible_jobs
from .intelligence037 import summary as verified_audit036, valid_https
from .models import SourceEvidence037
from datetime import timedelta
from .automation035 import ADAPTERS
from .automation_control035 import settings_now,log_action,last_attempts
from .source_registry035 import import_bundled
from pathlib import Path

@never_cache
@csrf_protect
@staff_member_required(login_url='/admin/login/')
@require_http_methods(['GET','POST'])
def intelligence(request):
    if not request.user.is_active or not request.user.is_superuser:return HttpResponseForbidden('Owner only')
    if request.method=='GET' and request.GET.get('live')=='1':
        run=MaintenanceRun.objects.filter(task='gigs042_worker').order_by('-pk').first()
        data={'id':run.pk,'status':run.status,'stage':(run.details or {}).get('stage'),'finished':run.finished_at.isoformat() if run.finished_at else None} if run else {'id':None,'status':'not_recorded','stage':None,'finished':None}
        from .worker_progress055j import worker_progress
        data['progress055j']=worker_progress(run)
        from .heartbeat055k import status as heartbeat_status
        data['heartbeat055k']=heartbeat_status(run,timezone.now())
        response=JsonResponse(data);response['Cache-Control']='private, no-store';return response
    if request.method=='GET' and request.GET.get('duplicate_review')=='1':
        from .duplicate_rules055l import review_groups
        rows=JobOpportunity.objects.filter(active=True,reported_closed=False).order_by('pk').values('pk','source_id','application_url','employer','title','arrangement','state','city')[:10000].iterator(chunk_size=500)
        data=review_groups(rows);data['inventory_limit']=10000;data['inventory_may_be_truncated']=data['examined']==10000
        response=JsonResponse(data);response['Cache-Control']='private, no-store';return response
    state=settings_now()
    if request.method=='POST':
        action=request.POST.get('action','')
        if action in ('pause','resume','refresh'):
            if action!='refresh':state['paused']=action=='pause'
            log_action(request.user,action,state)
            messages.success(request,'Owner instruction saved. Refresh requests run on the next scheduled worker tick.')
        elif action=='settings':
            try:
                limit=int(request.POST.get('limit','40'));interval=int(request.POST.get('interval','24'));target=int(request.POST.get('target','1000'))
                if not 1<=limit<=100 or not 6<=interval<=168 or not 1000<=target<=10000:raise ValueError()
            except ValueError:return HttpResponse('Invalid bounded settings',status=400)
            state.update(limit=limit,interval_hours=interval,target=target,allow_potential=request.POST.get('allow_potential')=='yes')
            log_action(request.user,action,state);messages.success(request,'Automation settings saved.')
        elif action=='import_leads':
            from accounts.worker_run056y import WorkerStop
            try:result=import_bundled()
            except WorkerStop:return HttpResponse('Recruitment writer is busy; retry after the current run.',status=409)
            log_action(request.user,action,state);messages.success(request,f"New disabled leads: {result['new_leads']}")
        elif action=='approve_probe':
            try:
                source=JobSource.objects.get(pk=int(request.POST.get('source_id','')))
                employer=request.POST.get('employer_url','').strip();permission=request.POST.get('permission_url','').strip();note=request.POST.get('permission_note','').strip()
                days=int(request.POST.get('permission_days','90'))
                if not (valid_https(employer) and valid_https(permission) and len(employer)<=800 and len(permission)<=800 and 10<=len(note)<=2000 and 1<=days<=365):raise ValueError()
            except (ValueError,JobSource.DoesNotExist):return HttpResponse('Valid employer, permission evidence and expiry required',status=400)
            # Explicit owner assertion, not inferred permission. Probe must pass before publication.
            from django.db import transaction
            with transaction.atomic():
                source=JobSource.objects.select_for_update().get(pk=source.pk)
                source.distribution_permitted=True;source.terms_checked_at=timezone.now();source.enabled=False;source.save()
                SourceEvidence037.objects.update_or_create(source=source,defaults={'status':'approved_pending_probe','official_employer_url':employer,'permission_url':permission,'permission_note':note,'permission_expires':timezone.now()+timedelta(days=days),'last_probe':None})
                log_action(request.user,'approve_probe:'+str(source.pk),state)
            messages.success(request,'Permission assertion recorded. Automatic connection pending successful endpoint and employer identity check.')
        elif action=='disable_source':
            try:source=JobSource.objects.get(pk=int(request.POST.get('source_id','')))
            except (ValueError,JobSource.DoesNotExist):return HttpResponse('Source not found',status=404)
            from django.db import transaction
            with transaction.atomic():
                source=JobSource.objects.select_for_update().get(pk=source.pk)
                source.enabled=False;source.save(update_fields=['enabled'])
                ev,_=SourceEvidence037.objects.get_or_create(source=source)
                ev.status='disabled';ev.details={**(ev.details or {}),'owner_disabled':True};ev.save(update_fields=['status','details'])
                log_action(request.user,'disable_source:'+str(source.pk),state)
            messages.success(request,'Source disabled; automatic activation will respect this owner decision.')
        else:return HttpResponse('Unknown action',status=400)
        return redirect('cw_job_intelligence035')
    now=timezone.now();active=eligible_jobs('').filter(reported_closed=False).distinct();total=active.count()
    if request.GET.get('export')=='csv':
        response=HttpResponse(content_type='text/csv');response['Content-Disposition']='attachment; filename="campuswalk-inventory.csv"'
        writer=csv.writer(response);writer.writerow(['id','title','employer','eligibility','source','last_verified','application_url'])
        def cell(v):
            s=str(v or '');return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
        for job in active.exclude(source__access_method='himalayas').select_related('source').iterator(chunk_size=500):writer.writerow([job.pk,cell(job.title),cell(job.employer),job.nigeria_eligibility_status,cell(job.source.name),job.last_verified,cell(job.application_url)])
        return response
    sources=JobSource.objects.annotate(active_count=Count('jobs',filter=Q(jobs__active=True,jobs__reported_closed=False),distinct=True)).order_by('name')
    query=request.GET.get('q','').strip()[:100]
    if query:sources=sources.filter(Q(name__icontains=query)|Q(access_method__icontains=query))
    page=Paginator(sources,40).get_page(request.GET.get('page'));attempts=last_attempts([x.pk for x in page.object_list])
    lifecycle={e.source_id:e for e in SourceEvidence037.objects.filter(source_id__in=[x.pk for x in page.object_list])}
    from .engine036 import ingestion_due, FEEDS, agg, licensed
    from .automation_control035 import retry_due_at
    for source in page.object_list:
        source.last_attempt=attempts.get(source.pk);source.lifecycle=lifecycle.get(source.pk)
        permitted=source.access_method in (set(ADAPTERS)|FEEDS|{licensed.PROVIDER}|set(agg.PROVIDERS)) and source.enabled and source.distribution_permitted and source.terms_checked_at and source.terms_checked_at<=now and not (source.lifecycle and source.lifecycle.permission_expires and source.lifecycle.permission_expires<=now)
        source.retry_at=retry_due_at(source.last_attempt)
        source.retry_status='permission_or_source_unavailable' if not permitted else 'paused' if state['paused'] else 'interval_due_if_authorized' if ingestion_due(source,source.last_attempt,now,state['interval_hours']) else 'waiting_for_backoff_or_interval'

    leads=[]
    try:
        with (Path(__file__).resolve().parent/'discovery'/'research_leads035.csv').open(encoding='utf-8',newline='') as f:leads=list(csv.DictReader(f))
    except OSError:pass
    return render(request,'campus_gigs/intelligence035.html',{'active':total,'shortfall':max(0,state['target']-total),'target':state['target'],'statuses':active.values('nigeria_eligibility_status').annotate(count=Count('pk')),'pending':JobCandidate.objects.filter(review_status='pending').count(),'page':page,'q':query,'source_count':JobSource.objects.count(),'enabled_count':JobSource.objects.filter(enabled=True).count(),'approved_count':JobSource.objects.filter(enabled=True,distribution_permitted=True,terms_checked_at__isnull=False).count(),'failed_count':JobSource.objects.exclude(last_error='').count(),'new_today':active.filter(published_at__date=timezone.localdate()).count(),'runs':MaintenanceRun.objects.filter(task__in=['gigs035','gigs036','gigs037_intelligence','gigs042_source_autonomy','gigs042_worker']).order_by('-started_at')[:20],'state':state,'leads':leads,'lead_count':len(leads),'last_worker':MaintenanceRun.objects.filter(task='gigs042_worker').order_by('-pk').first(),'audit036':verified_audit036(dashboard=True,now=now),'trends055c':__import__('campus_gigs.trends055c',fromlist=['trends']).trends()})
