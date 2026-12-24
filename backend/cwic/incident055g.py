"""Bounded incident grouping; explicit owner MFA review. No automated account penalties."""
import time,uuid
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Exists,OuterRef,Q
from datetime import timedelta
from django.http import HttpResponseForbidden,JsonResponse,Http404
from django.shortcuts import render,redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .models import SecurityIncident,SecurityIncidentCursor,SecurityIncidentSignal,DomainEvent,OwnerMFA
from .incident_rules055g import classify,next_status,severity,SIGNALS
from .owner_mfa055d import verified
from .incident_resume056 import incident_id,step_up_url

@transaction.atomic
def scan(limit=500):
    if not getattr(settings,'CW_TRUST_ENABLED',False):return {'disabled':True}
    if type(limit) is not int or not 1<=limit<=1000:raise ValueError('Invalid scan limit')
    cursor,_=SecurityIncidentCursor.objects.select_for_update().get_or_create(name='trust')
    # PostgreSQL sequences are allocation-ordered, not commit-ordered. Revisit
    # a recent overlap and mark events individually to avoid ordinary late-commit loss.
    q=DomainEvent.objects.filter(kind__in=SIGNALS).filter(Q(id__gt=cursor.last_event_id)|Q(created_at__gte=timezone.now()-timedelta(days=7)))
    events=list(q.annotate(processed=Exists(SecurityIncidentSignal.objects.filter(event_id=OuterRef('pk')))).filter(processed=False).order_by('id')[:limit])
    grouped=0
    for event in events:
        info=classify(event.kind,event.payload)
        if info:
            account,weight=info
            incident,_=SecurityIncident.objects.select_for_update().get_or_create(account_id=account,day=event.created_at.date(),defaults={'first_event_id':event.pk})
            incident.score=min(100,incident.score+weight);incident.signal_count+=1
            incident.first_event_id=min(incident.first_event_id,event.pk)
            incident.last_event_id=max(incident.last_event_id,event.pk);incident.last_seen=max(incident.last_seen,event.created_at) if incident.last_seen else event.created_at
            if incident.status=='resolved':incident.status='open'
            incident.save(update_fields=['score','signal_count','first_event_id','last_event_id','last_seen','status']);grouped+=1
        SecurityIncidentSignal.objects.create(event=event)
        cursor.last_event_id=max(cursor.last_event_id,event.pk)
    cursor.save(update_fields=['last_event_id'])
    return {'events':len(events),'grouped':grouped,'cursor':cursor.last_event_id}

@staff_member_required(login_url='/admin/login/')
@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def console(request):
    if not request.user.is_superuser or not getattr(settings,'CW_TRUST_ENABLED',False):return HttpResponseForbidden()
    owner=OwnerMFA.objects.filter(user=request.user).first()
    if not getattr(settings,'CW_OWNER_MFA_REQUIRED',False):return HttpResponseForbidden('Recent owner MFA required')
    if not verified(request,owner) or not 0<=time.time()-request.session['cw_owner_mfa']['at']<=300:
        if request.method=='GET':return render(request,'cwic/incident_step_up056.html',{'step_up_url':step_up_url(request.GET.get('incident',''))},status=403)
        return HttpResponseForbidden('Recent owner MFA required')
    if request.method=='POST':
        try:
            pk=int(request.POST['id']);reason=request.POST['reason'].strip();action=request.POST['action']
            if not 1<=len(reason)<=500:raise ValueError()
            with transaction.atomic():
                from .owner_mfa055d import locked_owner_write
                if not locked_owner_write(request):return HttpResponseForbidden('Owner authorization changed.')
                incident=SecurityIncident.objects.select_for_update().get(pk=pk)
                if action=='contain':
                    from .incident_actions055h import contain
                    if incident.status not in ('open','reviewing') or not contain(incident,request.user,reason):raise ValueError()
                    state='reviewing'
                else:state=next_status(incident.status,action)
                if state is None:raise ValueError()
                incident.status=state;incident.save(update_fields=['status'])
                DomainEvent.objects.create(key='trust:incident:'+uuid.uuid4().hex,kind='trust.incident_reviewed',payload={'incident':pk,'actor':str(request.user.pk),'decision':state,'reason':reason})
        except (ValueError,KeyError,SecurityIncident.DoesNotExist,get_user_model().DoesNotExist):return JsonResponse({'detail':'Invalid incident transition'},status=400)
        return redirect('/control/security/incidents/')
    qs=SecurityIncident.objects.order_by('-last_seen','-pk')
    selected=request.GET.get('incident','')
    if selected:
        if not incident_id(selected):raise Http404()
        qs=qs.filter(pk=int(selected))
        if not qs.exists():raise Http404()
    rows=qs[:100]
    return render(request,'cwic/incidents055g.html',{'rows':[(row,severity(row.score)) for row in rows],'selected056':bool(selected)})
