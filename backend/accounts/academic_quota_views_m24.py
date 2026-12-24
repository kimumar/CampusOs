from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .business_views_m09 import fresh
from .academic_quota_m24 import current, publish
from .academic_quota_rules_m24 import CATALOGUE

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def control(request):
    from .owner_views056 import owner
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
        try:
            data={k:int(request.POST[k]) for k in CATALOGUE}
            publish(request.user,int(request.POST['expected']),data,request.POST['reason'])
            return redirect('cw_owner_academic_quota_m24')
        except (ValueError,KeyError,PermissionError):notice='Unable to publish. Check the values and current policy revision.'
    revision,config=current()
    return render(request,'accounts/academic_quota_m24.html',{'revision':revision,'notice':notice,'rows':[{'key':k,'label':k.replace('_',' ').title(),'limit':config[k],'unit':v[1]} for k,v in CATALOGUE.items()]})


from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .academic_quota_m24 import consume, QuotaExceeded, QuotaWindowChanged
from .remote_enforcement_m11_r36 import pending_required, fresh_content_state
from cwic.access056 import allowed
import uuid

def private(data,status=200):
    response=Response(data,status=status);response['Cache-Control']='private, no-store';return response

LOCAL_FEATURES = {
    'autopilot':'academic_coach','catch_up':'academic_coach','ocr':'smart_notes',
    'study_advanced':'study','topic_mastery':'academic_coach','mock':'academic_coach',
    'cgpa_simulator':'cgpa','quick_study':'study','tomorrow_plan':'academic_coach',
    'cv_export':'cv','revision_recommendations':'academic_coach','regenerate_plan':'academic_coach',
    'timetable_optimization':'timetable','report_export':'academic_report','weak_topic_revision':'academic_coach',
    'past_questions':'questions',
}

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def record_local(request):
    if isinstance(request.data,dict) and set(request.data) in ({'offline_reports'},{'offline_reports','reconcile_version'}):
        from .offline_allowance_r99 import reconcile,GrantConflict
        try:
            version=request.data.get('reconcile_version',1)
            if type(version) is not int or version not in (1,2):raise ValueError()
            result=reconcile(request,request.data['offline_reports'],resolve_conflicts=version==2)
            if fresh_content_state(request.user,'academics') is None:return private({'detail':'Academic access changed.'},403)
            return private(result)
        except (GrantConflict,QuotaWindowChanged) as e:return Response({'detail':str(e)},status=409)
        except PermissionError:return Response({'detail':'Academic access unavailable.'},status=403)
        except (ValueError,TypeError,OverflowError):return Response({'detail':'Invalid offline report.'},status=400)
    try:
        feature=request.data['feature'];operation=request.data['operation'];amount=request.data.get('amount',1)
        if feature not in LOCAL_FEATURES or not isinstance(operation,str) or str(uuid.UUID(operation))!=operation or type(amount) is not int or not 1<=amount<=100:raise ValueError()
        reservation=request.data.get('offline_reservation',False)
        if type(reservation) is not bool or (reservation and ('expected_window' not in request.data or feature=='catch_up')):raise ValueError()
        if feature not in {'ocr','past_questions'} and amount!=1 and not reservation:raise ValueError()
    except (ValueError,KeyError,TypeError,AttributeError):return Response({'detail':'Invalid operation.'},status=400)
    from .assessment_guard_r147 import active
    restricted=feature in {'autopilot','catch_up','ocr','study_advanced','topic_mastery','mock','quick_study','revision_recommendations','weak_topic_revision','past_questions','regenerate_plan','tomorrow_plan'}
    if restricted and active(request.user,protected_only=True):return Response({'detail':'Study assistance unavailable during protected competition.'},status=403)
    from django.utils import timezone
    now=timezone.now()
    if 'expected_window' in request.data:
        from .academic_quota_rules_m24 import window
        if request.data['expected_window'] != str(window(feature,now)[0]):
            return Response({'detail':'The allowance window has reset. Prepare a new pack.'},status=409)
    if not allowed(request.user,LOCAL_FEATURES[feature]) or pending_required(request.user,{'terms','privacy'}):return Response({'detail':'Academic access unavailable.'},status=403)
    from .offline_allowance_r99 import reserve,GrantConflict
    try:
        if reservation:
            result=reserve(request,feature,LOCAL_FEATURES[feature],operation,amount,request.data['expected_window'])
        else:
            result=consume(request.user,feature,{'local_operation':operation},amount,required_feature=LOCAL_FEATURES[feature],expected_window=request.data.get('expected_window'))
        if restricted and active(request.user,protected_only=True):return Response({'detail':'Study assistance unavailable during protected competition.'},status=403)
        if fresh_content_state(request.user,LOCAL_FEATURES[feature],paid=not result['limited'] if type(result.get('limited')) is bool else None) is None:return private({'detail':'Academic access changed.'},403)
        return private(result)
    except (GrantConflict,QuotaWindowChanged) as e:return Response({'detail':str(e)},status=409)
    except QuotaExceeded as e:return Response({'detail':str(e),'code':'free_quota_exhausted'},status=429)
    except (ValueError,PermissionError):return Response({'detail':'Academic access unavailable.'},status=403)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def usage_status(request):
    from .academic_quota_m24 import usage_snapshot
    if not allowed(request.user,'academics') or pending_required(request.user,{'terms','privacy'}):
        return Response({'detail':'Academic access unavailable.'},status=403)
    state=fresh_content_state(request.user,'academics')
    if state is None:return private({'detail':'Academic access unavailable.'},403)
    user=request.user.__class__.objects.filter(pk=request.user.pk).first()
    if user is None:return private({'detail':'Academic access unavailable.'},403)
    result=usage_snapshot(user)
    if fresh_content_state(user,'academics',paid=result['unlimited']) is None:return private({'detail':'Academic access changed.'},403)
    return private(result)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def active_local(request):
    from .academic_quota_m24 import active_slot, CHALLENGE_DAYS, release_saved_reservation, reconcile_personal_challenges, inspect_saved_scenarios
    try:
        action=request.data.get('action')
        if action in ('reconcile_challenges','inspect_saved'):
            gate='challenges' if action=='reconcile_challenges' else 'cgpa'
            if not allowed(request.user,gate) or pending_required(request.user,{'terms','privacy'}):
                return Response({'detail':'Academic access unavailable.'},status=403)
            if action=='reconcile_challenges':
                result=reconcile_personal_challenges(request.user,request.data.get('starts'))
            else:result=inspect_saved_scenarios(request.user,request.data.get('identifiers'))
            if fresh_content_state(request.user,gate) is None:return private({'detail':'Academic access changed.'},403)
            return private(result)
        if action is not None:raise ValueError()
        feature=request.data['feature']; identifier=request.data['identifier']; release=request.data.get('release',False)
        if type(release) is not bool or not isinstance(identifier,str):raise ValueError()
        if feature=='saved_cgpa_scenarios':
            if release and request.data.get('reservation_handle') is True:
                if fresh_content_state(request.user,'account',rights=True) is None:return private({'detail':'Verified account required.'},403)
                return private(release_saved_reservation(request.user,identifier))
            if str(uuid.UUID(identifier))!=identifier:raise ValueError()
            gate='cgpa'
        elif feature=='active_challenges' and identifier in CHALLENGE_DAYS:
            gate='challenges'
        else:raise ValueError()
    except PermissionError:return Response({'detail':'Academic access unavailable.'},status=403)
    except (ValueError,KeyError,TypeError,AttributeError):return Response({'detail':'Invalid active record.'},status=400)
    if not release and (not allowed(request.user,gate) or pending_required(request.user,{'terms','privacy'})):
        return Response({'detail':'Academic access unavailable.'},status=403)
    try:
        if release and fresh_content_state(request.user,'account',rights=True) is None:return private({'detail':'Verified account required.'},403)
        result=active_slot(request.user,feature,identifier,release=release)
        if not release and fresh_content_state(request.user,gate) is None:return private({'detail':'Academic access changed.'},403)
        return private(result)
    except QuotaExceeded as e:return Response({'detail':str(e),'code':'free_quota_exhausted'},status=429)
    except (ValueError,PermissionError):return Response({'detail':'Academic access unavailable.'},status=403)
