"""Account-owned selection for native and same-origin student browser."""
from django.http import HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .student_web_r133 import student_route, _marker_valid, _form_marker
from .university_preference_m27a import selection, set_selection

@api_view(['GET','PATCH'])
@permission_classes([IsAuthenticated])
def api(request):
    u=request.user
    if not u.is_active or not u.email_verified or u.is_staff or u.is_superuser:
        return Response({'detail':'Active student account required'},status=403)
    try:
        if request.method=='PATCH':
            if not hasattr(request.data,'keys') or set(request.data.keys())!={'university_id'}:
                raise ValueError('Only university selection is accepted')
            set_selection(u,request.data['university_id'])
        response=Response(selection(u,request.query_params.get('q','')))
    except (ValueError,TypeError,KeyError):
        response=Response({'detail':'Invalid university selection'},status=400)
    except PermissionError:
        response=Response({'detail':'Active student account required'},status=403)
    response['Cache-Control']='private, no-store'
    return response

@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def page(request):
    if request.method=='POST':
        if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
        try:
            raw=request.POST.get('university_id','')
            set_selection(request.user,int(raw) if raw else None)
        except (ValueError,TypeError):return HttpResponseBadRequest('Unknown university')
        except PermissionError:return HttpResponseForbidden('Active student account required')
        return redirect('cw_university_preference_m27a')
    return render(request,'accounts/university_preference_m27a.html',{'browser_access':request.cw_browser_access,'data':selection(request.user,request.GET.get('q','')), 'form_marker':_form_marker(request)})
