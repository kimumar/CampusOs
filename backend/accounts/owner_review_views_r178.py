from django.conf import settings
from hashlib import sha256
from django.core import signing
from django.db import transaction
from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpResponseForbidden,HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET,require_http_methods
from django.views.decorators.csrf import csrf_protect
from .business_views_m09 import fresh,exact_int
from .support_chat_r180 import review_snapshot
from .executive_rules_r175 import owner_allowed
from .owner_review_r178 import ticket_context,class_history

def session_binding(request):
    if not request.session.session_key:raise PermissionError('Session required')
    return sha256(request.session.session_key.encode()).hexdigest()

def permitted(request):
    return settings.CWIC_CANDIDATE_ENABLED and owner_allowed(request.user) and fresh(request)

@never_cache
@csrf_protect
@require_http_methods(["GET","POST"])
def support(request,ticket_id,draft_id):
    if not permitted(request):return HttpResponseForbidden('Fresh owner MFA required')
    try:
        if request.method=='POST':
            if draft_id==0:raise ValueError('Prepare a reviewed draft first')
            from .support_chat_r180 import publish_reviewed
            if set(request.POST)!={'csrfmiddlewaretoken','review_token','confirm'} or any(len(request.POST.getlist(k))!=1 for k in request.POST) or request.POST.get('confirm')!='send':raise ValueError('Explicit confirmation required')
            review=signing.loads(request.POST['review_token'],salt='cw.support.reply.r180',max_age=300)
            if not isinstance(review,dict) or review.get('actor')!=str(request.user.pk) or review.get('ticket')!=ticket_id or review.get('draft')!=draft_id or review.get('session')!=session_binding(request):raise ValueError('Review mismatch')
            if not permitted(request):raise PermissionError('Fresh owner MFA required')
            publish_reviewed(request.user,ticket_id,draft_id,review['revision'])
            from django.http import HttpResponse
            return HttpResponse('Reviewed reply sent. Ticket remains open.')
        with transaction.atomic():
            from .models import SupportTicket
            ticket=SupportTicket.objects.select_for_update().get(pk=ticket_id)
            ctx={'ticket':ticket,'draft_id':0} if draft_id==0 else ticket_context(request.user,ticket_id,draft_id)
            ctx['thread_revision']=review_snapshot(ctx['ticket'])
            ctx['thread']=list(ctx['ticket'].chat_messages.order_by('pk')[:100])
            if draft_id:ctx['review_token']=signing.dumps({'actor':str(request.user.pk),'ticket':ticket_id,'draft':draft_id,'revision':ctx['thread_revision'],'session':session_binding(request)},salt='cw.support.reply.r180')
    except PermissionError:return HttpResponseForbidden('Owner access required')
    except (signing.BadSignature,ObjectDoesNotExist,ValueError,TypeError,KeyError):return HttpResponseBadRequest('Draft or support ticket changed. Review a new draft.')
    return render(request,'accounts/owner_support_draft_r178.html',ctx)

@never_cache
@require_GET
def representatives(request):
    if not permitted(request):return HttpResponseForbidden('Fresh owner MFA required')
    ctx={}
    if request.GET:
        try:ctx=class_history(request.user,exact_int(request.GET['unit']),request.GET['level'],before_id=exact_int(request.GET['before']) if 'before' in request.GET else None)
        except (ObjectDoesNotExist,ValueError,TypeError,KeyError):return HttpResponseBadRequest('Choose an exact class unit and level.')
    return render(request,'accounts/owner_rep_history_r178.html',ctx)
