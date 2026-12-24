"""Same-origin student browser entry. Django sessions, not a second identity/API.
No private browser persistence, worker dispatch, external fetch or paid service.
"""
from types import SimpleNamespace
from functools import wraps
from urllib.parse import urlencode
from django.conf import settings
from django.contrib.auth import logout as session_logout
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import salted_hmac, constant_time_compare
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.utils.cache import add_never_cache_headers, patch_vary_headers
from django.db import DatabaseError
from .browser_entitlement_r200 import current_student, snapshot as browser_snapshot, unchanged
from rest_framework.throttling import UserRateThrottle
from campus_gigs.policy import premium_eligible, STATES, eligible_jobs
from campus_gigs.views import catalogue, catalogue_detail
from campus_gigs.models import StudentJobPreference
from campus_gigs.models036 import SavedJob036
from accounts.remote_enforcement_m11_r36 import pending_required
from accounts.remote_enforcement_rules_r36 import feature_legal_keys
from .student_web_rules_r133 import secure_origin, catalogue_filters, public_https_link

SECTIONS = (('recommended','Recommended'),('general','General'),('department','My department'),('state','My state'),('explore','Explore careers'),('saved','Saved jobs'),('experience','Gain experience'),('platforms','AI work platforms'),('promoted','Sponsored recruitment'))


