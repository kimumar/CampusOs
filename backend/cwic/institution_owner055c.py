from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render,redirect
from django.http import HttpResponseForbidden,JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from django.core.exceptions import ValidationError
from .models import InstitutionalNoticeCandidate
from .institution_discovery055c import publish_reviewed

@staff_member_required(login_url='/admin/login/')
@require_http_methods(['GET','POST'])
@csrf_protect
def review_notices(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    if request.method=='POST':
        try:
            if request.POST.get('confirm')!='yes':raise ValueError('Review required')
            publish_reviewed(request.user,int(request.POST['id']),request.POST['digest'])
        except PermissionError:return HttpResponseForbidden('Broad announcement publication is retired.')
        except (ValueError,KeyError,ValidationError):return JsonResponse({'detail':'Review changed or approval invalid; reload candidate'},status=409)
        return redirect('/control/cwic/institutional-notices/')
    response=render(request,'cwic/institution_review055c.html',{'candidates':InstitutionalNoticeCandidate.objects.filter(status='review',source__approved=True).select_related('source__university').order_by('-fetched_at','pk')[:30]});response['Cache-Control']='private, no-store';return response
