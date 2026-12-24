"""Narrow owner replay endpoint; existing sensitive workflow permissions remain unchanged."""
import time
from django.conf import settings
from django.db import transaction
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden, HttpResponse, Http404
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from .models import OwnerMFA
from .owner_mfa055d import verified
from .recovery056 import approve_replay

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_POST
@csrf_protect
def replay(request, pk):
    if not settings.CWIC_CANDIDATE_ENABLED: raise Http404()
    user=request.user
    if not (user.is_active and user.is_staff and user.is_superuser and settings.CW_OWNER_MFA_REQUIRED):return HttpResponseForbidden()
    if not verified(request,OwnerMFA.objects.filter(user=user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:
        return HttpResponseForbidden('Fresh owner MFA required; reload the approval board after verification.')
    if request.POST.get('confirm')!='yes':return HttpResponse('Explicit confirmation required.',status=400)
    try:
        with transaction.atomic():
            from .owner_mfa055d import locked_owner_write
            if not locked_owner_write(request):return HttpResponseForbidden('Owner authorization changed.')
            approve_replay(user,pk)
    except ValueError:return HttpResponse('Receipt is not eligible for replay; reload the approval board.',status=409)
    return redirect('cw_owner_domain056',board='recovery')