def _headers(response):
    add_never_cache_headers(response)
    patch_vary_headers(response, ['Cookie'])
    response['Referrer-Policy']='same-origin'
    response['X-Robots-Tag']='noindex, nofollow, noarchive'
    response['X-Content-Type-Options']='nosniff'
    response['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    return response


def _secure_request(request):
    from django.http.request import split_domain_port
    host,_=split_domain_port(request.get_host())
    return secure_origin(secure=request.is_secure(),debug=settings.DEBUG,host=host,
        session_secure=settings.SESSION_COOKIE_SECURE,session_http_only=settings.SESSION_COOKIE_HTTPONLY,csrf_secure=settings.CSRF_COOKIE_SECURE)


def student_route(view):
    @wraps(view)
    def guarded(request,*args,**kwargs):
        # Only explicit local development exceptions; no student credentials on HTTP LAN.
        if not _secure_request(request):
            return _headers(HttpResponseForbidden('Secure HTTPS is required.'))
        if not request.user.is_authenticated:
            return _headers(redirect('cw_student_sign_in_r133'))
        if not request.user.is_active or not request.user.email_verified or request.user.is_staff or request.user.is_superuser:
            return _headers(HttpResponseForbidden('Verified student account required.'))
        # Same DRF account bucket (200/hour default), not another per-device allowance.
        throttle=UserRateThrottle()
        if view.__name__ != 'sign_out' and not throttle.allow_request(request, None):
            response=HttpResponse('Too many requests. Retry later.',status=429)
            response['Retry-After']=str(max(1,int(throttle.wait() or 1)+1))
            return _headers(response)
        try:
            request.user=current_student(request)
            # Sign-out remains available even when feature/entitlement state is
            # uncertain. It must not require a paid grant or legal acceptance.
            if view.__name__=='sign_out':return _headers(view(request,*args,**kwargs))
            request.cw_browser_access=browser_snapshot(request,request.user)
            response=view(request,*args,**kwargs)
            if view.__name__=='security' and response.status_code==302 and not request.user.is_authenticated:
                return _headers(response) # password change deliberately signed out
            current=current_student(request)
            # Redirects have no protected payload; the destination rechecks.
            # Do not replay a successful mutation if the tier changes mid-request.
            if not 300<=response.status_code<400 and not unchanged(request.cw_browser_access,browser_snapshot(request,current)):
                return _headers(HttpResponseForbidden('Account or access changed. Reopen the workspace.'))
            return _headers(response)
        except (PermissionError,DatabaseError):
            return _headers(HttpResponseForbidden('Current student access could not be verified. Reopen online.'))
    return guarded


def _form_marker(request):
    return salted_hmac('cw.student.web.form.r133', f'{request.session.session_key}:{request.user.pk}',algorithm='sha256').hexdigest()


def _render(request, **context):
    return render(request,'accounts/student_web_r133.html',{'form_marker':_form_marker(request),'browser_access':getattr(request,'cw_browser_access',None),**context})


def _gigs_gate(request):
    if not premium_eligible(request.user):
        # No catalogue queries or private payloads on the locked branch.
        response=_render(request,screen='locked'); response.status_code=403; return response
    if pending_required(request.user,feature_legal_keys('gigs')):
        response=_render(request,screen='legal'); response.status_code=403; return response
    return None


def _marker_valid(request):
    supplied=request.POST.get('account_marker','')
    return len(supplied)==64 and constant_time_compare(supplied,_form_marker(request))


@csrf_protect
@require_http_methods(['GET','POST'])
def sign_in(request):
    if not _secure_request(request):return _headers(HttpResponseForbidden('Secure HTTPS is required.'))
    from .web_portal import web_login
    response=web_login(request)
    # Existing login handles authentication, verified email, throttles and session rotation.
    # This dedicated browser entry changes only the successful redirect.
    if response.status_code==302 and response.url==reverse('cw_welcome') and request.user.is_authenticated and request.user.email_verified:
        if request.user.is_staff or request.user.is_superuser:
            session_logout(request)
            return _headers(HttpResponseForbidden('Use the owner portal for staff accounts.'))
        request.session['cw_student_web_changed']=True
        return _headers(redirect('cw_student_home_r133'))
    # The existing join template has its own inline styles; do not impose the app CSP on it.
    add_never_cache_headers(response)
    patch_vary_headers(response,['Cookie'])
    response['Referrer-Policy']='same-origin'
    response['X-Robots-Tag']='noindex, nofollow, noarchive'
    return response


@student_route
@require_GET
def home(request):
    from .staff_lifecycle_r177 import invitation
    from .student_hub_web_r249 import overview_promotion
    from .academic_workspace_r141 import fresh_user, own_query
    from .academic_sync_r98 import snapshot
    from .student_home_rules_r250 import today_counts, MAX_RECORDS, LAGOS
    from django.utils import timezone
    now=timezone.now()
    local=now.astimezone(LAGOS)
    counts={}
    for kind,feature in (('lecture','timetable'),('task','planner'),('course','courses')):
        counts[kind]=None
        try:
            owner=fresh_user(request.user,feature)
            rows=list(own_query(owner,kind).filter(is_deleted=False).order_by('pk')[:MAX_RECORDS+1])
            counts[kind]=today_counts([snapshot(row) for row in rows],kind,now)
            fresh_user(owner,feature)
        except (PermissionError,ValueError,DatabaseError):counts[kind]=None
    greeting='Good morning' if local.hour<12 else 'Good afternoon' if local.hour<17 else 'Good evening'
    from .models import StudentProfile
    preferred=StudentProfile.objects.filter(user_id=request.user.pk).values_list('preferred_name',flat=True).first()
    name=(preferred or request.user.first_name or 'scholar').strip().split()
    from .remote_enforcement_m11_r36 import permits_feature_content
    return _render(request,screen='home',staff_invitation=bool(invitation(request.user)),account_changed=request.session.pop('cw_student_web_changed',False),briefing=counts,briefing_day=local.date(),greeting=greeting,student_name=name[0] if name else 'scholar',home_progress_account=str(request.user.pk),home_progress_epoch=str(request.user.browser_security_epoch),home_progress_available=permits_feature_content(request.user,'study'),coach_available=permits_feature_content(request.user,'academic_coach'),**overview_promotion(request.user,'home'))


@student_route
@require_GET
def gigs(request):
    denied=_gigs_gate(request)
    if denied is not None:return denied
    from accounts.recruitment_delivery_r74 import enabled
    sections=tuple((k,v) for k,v in SECTIONS if k!='promoted' or enabled())
    try:filters=catalogue_filters(request.GET,dict(sections))
    except ValueError:return HttpResponseBadRequest('Invalid filter or page.')
    context={'screen':'gigs','sections':sections,'filters':filters,'states':STATES}
    if filters['section']=='platforms':
        from campus_gigs.ai_platforms import PLATFORMS
        context.update(platforms=[{**row,'url':public_https_link(row['url'])} for row in PLATFORMS],platform_mode=True,residence_state=StudentJobPreference.objects.filter(user=request.user).values_list('residence_state',flat=True).first() or '')
    else:
        # Same bounded query, serializer, visibility, ordering and pagination as Android.
        result=catalogue(SimpleNamespace(user=request.user,query_params=filters))
        if result.status_code==403:return HttpResponseForbidden('Current Plus access required.')
        if result.status_code!=200:return HttpResponseBadRequest('Invalid filter or page.')
        payload=result.data
        # Only offer organic detail pages. Sponsored clicks are delivered by the
        # existing authenticated, token-bound handler via the explicit form below.
        context.update(payload)
        if payload.get('next_offset') is not None:
            context['next_query']=urlencode({**filters,'offset':payload['next_offset']})
    denied=_gigs_gate(request)
    if denied is not None:return denied
    return _render(request,**context)


@student_route
@require_GET
def detail(request,pk):
    denied=_gigs_gate(request)
    if denied is not None:return denied
    result=catalogue_detail(SimpleNamespace(user=request.user),pk)
    if result.status_code==403:return HttpResponseForbidden('Current Plus access required.')
    if result.status_code!=200:return HttpResponse('Listing unavailable.',status=404)
    job=result.data
    job={**job,'application_url':public_https_link(job.get('application_url'))}
    saved=SavedJob036.objects.filter(user=request.user,job_id=pk).exists()
    denied=_gigs_gate(request)
    if denied is not None:return denied
    return _render(request,screen='detail',job=job,saved=saved)


@student_route
@csrf_protect
@require_POST
def preference(request):
    denied=_gigs_gate(request)
    if denied is not None:return denied
    if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
    state=request.POST.get('residence_state','')
    if state and state not in STATES:return HttpResponseBadRequest('Invalid state.')
    from django.db import transaction
    with transaction.atomic():
        obj,_=StudentJobPreference.objects.get_or_create(user=request.user)
        if obj.residence_state!=state:
            obj.residence_state=state;obj.save(update_fields=['residence_state','updated_at'])
        current_student(request)
        if _gigs_gate(request) is not None:raise PermissionError('Gigs access changed')
    return redirect('cw_student_gigs_r133')


@student_route
@csrf_protect
@require_POST
def save_job(request,pk):
    denied=_gigs_gate(request)
    if denied is not None:return denied
    if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
    from django.shortcuts import get_object_or_404
    state=StudentJobPreference.objects.filter(user=request.user).values_list('residence_state',flat=True).first() or ''
    job=get_object_or_404(eligible_jobs(state,include_experience=True,user=request.user),pk=pk)
    action=request.POST.get('action')
    from django.db import transaction
    with transaction.atomic():
        if action=='save':SavedJob036.objects.get_or_create(user=request.user,job=job)
        elif action=='remove':SavedJob036.objects.filter(user=request.user,job=job).delete()
        else:return HttpResponseBadRequest('Invalid action.')
        current_student(request)
        if _gigs_gate(request) is not None:raise PermissionError('Gigs access changed')
    return redirect('cw_student_gig_detail_r133',pk=pk)


@student_route
@csrf_protect
@require_POST
def promoted(request,pk):
    denied=_gigs_gate(request)
    if denied is not None:return denied
    if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
    from accounts.recruitment_delivery_r74 import click
    from django.shortcuts import get_object_or_404
    state=StudentJobPreference.objects.filter(user=request.user).values_list('residence_state',flat=True).first() or ''
    job=get_object_or_404(eligible_jobs(state,user=request.user),pk=pk)
    try:click(request.user,job,request.POST.get('token'))
    except (ValueError,PermissionError):return HttpResponseBadRequest('Promotion no longer available.')
    return redirect('cw_student_gig_detail_r133',pk=pk)


@student_route
@csrf_protect
@require_POST
def sign_out(request):
    if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
    session_logout(request)
    return render(request,'accounts/student_web_r133.html',{'screen':'signed_out'})


@student_route
@require_GET
def entitlement_check(request):
    # Same session, shared throttle and no-store decorator. No private payload,
    # no quota consumption, no payment or generative action.
    if request.GET:return HttpResponseBadRequest('Invalid access check.')
    return JsonResponse(request.cw_browser_access)
