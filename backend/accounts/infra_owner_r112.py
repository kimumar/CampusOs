"""Owner-only budget evidence actions; does not initiate or authorize a payment."""
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from django.db import DatabaseError
from django.utils import timezone
from .infra_budget_r96 import owner_valid, current_budget, observe_budget, observe_provider
from .infra_reservation_r97 import reserve_obligation, settle_obligation
from .provider_credit_r94 import change_allowance
from .provider_credit_rules_r94 import CAPS, window
from .models import InfrastructureReservationR97, ProviderCreditMonthR94



@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def dashboard(request):
    from .business_views_m09 import fresh, exact_int
    if not owner_valid(request.user):return HttpResponseForbidden()
    error=''
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA over HTTPS required.')
        data=request.POST; action=data.get('action'); evidence=data.get('evidence')
        def number(key):return exact_int(data.get(key))
        try:
            if data.get('confirm')!='yes':raise ValueError('Confirm external evidence and no new expenditure.')
            if action=='budget':
                observe_budget(request.user,actual=number('actual'),committed=number('committed'),reserved=number('reserved'),
                    projected=number('projected'),ledger_overlap=number('ledger_overlap'),matched_keys=data.get('matched_keys','').split(),evidence=evidence)
            elif action=='reserve':
                if data.get('existing')!='yes':raise ValueError('Existing approved obligation required.')
                reserve_obligation(request.user,key=data.get('key'),amount=number('amount'),purpose=data.get('purpose'),evidence=evidence)
            elif action=='settle':settle_obligation(request.user,key=data.get('key'),amount=number('amount'),evidence=evidence)
            elif action in ('approve','revoke'):
                change_allowance(request.user,provider=data.get('provider'),action=action,daily=number('daily') if action=='approve' else None,
                    monthly=number('monthly') if action=='approve' else None,evidence=evidence,confirmed=data.get('hard_cap')=='yes')
            elif action=='provider':
                if data.get('provider') not in CAPS:raise ValueError('Unknown provider')
                observe_provider(request.user,provider=data.get('provider'),remaining=number('remaining'),hard_cap=data.get('hard_cap')=='yes',evidence=evidence)
            else:raise ValueError('Invalid action')
            return redirect('cw_infra_owner_r112')
        except ValueError as exc:error=str(exc)
        except DatabaseError:error='Evidence was not recorded. Refresh and retry after database recovery.'
    month,_=window(timezone.now())
    from campus_gigs.models import MaintenanceRun
    from datetime import datetime,timezone as utc
    mail_attempts=MaintenanceRun.objects.filter(task='essential_mail_r113',started_at__gte=datetime(month.year,month.month,1,tzinfo=utc.utc)).count()
    from .infra_evidence_review_r115 import review
    evidence_review=review()
    return render(request,'accounts/infra_owner_r112.html',{'evidence_review':evidence_review,'essential_mail_attempts':mail_attempts,'budget':current_budget(),'caps':sorted(CAPS.items()),
        'allowances':ProviderCreditMonthR94.objects.filter(month=month).order_by('provider'),
        'obligations':InfrastructureReservationR97.objects.order_by('-created_at')[:100], 'error':error},status=400 if error else 200)
