"""Commission source-level policies through the owner console, not per listing."""
import json
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from django.http import HttpResponseForbidden, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .models import OpportunityPublisherGrant056Y
from .autonomous_source_rules056 import grants
from .publisher_directory_rules056 import overlap
from .services import record_event

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def console(request):
    if not request.user.is_active or not request.user.is_superuser:return HttpResponseForbidden()
    if request.method=='POST':
        action=request.POST.get('action')
        try:
            with transaction.atomic():
                # Serialize owner review requests across existing owner accounts.
                list(get_user_model().objects.select_for_update().filter(is_superuser=True).order_by('pk').values_list('pk',flat=True))
                if action=='commission':
                    if request.POST.get('attest')!='yes':raise ValueError('Explicit permission review is required')
                    raw=request.POST.get('declaration','');parsed=grants(raw,timezone.now())
                    if len(parsed)!=1 or parsed[0]['domain']!='opportunities':raise ValueError('Exactly one current opportunity publisher grant required')
                    p=parsed[0];declaration=json.loads(raw)[0]
                    from .autonomous_opportunities056 import policies
                    if any(overlap(p,other) for other in policies()):raise ValueError('Existing active scope overlaps this grant')
                    row=OpportunityPublisherGrant056Y.objects.create(digest=p['digest'],declaration=declaration,reviewed_by=request.user)
                    record_event(key=f'opportunity.publisher.commissioned:{row.pk}',kind='opportunity.publisher.commissioned',payload={'grant_id':row.pk,'actor':str(request.user.pk)})
                elif action=='revoke':
                    row=OpportunityPublisherGrant056Y.objects.select_for_update().filter(pk=int(request.POST.get('id','0')),active=True).first()
                    if row is None:raise ValueError('Active grant not found')
                    row.active=False;row.save(update_fields=['active'])
                    record_event(key=f'opportunity.publisher.revoked:{row.pk}',kind='opportunity.publisher.revoked',payload={'grant_id':row.pk,'actor':str(request.user.pk)})
                else:raise ValueError('Unknown action')
        except (ValueError,TypeError,KeyError,AttributeError,IntegrityError):return HttpResponseBadRequest('Grant refused: invalid, expired, duplicate, overlapping or unreviewed publisher scope. No source activated.')
        return redirect('cw_publishers056y')
    return render(request,'cwic/publisher_owner056y.html',{'rows':OpportunityPublisherGrant056Y.objects.order_by('-pk')[:100]})
