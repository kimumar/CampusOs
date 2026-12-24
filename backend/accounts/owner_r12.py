"""Owner control centre extension; all mutations require fresh owner MFA."""
import json
from datetime import date
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import ObjectDoesNotExist,ValidationError
from django.db import IntegrityError
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from cwic.models import DomainEvent,PolicyDocument
from . import remote_m11_r12 as remote,performance_m12_r12 as performance,invoices_m15_r12 as invoices
from .business_views_m09 import fresh,exact_int
from .owner_views056 import owner

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def control(request):
    if not owner(request):return HttpResponseForbidden()
    notice='';result=None
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
        p=request.POST;action=p.get('action');actor=request.user
        try:
            if action=='remote':result=remote.publish(actor,json.loads(p['configuration']),exact_int(p['expected']),p['reason']).pk
            elif action=='content':
                from .remote_content_m11_r35 import publish
                result=publish(actor,exact_int(p['expected']),json.loads(p['content']),p['reason']).pk
            elif action=='legal':result=remote.publish_legal(actor,p['key'],p['title'],p['body'],exact_int(p['expected'])).pk
            elif action=='weekly_preview':result=performance.report(date.fromisoformat(p['week']))
            elif action=='weekly_snapshot':result=performance.snapshot(actor,date.fromisoformat(p['week']),p['reason']).payload
            elif action=='invoice_issue':result=invoices.projection(invoices.issue(actor,exact_int(p['id']),parse_datetime(p['due'])))
            elif action in ('invoice_collect','invoice_credit_note'):
                from .sponsor_invoice_r14 import receive,credit_note
                if p.get('attest')!='yes':raise ValueError('Independent evidence review required')
                args=(actor,exact_int(p['id']),exact_int(p['statement']),p['evidence'])
                result=receive(*args).pk if action=='invoice_collect' else credit_note(*args,p['reason']).payload
            elif action in ('sponsor_recognize_r38','sponsor_consumed_refund_r38'):
                from .sponsorship_accounting_r38 import recognize,consumed_refund
                fn=recognize if action=='sponsor_recognize_r38' else consumed_refund
                value=exact_int(p['amount_kobo'] if action=='sponsor_recognize_r38' else p['statement'])
                result=fn(actor,exact_int(p['id']),value,p['evidence'],p['reason'],p.get('attest')=='yes').payload
            elif action=='invoice_void':result=invoices.void(actor,exact_int(p['id']),p['reason']).pk
            elif action=='cost_recovery':
                from .cost_recovery_m15_r12 import recover
                result=recover(actor,exact_int(p['id']),exact_int(p['statement']),p['kind'],p['evidence'],p.get('attest')=='yes').payload
            elif action=='offer_order_review':
                from .play_promotion_review_r14 import review
                result=review(actor,p['offer'],p['order_id'],exact_int(p['amount_kobo']))
            elif action in ('google_promotion_approve','google_promotion_pause'):
                from .google_promotion_r45 import approve,pause
                if action=='google_promotion_pause':result=pause(actor,p['offer'],p['reason']).payload
                else:result=approve(actor,p['offer'],p['expected'],budget=exact_int(p['budget_kobo']),maximum=exact_int(p['max_redemptions']),per_user=exact_int(p['max_per_user']),starts_at=parse_datetime(p['starts_at']),ends_at=parse_datetime(p['ends_at']),reason=p['reason']).payload
            elif action in ('offer_inspect','offer_deactivate'):
                from .google_promotions_m15_r12 import inspect,deactivate
                result=inspect(actor,p['offer']) if action=='offer_inspect' else deactivate(actor,p['offer'],p['expected'],p['reason'])
            else:raise ValueError('Unknown action')
            notice='Operation recorded or reviewed.'
        except (ValueError,TypeError,KeyError,ObjectDoesNotExist,IntegrityError,ValidationError,PermissionError):notice='Operation rejected. Review the submitted fields, approval gates and existing records.'
        except Exception as exc:
            from .google_billing_m01 import GoogleUnavailable
            if not isinstance(exc,GoogleUnavailable):raise
            notice='Provider result unavailable. Inspect the operation and provider readback before retry.'
    revision,config=remote.current();invoice_rows=[]
    for event in DomainEvent.objects.filter(kind='business.sponsorship_invoice_r12').order_by('-pk')[:100]:
        try:invoice_rows.append(invoices.projection(event))
        except (ValueError,ObjectDoesNotExist):invoice_rows.append({'invoice_id':event.pk,'state':'review_required'})
    legal=[{'key':k,'version':PolicyDocument.objects.filter(key=k).order_by('-version').values_list('version',flat=True).first() or 0} for k in remote.LEGAL_KEYS]
    from .remote_content_m11_r35 import content,NOTICES
    content_revision,content_data=content()
    weeks=list(DomainEvent.objects.filter(kind='business.weekly_performance_r12').order_by('-pk')[:20])
    for week in weeks:
        failure=performance._latest_failure(week.payload['week'])
        week.refresh_failed=bool(failure and failure.pk>week.pk)
    return render(request,'accounts/owner_r12.html',{'content_slots':sorted(NOTICES),'content_revision':content_revision,'content_data':json.dumps(content_data,indent=2),'revision':revision,'configuration':json.dumps(config,indent=2),'notice':notice,'result':json.dumps(result,indent=2,default=str) if result is not None else '', 'invoices':invoice_rows,'legal':legal,'weeks':weeks})
