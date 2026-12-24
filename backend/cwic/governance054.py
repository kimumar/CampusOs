"""Explicit owner feature switches and student rights/appeal request workflows.
Feature switches can restrict but never grant entitlement or bypass audience rules.
"""
import uuid
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden,JsonResponse
from django.shortcuts import render,redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import FeatureSwitch,GovernanceRequest,AcademicMembership,University
from .services import record_event

from .feature_catalogue056 import SWITCHABLE as FEATURES
from .governance_rules056 import can_withdraw, can_link_appeal, valid_appeal_reference, corrected_name
KINDS={'data_access','data_correction','account_deletion','privacy_complaint','copyright','appeal','safeguarding'}

def feature_enabled(user,feature):
    if feature not in FEATURES:return True
    membership=AcademicMembership.objects.filter(user=user,verified=True).values('unit__university_id')
    return not FeatureSwitch.objects.filter(feature=feature,enabled=False).filter(Q(university__isnull=True)|Q(university_id__in=membership)).exists()

@transaction.atomic
def set_feature(actor,feature,university_id,enabled):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    if feature not in FEATURES or type(enabled) is not bool:raise ValueError('Invalid configuration')
    if university_id is not None and not University.objects.filter(pk=university_id).exists():raise ValueError('Unknown university')
    # Serialize immediate and scheduled feature writes against the same policy lock.
    from accounts.scheduled_features_m11 import lock
    lock()
    row,created=FeatureSwitch.objects.update_or_create(feature=feature,university_id=university_id,defaults={'enabled':enabled,'changed_by':actor})
    record_event(key='config:'+uuid.uuid4().hex,kind='system.feature.changed',payload={'feature':feature,'university_id':university_id,'enabled':enabled,'actor':str(actor.pk)})
    return row

def _private(data=None,status=200):
    response=Response(data,status=status)
    response['Cache-Control']='private, no-store'
    return response

@transaction.atomic
def withdraw_request(user, pk):
    if not user.is_active or not user.email_verified:raise PermissionError('Verified account required')
    if type(pk) is not int or not 0<pk<2**63:raise ValueError('Invalid request')
    row=GovernanceRequest.objects.select_for_update().filter(user=user,pk=pk).first()
    if row is None or not can_withdraw(row.kind,row.status):raise ValueError('No withdrawable pending request')
    row.status='withdrawn';row.resolved_at=timezone.now();row.resolved_by=user
    row.resolution='Withdrawn by the requesting student; no rights fulfillment or data deletion recorded.'
    row.save(update_fields=['status','resolved_at','resolved_by','resolution'])
    record_event(key=f'governance:withdrawn:{row.pk}',kind='governance.request.withdrawn',payload={'request_id':row.pk})
    return row

@transaction.atomic
def correct_preferred_name(actor,pk,expected,replacement,reason):
    """Apply only the reviewed preferred-name correction; no identity or entitlement changes."""
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')
    if type(pk) is not int or not 0<pk<2**63 or not isinstance(reason,str) or not 1<=len(reason.strip())<=600:raise ValueError('Invalid correction review')
    new=corrected_name(expected,replacement)
    from django.contrib.auth import get_user_model
    from accounts.models import StudentProfile
    target=GovernanceRequest.objects.filter(pk=pk,kind='data_correction',status='pending').values_list('user_id',flat=True).first()
    if target is None:raise ValueError('Pending correction not found')
    user=get_user_model().objects.select_for_update().get(pk=target)
    row=GovernanceRequest.objects.select_for_update().filter(pk=pk,user=user,kind='data_correction',status='pending').first()
    profile=StudentProfile.objects.select_for_update().filter(user=user).first()
    if not row or not profile or not user.is_active or not user.email_verified or profile.preferred_name!=expected:raise ValueError('Request or current profile changed; review again')
    profile.preferred_name=new;profile.save(update_fields=['preferred_name','updated_at'])
    row.status='reviewed';row.resolved_by=actor;row.resolved_at=timezone.now()
    row.resolution='Preferred name corrected following owner review. '+reason.strip()
    row.save(update_fields=['status','resolved_by','resolved_at','resolution'])
    # No personal field values in the operational event payload.
    record_event(key=f'governance:correction:{pk}',kind='governance.request.reviewed',payload={'request_id':pk,'actor':str(actor.pk),'field':'preferred_name'})
    return row


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def requests_view(request):
    if not request.user.is_active or not request.user.email_verified:return _private(status=403)
    if request.method=='POST':
        if not hasattr(request.data,'get'):return _private(status=400)
        action=request.data.get('action','submit')
        if action=='withdraw':
            try:row=withdraw_request(request.user,request.data.get('id'))
            except (ValueError,PermissionError):return _private({'detail':'No withdrawable pending request'},409)
            return _private({'id':row.pk,'status':row.status})
        if action!='submit':return _private(status=400)
        kind=request.data.get('kind');detail=request.data.get('detail')
        if not isinstance(kind,str) or kind not in KINDS or not isinstance(detail,str) or not 1<=len(detail.strip())<=1500:return _private(status=400)
        reference=request.data.get('appeal_of')
        if not valid_appeal_reference(kind,reference):return _private(status=400)
        with transaction.atomic():
            from django.contrib.auth import get_user_model
            user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if not user.is_active or not user.email_verified:return _private(status=403)
            if reference is not None:
                original=GovernanceRequest.objects.select_for_update().filter(user=user,pk=reference).first()
                if original is None or not can_link_appeal(original.kind,original.status):
                    return _private({'detail':'Reviewed request not available for linked appeal'},409)
            matching=GovernanceRequest.objects.filter(user=user,kind=kind,detail=detail.strip(),status='pending',appeal_of_id=reference).first()
            if matching:return _private({'id':matching.pk,'status':matching.status},200)
            if reference is not None and GovernanceRequest.objects.filter(user=user,appeal_of_id=reference).exclude(status='withdrawn').exists():
                return _private({'detail':'A linked appeal already exists for this decision'},409)
            if GovernanceRequest.objects.filter(user=user,status='pending').count()>=10:return _private(status=429)
            obj=GovernanceRequest.objects.create(user=user,kind=kind,detail=detail.strip(),status='pending',appeal_of_id=reference)
            if reference is not None:
                record_event(key=f'governance:appeal:{obj.pk}',kind='governance.appeal.submitted',payload={'request_id':obj.pk,'original_request_id':reference})
        return _private({'id':obj.pk,'status':obj.status},status=201)
    return _private({'results':list(GovernanceRequest.objects.filter(user=request.user).order_by('-pk').values('id','kind','status','created_at','resolved_at','resolution','appeal_of_id')[:100])})

