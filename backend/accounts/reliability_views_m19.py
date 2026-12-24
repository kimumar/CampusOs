from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.conf import settings
from .owner_views056 import owner
from .reliability_m19 import snapshot

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def reliability(request):
    if not owner(request):return HttpResponseForbidden()
    from .business_views_m09 import fresh
    if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
    from cwic.owner_metrics055c import owner_metrics
    budget=owner_metrics()['budget']
    from cwic.models import DomainEvent
    scans=list(DomainEvent.objects.filter(kind='engineering.m19_scanner_summary').order_by('-pk')[:10])
    return render(request,'accounts/reliability_m19.html',{'metrics':snapshot(),'budget':budget,'scans':scans,'verified_build':settings.CW_M19_VERIFIED_UPDATE_BUILD,'installments_enabled':settings.CW_M15_SPONSOR_INSTALLMENTS_ENABLED})
