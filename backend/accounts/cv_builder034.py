"""Minimal privacy-first browser CV drafting. Does not fabricate credentials."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.cache import never_cache
from .cv_pdf034 import build_cv_pdf
from django.db import DatabaseError
from .browser_entitlement_r200 import current_student, snapshot, unchanged
from .remote_enforcement_m11_r36 import fresh_content_state
from .student_web_r133 import _secure_request, _form_marker, _marker_valid
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

@login_required(login_url='/join/login/')
@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def cv_builder(request):
    if not _secure_request(request):return HttpResponseForbidden('Secure HTTPS is required.')
    try:
        user=current_student(request);before=snapshot(request,user)
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    def render_cv(context, status=200):
        try:
            response=render(request,'accounts/cw_cv034.html',{'browser_access':before,'form_marker':_form_marker(request),**context},status=status)
            if not unchanged(before,snapshot(request)):return HttpResponseForbidden('Account or access changed. Reopen.')
            return response
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    from cwic.access056 import allowed
    if not allowed(user,'cv'):
        return render_cv({'locked':True},status=403)
    from .remote_enforcement_m11_r36 import pending_required
    from .remote_enforcement_rules_r36 import feature_legal_keys
    if pending_required(user,feature_legal_keys('cv')):
        from django.shortcuts import redirect
        return redirect('cw_legal_acknowledge_r35')
    fields=('name','degree','institution','skills','projects','experience','target_role','contact')
    if request.method=='POST':
        if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reopen.')
        content={k:(request.POST.get(k,'') or '').strip()[:1500] for k in fields}
        if not content['name'] or not content['target_role']:
            return render_cv({'error':'Name and target role are required.','content':content})
        if request.POST.get('action') == 'edit':
            return render_cv({'content':content})
        if request.POST.get('action') == 'download':
            data=build_cv_pdf(content)
            from .academic_quota_m24 import consume, QuotaExceeded
            try:consume(user,'cv_export',content,required_feature='cv')
            except QuotaExceeded as e:return render_cv({'error':str(e),'content':content},status=429)
            except PermissionError:return HttpResponse('Academic access unavailable.',status=403)
            try:
                if not unchanged(before,snapshot(request)) or fresh_content_state(user,'cv') is None:return HttpResponseForbidden('Academic access unavailable.')
            except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
            response=HttpResponse(data,content_type='application/pdf')
            response['Cache-Control']='private, no-store'
            response['Content-Disposition']='attachment; filename="CampusWalk-CV.pdf"'
            response['X-Content-Type-Options']='nosniff'
            return response
        return render_cv({'preview':True,'content':content})
    return render_cv({'content':{}})
