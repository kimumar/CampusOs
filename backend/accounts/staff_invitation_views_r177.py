from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from django.http import HttpResponseForbidden,HttpResponseBadRequest
from django.shortcuts import render
from .staff_lifecycle_r177 import invitation,respond
from .student_web_r133 import student_route,_form_marker,_marker_valid

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
@student_route
def invitation_page(request):
    r=invitation(request.user);message=''
    if request.method=='POST':
        if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reopen.')
        try:
            answer=request.POST['answer']
            if answer not in ('accept','decline'):raise ValueError('Explicit answer required')
            respond(request.user,int(request.POST['revision']),answer=='accept');r=None
            message='Response recorded. Staff access remains disabled.'
        except (KeyError,ValueError):return HttpResponseBadRequest('Invitation expired or changed')
    return render(request,'accounts/staff_invitation_r177.html',{'browser_access':request.cw_browser_access,'form_marker':_form_marker(request),'invitation':r,'message':message})