@staff_member_required(login_url='/admin/login/')
@require_http_methods(['GET','POST'])
@csrf_protect
def owner_governance(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    if request.method=='POST':
        d=request.POST
        try:
            with transaction.atomic():
                from .owner_mfa055d import locked_owner_write
                if not locked_owner_write(request,require_mfa=False):return HttpResponseForbidden('Owner authorization changed.')
                if d.get('action')=='feature':
                    raw=d.get('university','');enabled=d.get('enabled')
                    if enabled not in {'yes','no'}:raise ValueError('Choose availability')
                    set_feature(request.user,d['feature'],int(raw) if raw else None,enabled=='yes')
                elif d.get('action')=='correct_preferred_name':
                    import time
                    from django.conf import settings
                    from .models import OwnerMFA
                    from .owner_mfa055d import verified
                    if not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:
                        return HttpResponseForbidden('Fresh owner MFA required.')
                    if d.get('confirm')!='yes':raise ValueError('Explicit review confirmation required')
                    correct_preferred_name(request.user,int(d['id']),d['expected'],d['replacement'],d['resolution'])
                elif d.get('action') in {'erase_private_account','restrict_deletion_account'}:
                    import time
                    from django.conf import settings
                    from .models import OwnerMFA
                    from .owner_mfa055d import verified
                    if not request.is_secure() or not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:
                        return HttpResponseForbidden('Fresh owner MFA and HTTPS required.')
                    if d.get('action')=='restrict_deletion_account':
                        from .account_deletion_m08 import restrict_pending_deletion
                        restrict_pending_deletion(request.user,int(d['id']),d['expected_user'],ownership_verified=d.get('confirm_ownership')=='yes')
                    else:
                        if not getattr(settings,'CW_PRIVATE_ERASURE_REVIEWED',False):return HttpResponseForbidden('Private erasure activation requires reviewed retention and staging acceptance.')
                        from .account_deletion_m08 import erase_reviewed_private_account
                        erase_reviewed_private_account(request.user,int(d['id']),d['expected_user'],ownership_verified=d.get('confirm_ownership')=='yes',retention_reviewed=d.get('confirm_retention')=='yes')
                elif d.get('action')=='review':
                    pk=int(d['id']);reason=d['resolution'].strip()
                    if not 1<=len(reason)<=1000:raise ValueError('Document action taken')
                    with transaction.atomic():
                        row=GovernanceRequest.objects.select_for_update().filter(pk=pk,status='pending').exclude(kind='trial_identity_appeal').first()
                        if not row:raise ValueError('Pending request not found')
                        # Recording a response is not automatic account deletion or legal compliance certification.
                        row.status='reviewed';row.resolution=reason;row.resolved_at=timezone.now();row.resolved_by=request.user;row.save(update_fields=['status','resolution','resolved_at','resolved_by'])
                        record_event(key='governance:'+uuid.uuid4().hex,kind='governance.request.reviewed',payload={'request_id':pk,'actor':str(request.user.pk)})
                else:raise ValueError('Unknown action')
        except (ValueError,KeyError,TypeError,PermissionError):return JsonResponse({'detail':'Invalid configuration or review'},status=400)
        return redirect('/control/cwic/governance/')
    return render(request,'cwic/governance054.html',{'features':sorted(FEATURES),'universities':University.objects.order_by('name')[:500],'switches':FeatureSwitch.objects.select_related('university').order_by('feature')[:500],'pending':GovernanceRequest.objects.filter(status='pending').exclude(kind='trial_identity_appeal').select_related('appeal_of').order_by('created_at')[:100]})
