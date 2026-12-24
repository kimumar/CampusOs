import io, json
from django.contrib.admin.views.decorators import staff_member_required
from django.core.management import call_command
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def status(request):
    if not request.user.is_superuser or not request.user.is_active:
        return HttpResponseForbidden()
    output = io.StringIO()
    call_command('cwic_opportunity_status056', stdout=output)
    return JsonResponse(json.loads(output.getvalue()))

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def dashboard(request):
    if not request.user.is_active or not request.user.is_superuser:return HttpResponseForbidden()
    output=io.StringIO();call_command('cwic_opportunity_status056',stdout=output)
    data=json.loads(output.getvalue())
    return render(request,'cwic/opportunity_dashboard056y.html',{'data':data})
