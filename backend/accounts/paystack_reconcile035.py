"""Read-only bounded Paystack receipt audit; no financial mutations."""
import json
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler
from urllib.parse import quote,urlencode
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from accounts.models import SubscriptionPayment
from accounts.payment_guard034 import receipt_matches,REFERENCE
from campus_gigs.models import MaintenanceRun
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('Unexpected provider redirect')
def get(path):
    if not settings.PAYSTACK_SECRET_KEY:raise ValueError('Paystack key missing')
    req=Request('https://api.paystack.co/'+path,headers={'Authorization':'Bearer '+settings.PAYSTACK_SECRET_KEY,'Accept':'application/json'})
    with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=15) as res:data=res.read(4000001)
    if len(data)>4000000:raise ValueError('Response too large')
    obj=json.loads(data)
    if obj.get('status') is not True:raise ValueError('Provider request unsuccessful')
    return obj

def pages(path,params=None,limit=10):
    for page in range(1,limit+1):
        obj=get(path+'?'+urlencode({**(params or {}),'page':page,'perPage':100}));rows=obj['data']
        if not isinstance(rows,list):raise ValueError('Unexpected provider list')
        yield from rows
        if not rows or page>=int((obj.get('meta') or {}).get('pageCount',page)):return
    raise ValueError('Provider pagination incomplete')

def audit(limit=50):
    if not 1<=limit<=100:raise ValueError('Limit must be 1–100')
    if not settings.PAYSTACK_SECRET_KEY:raise ValueError('Paystack key missing')
    run=MaintenanceRun.objects.create(task='paystack035_audit');results=[]
    try:
        settled=set()
        for batch in pages('settlement',{'status':'success'},5):
            if batch.get('status')!='success' or batch.get('domain')!='live' or type(batch.get('id')) is not int:continue
            for tx in pages('settlement/'+str(batch['id'])+'/transactions'):
                if tx.get('reference') and tx.get('currency')=='NGN' and type(tx.get('amount')) is int:settled.add((tx['reference'],tx['amount']))
        for p in SubscriptionPayment.objects.filter(verified=True,external_reference__startswith='cw_').select_related('user').order_by('-pk')[:limit]:
            if not REFERENCE.fullmatch(p.external_reference):continue
            result='receipt_unverified'
            try:
                receipt=get('transaction/verify/'+quote(p.external_reference,safe=''))['data']
                if receipt_matches(receipt,p.external_reference,p.amount_ngn*100,p.user.email):
                    result='test_or_unknown_domain' if receipt.get('domain')!='live' else 'settlement_not_found'
                    if receipt.get('domain')=='live' and (p.external_reference,p.amount_ngn*100) in settled:result='settlement_match_review_refunds_and_disputes'
            except Exception:result='provider_review_required'
            results.append({'payment_id':p.pk,'status':result})
        run.status='success';run.details={'records':results,'scope':'bounded read-only audit; refund/dispute review required'}
    except Exception as exc:run.status='failed';run.details={'error':type(exc).__name__,'records':[]}
    run.finished_at=timezone.now();run.save(update_fields=['status','details','finished_at']);return run
@staff_member_required(login_url='/admin/login/')
def dashboard(request):
    if not request.user.is_superuser:return HttpResponseForbidden('Owner only')
    return render(request,'accounts/paystack_audit035.html',{'run':MaintenanceRun.objects.filter(task='paystack035_audit').order_by('-pk').first()})
