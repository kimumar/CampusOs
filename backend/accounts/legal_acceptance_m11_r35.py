"""Shared latest-version acknowledgement; never fabricate consent for an account."""
from django.db import transaction
from django.utils import timezone
from cwic.models import PolicyDocument, PolicyAcceptance
from cwic.legal_digest_r19 import document_digest
from .remote_m11_r12 import locked


def documents():
    q=PolicyDocument.objects.filter(published_at__lte=timezone.now()).exclude(key__startswith='optional-').exclude(key='whatsapp-partner-agreement').order_by('key','-version')
    latest={}
    for row in q.iterator():latest.setdefault(row.key,row)
    return list(latest.values())


def status(user):
    rows=documents()
    accepted=set(PolicyAcceptance.objects.filter(user=user,document_id__in=[r.pk for r in rows]).values_list('document_id',flat=True))
    return [{'id':r.pk,'key':r.key,'version':r.version,'title':r.title,'body':r.body,'document_sha256':document_digest(r.key,r.version,r.title,r.body),'accepted':r.pk in accepted} for r in rows]


@transaction.atomic
def acknowledge(user,pid,digest):
    if not user.is_active or not user.email_verified:raise PermissionError('Verified account required')
    locked()
    if type(pid) is not int or not 0<pid<2**63:raise ValueError('Invalid document identity')
    row=PolicyDocument.objects.filter(pk=pid,published_at__lte=timezone.now()).exclude(key__startswith='optional-').exclude(key='whatsapp-partner-agreement').first()
    if row is None:raise LookupError('Unknown document')
    if row.pk not in {r.pk for r in documents()}:raise RuntimeError('Policy superseded; reload')
    expected=document_digest(row.key,row.version,row.title,row.body)
    if not isinstance(digest,str) or digest!=expected:raise RuntimeError('Review the exact current document before acknowledging')
    acceptance,_=PolicyAcceptance.objects.get_or_create(user=user,document=row)
    return {'accepted':True,'document_sha256':expected,'accepted_at':acceptance.accepted_at}


def pending(user):
    return [{'id':r['id'],'key':r['key'],'version':r['version'],'title':r['title']} for r in status(user) if not r['accepted']]


from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.shortcuts import render,redirect
from django.http import HttpResponseForbidden

@never_cache
@login_required(login_url='/join/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def web(request):
    if not request.user.is_active or not request.user.email_verified:return HttpResponseForbidden()
    from .browser_entitlement_r200 import current_student,snapshot,unchanged
    from django.db import DatabaseError
    before=None
    if not (request.user.is_staff or request.user.is_superuser):
        try:request.user=current_student(request);before=snapshot(request,request.user)
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    error=''
    if request.method=='POST':
        try:
            acknowledge(request.user,int(request.POST.get('id','')),request.POST.get('document_sha256'))
            return redirect('cw_legal_acknowledge_r35')
        except (ValueError,LookupError,RuntimeError,PermissionError):error='Document changed or acknowledgement rejected. Review the latest text.'
    from .legal_pricing_m09_r31 import disclosure
    rows=status(request.user)
    for row in rows:row['current_price_disclosure']=disclosure(row['key'])
    response=render(request,'accounts/legal_acknowledge_r35.html',{'documents':rows,'error':error,'browser_access':before})
    if before:
        try:
            if not unchanged(before,snapshot(request)):return HttpResponseForbidden('Account or access changed. Reopen.')
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    return response


def registration_documents():
    from .legal_pricing_m09_r31 import disclosure
    return [{'id':r.pk,'key':r.key,'title':r.title,'version':r.version,'body':r.body,
             'document_sha256':document_digest(r.key,r.version,r.title,r.body),
             'current_price_disclosure':disclosure(r.key)} for r in documents() if r.key in ('terms','privacy')]


def registration_proof(supplied):
    """Caller holds publication lock through creation and recording consent."""
    rows=registration_documents();expected={str(r['id']):r['document_sha256'] for r in rows}
    if supplied is None:supplied={}
    if not isinstance(supplied,dict) or supplied!=expected:raise ValueError('Review and accept the latest published registration documents')
    return [r['id'] for r in rows]


def record_registration(user,ids):
    for pk in ids:PolicyAcceptance.objects.get_or_create(user=user,document_id=pk)


from django.http import JsonResponse
from django.views.decorators.http import require_GET

@never_cache
@require_GET
def registration_manifest(request):
    return JsonResponse({'documents':registration_documents()})
