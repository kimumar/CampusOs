"""Owner-reviewed security exceptions; no automatic bans or privilege changes."""
import secrets,time
from datetime import timedelta
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponseForbidden,JsonResponse
from django.shortcuts import render,redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import DomainEvent,GovernanceRequest,OwnerMFA
from .owner_mfa055d import verified
from accounts.models import CampusBusinessSettings

KIND='trial_identity_appeal'
REVIEW_EVENTS=('trust.trial_identity_reused','trust.device_reuse','trust.device_recovery','trust.account_security_changed','trust.apple_risk_review','trust.owner_mfa_emergency_reset','trust.owner_mfa_seed_rotated')

def eligible(user):
    return (user.is_active and user.email_verified and not user.is_staff and not user.is_superuser and user.trial_started_at is None and user.trial_expires_at is None and not user.has_complimentary_access and DomainEvent.objects.filter(kind='trust.trial_identity_reused',payload__account=str(user.pk)).exists())

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def appeal(request):
    if not getattr(settings,'CW_TRIAL_IDENTITY_ENABLED',False):return Response(status=404)
    if request.method=='GET':
        rows=GovernanceRequest.objects.filter(user=request.user,kind=KIND).order_by('-pk')[:20]
        return Response({'eligible':bool(eligible(request.user)),'results':[{'id':r.pk,'status':r.status,'resolution':r.resolution} for r in rows]})
    detail=request.data.get('detail')
    if not isinstance(detail,str) or not 1<=len(detail.strip())<=1000:return Response(status=400)
    with transaction.atomic():
        user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if not eligible(user):return Response({'detail':'No eligible trial identity exception.'},status=409)
        old=GovernanceRequest.objects.filter(user=user,kind=KIND).order_by('-pk').first()
        if old and (old.status=='pending' or old.created_at>timezone.now()-timedelta(days=30)):return Response({'detail':'An appeal is already recorded. Review its status or contact support.'},status=409)
        row=GovernanceRequest.objects.create(user=user,kind=KIND,detail=detail.strip())
    return Response({'id':row.pk,'status':row.status},status=201)

@staff_member_required(login_url='/admin/login/')
@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def console(request):
    if not request.user.is_superuser or not getattr(settings,'CW_TRUST_ENABLED',False):return HttpResponseForbidden()
    if request.method=='POST':
        # Trial overrides are sensitive: an enrolled owner, recent MFA and reason are mandatory.
        owner=OwnerMFA.objects.filter(user=request.user).first()
        if not getattr(settings,'CW_OWNER_MFA_REQUIRED',False) or not verified(request,owner) or time.time()-request.session['cw_owner_mfa']['at']>300:return HttpResponseForbidden('Recent owner MFA required')
        try:
            pk=int(request.POST['id']);decision=request.POST['decision'];reason=request.POST['reason'].strip()
            if decision not in ('approve','reject') or not 1<=len(reason)<=990:raise ValueError()
            with transaction.atomic():
                from .owner_mfa055d import locked_owner_write
                if not locked_owner_write(request):return HttpResponseForbidden('Owner authorization changed.')
                case=GovernanceRequest.objects.select_for_update().get(pk=pk,kind=KIND,status='pending')
                user=get_user_model().objects.select_for_update().get(pk=case.user_id)
                if decision=='approve':
                    if not eligible(user):raise ValueError()
                    now=timezone.now()
                    from accounts.business_m09 import current as business_policy
                    _,business_config=business_policy(now)
                    days=business_config['trial_days']
                    user.trial_started_at=now;user.trial_duration_days=days;user.trial_expires_at=now+timedelta(days=days)
                    user.save(update_fields=['trial_started_at','trial_duration_days','trial_expires_at'])
                    # Preserve first-account ownership in the historical trial identity ledger.
                case.status='reviewed';case.resolution=decision+': '+reason;case.resolved_by=request.user;case.resolved_at=timezone.now();case.save(update_fields=['status','resolution','resolved_by','resolved_at'])
                DomainEvent.objects.create(key='trust:appeal:'+secrets.token_hex(16),kind='trust.trial_appeal_reviewed',payload={'case':case.pk,'decision':decision,'account':str(user.pk),'actor':str(request.user.pk)})
        except (ValueError,KeyError,GovernanceRequest.DoesNotExist):return JsonResponse({'detail':'Invalid or already reviewed appeal'},status=400)
        return redirect('/control/security/trust/')
    now=timezone.now()
    counts=DomainEvent.objects.filter(kind__in=REVIEW_EVENTS,created_at__gte=now-timedelta(days=7)).values('kind').annotate(total=Count('id')).order_by('kind')
    return render(request,'cwic/trust_review055f.html',{'counts':counts,'appeals':GovernanceRequest.objects.filter(kind=KIND,status='pending').order_by('created_at')[:100]})
