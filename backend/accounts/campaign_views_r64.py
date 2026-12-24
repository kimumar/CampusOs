"""Web-only owner and verified business portal; no student placements in Group C."""
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponseForbidden, Http404
from django.shortcuts import render, redirect
from django.urls import reverse
from .paystack_service import PaystackUnavailable
from . import campaign_checkout_r66 as checkout, campaign_noncash_r66 as noncash, commercial_advance_r66 as advance
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from cwic.models import University
from .business_views_m09 import fresh, exact_int
from .owner_views056 import owner
from . import campaigns_r64 as svc
from .campaign_rules_r64 import PLACEMENTS
from . import listing_service_r163 as listings
from .listing_rules_r163 import TEXT_LIMITS, MEDIA_FIELDS
from . import campaign_finance_r65 as finance
from .campaign_readiness_r65 import readiness

from .worker_run056y import WorkerStop

ERRORS=(WorkerStop,ValueError,TypeError,KeyError,PermissionError,ObjectDoesNotExist,ValidationError,IntegrityError,PaystackUnavailable,OverflowError,AttributeError)

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def control(request):
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
        p=request.POST;a=request.user
        if getattr(request,'cw_listing_upload_rejected',False):return HttpResponseForbidden('Upload exceeds capacity.')
        try:
            action=p['action'];expected=exact_int(p['expected'])
            from cwic.owner_mfa055d import locked_owner_write
            from contextlib import nullcontext
            def authorize_write():
                if not locked_owner_write(request):raise PermissionError('Owner authorization changed')
            local_financial=action in {'listing_rate','package','invoice','award','advance','advance_provider','opay_bank_credit','opay_grouped_credit','opay_final_reversal','reserve_declare','reserve_post','reserve_award','advance_return','dispute_clear','chargeback_restore','provider_reversal','settlement_hold','settlement_hold_zero','provider_zero_clearing','provider_batch','noncash_award','noncash_fulfil','posting'}
            with (transaction.atomic() if local_financial else nullcontext()):
                if local_financial:authorize_write()
                if action=='partner':svc.review_partner(a,p['identity'],expected,p['decision'],p['evidence'])
                elif action=='employer_review':
                    from .employer_intake_r73 import review
                    review(a,p['identity'],expected,p['decision'],p['evidence'],p.get('attested')=='yes')
                elif action=='employer_publish':
                    from .employer_publication_r74 import publish
                    publish(a,p['identity'],expected,p['evidence'],p.get('attested')=='yes',parse_datetime(p['deadline']),p.get('state',''),p['eligibility'],p['compensation'],p['category'])
                elif action=='listing_rate':listings.publish_rate(a,expected,exact_int(p['amount']),exact_int(p['days']),p['reason'])
                elif action=='listing_draft':listings.save_draft(a,p['partner'],p.get('identity',''),expected,_creative_post(p),request.FILES,as_owner=True)
                elif action=='listing_publish':listings.publish_listing(a,p['identity'],expected,p['reason'])
                elif action=='package':svc.publish_package(a,p.get('identity',''),expected,p['title'],p['kind'],p['placement'],exact_int(p['amount']),exact_int(p['days']),exact_int(p['frequency']),p.get('enabled')=='yes')
                elif action=='availability':
                    from .commercial_availability_m27c import publish,DEFAULT
                    publish(a,expected,{k:p.get(k)=='yes' for k in DEFAULT},p['reason'])
                elif action=='switch':svc.set_category(a,p['kind'],expected,p.get('enabled')=='yes')
                elif action=='campaign':svc.review_campaign(a,p['identity'],expected,p['decision'],exact_int(p['agreement']) if p.get('agreement') else None,p['reason'],p.get('contract_digest',''))
                elif action=='invoice':finance.issue(a,p['identity'],expected,parse_datetime(p['signed_at']),p['evidence'],exact_int(p.get('prize_kobo','0')),p.get('attested')=='yes')
                elif action=='award':finance.approve_award(a,p['identity'],p['winner'],exact_int(p['amount']),p['evidence'],p.get('attested')=='yes')
                elif action=='advance':advance.receive(a,exact_int(p['agreement']),exact_int(p['statement']),p['evidence'],p.get('attested')=='yes',provider_gross=exact_int(p['provider_gross']) if p.get('provider_gross') else None)
                elif action=='advance_provider':advance.receive(a,exact_int(p['agreement']),exact_int(p['statement']),p['evidence'],p.get('attested')=='yes',provider=True,provider_gross=exact_int(p['provider_gross']) if p.get('provider_gross') else None)
                elif action in ('reserve_declare','reserve_post','reserve_award'):
                    from . import ambassador_prize_r68 as prize
                    svc.require_revision(svc.latest('campaign',p['identity']),expected)
                    if action=='reserve_declare':prize.declare(a,p['identity'],exact_int(p['amount']),p['evidence'],p.get('attested')=='yes')
                    elif action=='reserve_award':prize.approve(a,p['identity'],p['winner'],exact_int(p['amount']),p['evidence'],p.get('attested')=='yes')
                    else:prize.post(a,p['identity'],p['operation'],exact_int(p['statement']),p['evidence'],p.get('attested')=='yes',p.get('winner',''))
                elif action=='opay_bank_credit':
                    from .opay_bank_m51a import fund
                    fund(a,p['identity'],expected,exact_int(p['statement']),p['report_evidence'],p['evidence'],p['order'],exact_int(p['gross']),exact_int(p['fee']),exact_int(p['net']),parse_datetime(p['paid_at']),p.get('attested')=='yes')
                elif action=='opay_grouped_credit':
                    import json
                    from .payment_guard034 import _unique_object,_invalid_constant
                    from .campaign_settlement_r67 import settle
                    raw=p['opay_allocations']
                    if len(raw)>65536:raise ValueError('Oversized reviewed report')
                    items=json.loads(raw,object_pairs_hook=_unique_object,parse_constant=_invalid_constant)
                    if type(items) is not list or len(items)>100 or any(type(x) is not dict or type(x.get('gross')) is not int or (not isinstance(x.get('campaign'),str) and type(x.get('agreement')) is not int) for x in items):raise ValueError('Invalid allocation items')
                    allocations='\n'.join(f"{x['campaign']},{x['gross']}" for x in items if 'campaign' in x)
                    settle(a,exact_int(p['statement']),p['evidence'],allocations,p.get('attested')=='yes',opay_report={'digest':p['report_evidence'],'items':items})
                elif action=='opay_final_reversal':
                    from .opay_commercial_reversal_m51a import post
                    post(a,p['identity'],expected,exact_int(p['statement']),p['case_id'],p['kind'],exact_int(p['amount']),parse_datetime(p['occurred_at']),p['report_evidence'],p['evidence'],p.get('attested')=='yes',p['reason'],exact_int(p['fee_part']),allocations=p.get('reversal_allocations',''))
                elif action=='advance_return':advance.return_advance(a,exact_int(p['advance']),exact_int(p['statement']),p['evidence'],p.get('attested')=='yes')
                elif action=='checkout_verify':checkout.confirm(a,p['identity'],owner=True,authorize_commit=authorize_write)
                elif action=='dispute_clear':
                    from .campaign_case_clearance_r68 import clear
                    clear(a,exact_int(p['case_id']),p['decision_evidence'],p['bank_evidence'],p.get('attested')=='yes')
                elif action=='chargeback_restore':
                    from .campaign_chargeback_restore_m27a import restore
                    svc.require_revision(svc.latest('campaign',p['identity']),expected)
                    restore(a,p['identity'],exact_int(p['original_posting']),exact_int(p['statement']),p['decision_evidence'],p['evidence'],exact_int(p['fee_part']),exact_int(p['earned_part']),p['reason'],p.get('attested')=='yes')
                elif action=='provider_reversal':
                    from .campaign_reversals_r67 import settle
                    settle(a,exact_int(p['case_id']),exact_int(p['statement']),p['evidence'],exact_int(p['fee_part']),p['reason'],p.get('attested')=='yes',advance_id=exact_int(p['advance_id']) if p.get('advance_id') else None,allocations=p.get('reversal_allocations',''))
                elif action=='settlement_hold':
                    from .settlement_exception_r73 import hold
                    hold(a,exact_int(p['statement']),exact_int(p['provider_batch_id']),p['evidence'],p['reason'])
                elif action=='settlement_hold_zero':
                    from .settlement_exception_r73 import hold_zero
                    hold_zero(a,exact_int(p['provider_batch_id']),p['evidence'],p['reason'],parse_datetime(p['occurred_at']) if p.get('occurred_at') else None)
                elif action=='provider_zero_clearing':
                    from .zero_clearing_r77 import settle_zero
                    settle_zero(a,exact_int(p['provider_batch_id']),p['evidence'],p['allocations'],p['deductions'],parse_datetime(p['occurred_at']),p.get('attested')=='yes',include_subscriptions=p.get('zero_include_subscriptions')=='yes',netted_cases=p.get('zero_netted_cases',''))
                elif action=='provider_batch':
                    from .campaign_settlement_r67 import settle
                    settle(a,exact_int(p['statement']),p['evidence'],p['allocations'],p.get('attested')=='yes',provider_batch_id=exact_int(p['provider_batch_id']) if p.get('provider_batch_id') else None,deductions=p.get('deductions',''),include_subscriptions=p.get('include_subscriptions')=='yes',netted_cases=p.get('netted_cases',''),reviewed_deductions=p.get('reviewed_deductions')=='yes')
                elif action=='noncash_award':noncash.approve(a,p['identity'],p['winner'],p['description'],p['evidence'],p.get('attested')=='yes')
                elif action=='noncash_fulfil':noncash.fulfil(a,p['identity'],exact_int(p['award']),p['evidence'],p.get('attested')=='yes')
                elif action=='posting':finance.post(a,p['identity'],p['operation'],p['evidence'],statement_id=exact_int(p['statement']) if p.get('statement') else None,bucket=p.get('bucket',''),attested=p.get('attested')=='yes',winner_id=p.get('winner') or None,reason=p['reason'],amount_kobo=exact_int(p['amount_kobo']) if p.get('amount_kobo') else None,cutoff=parse_datetime(p['cutoff']) if p.get('cutoff') else None)
                else:raise ValueError('Unknown action')
            return redirect('cw_owner_commercial_r64')
        except ERRORS:notice='Operation rejected. Check the current revision, contract and approval details.'
    switches=[{'kind':k,'row':svc.latest('switch',k)} for k in PLACEMENTS]
    from cwic.models import ProviderCase055l
    commercial_cases=ProviderCase055l.objects.filter(snapshot__commercial_campaign__isnull=False).order_by('-updated_at')[:100]
    subscription_cases=ProviderCase055l.objects.filter(snapshot__commercial_campaign__isnull=True,status__in=['review','recorded']).order_by('-updated_at')[:100]
    from .case_progress_r74 import progress
    from campus_gigs.models import CareerCategory
    case_progress=[progress(c) for c in list(commercial_cases)+list(subscription_cases)]
    audit=None
    if request.GET.get('reconcile')=='1':
        from .commercial_audit_r67 import audit_summary
        audit=audit_summary()
    from .settlement_exception_r73 import queue
    from .campaign_accounting_m27a import verified_claim_projection, agreement_projection
    campaigns=[svc.campaign_summary(r) for r in svc.rows('campaign')]
    for c in campaigns:
        if c['direct']:
            from cwic.models import DomainEvent
            c['chargeback_postings']=list(DomainEvent.objects.filter(kind=finance.POSTING,payload__campaign=c['id'],payload__operation__in=('provider_refund','provider_refund_allocate'),payload__provider_case__in=list(ProviderCase055l.objects.filter(kind='dispute',status='recorded',snapshot__commercial_campaign=c['id']).values_list('pk',flat=True))).order_by('-pk')[:100])
        if c['direct'] and c['terms']['kind'] in ('campus_business','event'):
            try:c['accounting_m27a']=verified_claim_projection(c['id'],state=c['direct'])
            except ERRORS:c['accounting_m27a_conflict']=True
        elif c.get('agreement') and c['terms']['kind'] in ('campus_business','event'):
            try:c['accounting_m27a']=agreement_projection(c['id'],c['agreement'])
            except ERRORS:c['accounting_m27a_conflict']=True
    from .commercial_availability_m27c import current
    from .commercial_metrics_m27c import internal_metrics
    from cwic.institution_targeting_r174 import cohort_report
    from .opay_contract_m51a import LIVE_CONTRACT_ACCEPTED
    from .opay_grouped_rules_r350 import GROUPED_SETTLEMENT_CONTRACT_ACCEPTED
    availability_revision,availability=current()
    return render(request,'accounts/commercial_owner_r64.html',{'availability_revision':availability_revision,'availability':availability,'internal_metrics':internal_metrics(),'institution_activity':cohort_report(request.user),'notice':notice,'partners':svc.rows('partner'),'packages':svc.rows('package'),
        'campaigns':campaigns,'opay_grouped_ready':LIVE_CONTRACT_ACCEPTED and GROUPED_SETTLEMENT_CONTRACT_ACCEPTED,'listing_rate_revision':listings.current_rate()[0],'listing_rate':listings.current_rate()[1],'listing_drafts':_drafts(),'switches':switches,'kinds':PLACEMENTS,'readiness':readiness(),'commercial_audit':audit,'commercial_cases':commercial_cases,'settlement_exceptions':queue(),'employer_categories':CareerCategory.objects.order_by('name'),'employer_vacancies':svc.rows('employer_vacancy',limit=200),'subscription_cases':subscription_cases,'case_progress':case_progress})

@never_cache
@login_required(login_url='/join/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def portal(request):
    try:svc.student_account(request.user)
    except PermissionError:return HttpResponseForbidden('A verified business account is required.')
    notice='';opay_instructions=None;opay_live_instructions=False
    from .opay_commercial_live_m51a import available as opay_live_available,start as opay_live_start
    from .opay_checkout_m51a import commercial_available,commercial_receipt,start_commercial,reconcile_commercial
    if request.method=='POST':
        p=request.POST
        if getattr(request,'cw_listing_upload_rejected',False):return HttpResponseForbidden('Upload exceeds capacity.')
        try:
            if p['action']=='apply':svc.apply_partner(request.user,p['name'],p['description'])
            elif p['action']=='employer_submit':
                from .employer_intake_r73 import submit
                submit(request.user,p['title'],p['description'],p['application_url'],p['arrangement'])
            elif p['action']=='employer_withdraw':
                from .employer_intake_r73 import withdraw
                withdraw(request.user,p['identity'],exact_int(p['expected']))
            elif p['action']=='listing_draft':
                from .remote_enforcement_m11_r36 import pending_required
                if pending_required(request.user,{'terms','privacy'}):raise ValueError('Review current terms first')
                listings.save_draft(request.user,str(request.user.pk),p.get('identity',''),exact_int(p.get('expected','0')),_creative_post(p),request.FILES)
            elif p['action']=='submit_plan':
                from .remote_enforcement_m11_r36 import pending_required
                from .campaign_plan_r178 import submit_plan
                if pending_required(request.user,{'terms','privacy'}):raise ValueError('Review current terms first')
                submit_plan(request.user,p['identity'],exact_int(p['expected']))
            elif p['action']=='submit':
                from .remote_enforcement_m11_r36 import pending_required
                if pending_required(request.user,{'terms','privacy'}):raise ValueError('Review current terms first')
                package_id,revision=p['package'].split(':',1)
                selected=p.get('draft','');did,drev=selected.split(':',1) if selected else (None,None)
                svc.submit(request.user,package_id,p.get('title',''),p.get('copy',''),parse_datetime(p['starts_at']),parse_datetime(p['ends_at']),None,exact_int(revision),p.get('renewal_of') or None,p.get('vacancy') or None,did,exact_int(drev) if drev else None,university_ids=[exact_int(x) for x in p.getlist('university') if x],university_ad=p.get('university_ad')=='yes',expected_uad_revision=exact_int(p['uad_revision']) if 'uad_revision' in p else None)
            elif p['action']=='checkout':
                from .remote_enforcement_m11_r36 import pending_required
                if pending_required(request.user,{'terms','privacy'}):raise ValueError('Review current terms first')
                return redirect(checkout.start(request.user,p['identity'],request.build_absolute_uri(reverse('cw_commercial_portal_r64'))))
            elif p['action']=='checkout_verify':checkout.confirm(request.user,p['identity'])
            elif p['action']=='opay_live_checkout':
                opay_instructions=opay_live_start(request.user,p['identity'],p.get('method',''))
                opay_live_instructions=True
                notice='Verify the provider receipt. Campaign funding requires independent bank reconciliation.'
            elif p['action']=='opay_sandbox_checkout':
                opay_instructions=start_commercial(request.user,p['identity'],p.get('method',''))
                notice='Sandbox only. Do not use real funds. No campaign funding or publication is granted.'
            elif p['action']=='opay_sandbox_verify':
                outcome=reconcile_commercial(request.user,p['identity'])
                notice='OPay sandbox receipt: '+outcome+'. No campaign funding or publication is granted.'
            else:raise ValueError('Unknown action')
            if p['action'] not in ('opay_live_checkout','opay_sandbox_checkout','opay_sandbox_verify'):return redirect('cw_commercial_portal_r64')
        except ERRORS:notice='Request rejected. Check your business approval, package and schedule.'
    business=svc.partner(request.user)
    vacancies=svc.rows('employer_vacancy',partner_id=str(request.user.pk),limit=200)
    from campus_gigs.policy import publication_catalogue
    from django.utils import timezone
    from .employer_publication_r74 import SOURCE,source_name
    ids=[v.payload.get('job') for v in vacancies if v.payload.get('state')=='published' and v.payload.get('job')]
    active=set(publication_catalogue(timezone.now()).filter(pk__in=ids,source__access_method=SOURCE,source__name=source_name(request.user.pk)).values_list('external_job_id',flat=True)) if ids else set()
    from .university_ad_config_r176 import current as current_uad
    uad_revision,uad_policy=current_uad()
    campaign_rows=[svc.campaign_summary(r) for r in svc.rows('campaign',partner_id=str(request.user.pk))]
    from .commerce_m01 import sandbox_allowed
    if sandbox_allowed(request.user):
        for row in campaign_rows:
            receipt= commercial_receipt(request.user,row['id'])
            row['opay_sandbox_state']=receipt.state if receipt else ''
    return render(request,'accounts/commercial_portal_r64.html',{'uad_revision':uad_revision,'uad_policy':uad_policy,'notice':notice,'business':business,'employer_vacancies':vacancies,'active_vacancy_ids':active,'packages':[p for p in svc.rows('package') if listings.package_current(p)],'listing_drafts':_drafts(str(request.user.pk)),'listing_rate':listings.current_rate()[1],
        'campaigns':campaign_rows,'opay_available':commercial_available(request.user),'opay_live_available':opay_live_available(request.user),'opay_live_instructions':opay_live_instructions,'opay_instructions':opay_instructions, 'universities':University.objects.order_by('name')[:1000],'checkout_enabled':checkout.enabled()})


@never_cache
@login_required(login_url='/join/login/')
@require_http_methods(['GET'])
def invoice(request,identity):
    row=svc.latest('campaign',identity)
    if not row or (not owner(request) and (not request.user.is_active or not request.user.email_verified or row.payload['partner']!=str(request.user.pk))):raise Http404
    summary=svc.campaign_summary(row)
    if summary['finance_conflict'] or not (summary['direct'] or summary.get('agreement')):raise Http404
    # Partner receipts expose only reconciled sums and dates, not evidence digests or winner identities.
    from cwic.models import DomainEvent
    from .campaign_finance_r65 import POSTING
    entries=[{'operation':x.payload['operation'],'amount_kobo':x.payload['amount_kobo'],'occurred_at':x.payload['occurred_at'],'receipt':x.pk} for x in DomainEvent.objects.filter(kind=POSTING,payload__campaign=identity).order_by('pk')]
    if summary.get('agreement'):
        from .models import CommercialSettlementM15,CommercialRefundM15
        from .commercial_advance_r66 import ADVANCE,RETURN,EARN
        agreement_id=summary['agreement']
        entries=[{'operation':'Advance collection' if x.kind==ADVANCE else 'Advance return','amount_kobo':x.payload['amount_kobo'],'occurred_at':x.created_at,'receipt':'A'+str(x.pk)} for x in DomainEvent.objects.filter(kind__in=(ADVANCE,RETURN),payload__agreement=agreement_id).order_by('pk')]
        entries += [{'operation':'Delivered collection' if not summary['advance'] else 'Recognized delivery','amount_kobo':x.amount_kobo,'occurred_at':x.created_at,'receipt':'M'+str(x.pk)} for x in CommercialSettlementM15.objects.filter(agreement_id=agreement_id).order_by('pk')]
        from .ambassador_prize_r68 import POST
        entries += [{'operation':'Restricted prize '+x.payload['operation'],'amount_kobo':x.payload['amount'],'occurred_at':x.created_at,'receipt':'P'+str(x.pk)} for x in DomainEvent.objects.filter(kind=POST,payload__campaign=identity).order_by('pk')]
        entries += [{'operation':'Refund','amount_kobo':x.amount_kobo,'occurred_at':x.created_at,'receipt':'F'+str(x.pk)} for x in CommercialRefundM15.objects.filter(settlement__agreement_id=agreement_id).order_by('pk')]
    return render(request,'accounts/commercial_invoice_r65.html',{'campaign':summary,'entries':entries})


def _creative_post(p):
    return {**{k:p.get(k,'') for k in TEXT_LIMITS},'contact_consent':p.get('contact_consent')=='yes',**{'remove_'+k:p.get('remove_'+k)=='yes' for k in MEDIA_FIELDS}}


def _drafts(partner_id=None):
    return [r for r in svc.rows('listing_draft',partner_id=partner_id,limit=100) if not r.payload.get('submitted')]


@never_cache
@login_required(login_url='/join/login/')
@require_http_methods(['GET'])
def creative_preview(request,kind,identity,field):
    from django.http import FileResponse
    from .listing_media_r163 import checked_file
    if kind not in ('listing_draft','campaign') or field not in MEDIA_FIELDS:raise Http404
    row=svc.latest(kind,identity)
    if not row or not request.user.is_active:raise Http404
    if owner(request):
        if not fresh(request):raise Http404
    else:
        try:svc.student_account(request.user)
        except PermissionError:raise Http404
        if row.payload['partner']!=str(request.user.pk):raise Http404
    try:path=checked_file(row.payload['creative'][field])
    except (ValueError,KeyError,TypeError,OSError):raise Http404
    response=FileResponse(path.open('rb'),content_type='video/mp4' if field=='video' else 'image/jpeg')
    response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response


@never_cache
@login_required(login_url='/join/login/')
@require_http_methods(['GET'])
def served_creative(request,token,field):
    from django.http import FileResponse
    from .campaign_delivery_r65 import served_media
    try:path=served_media(request.user,token,field)
    except (PermissionError,ValueError,KeyError,TypeError,OSError,ObjectDoesNotExist):raise Http404
    response=FileResponse(path.open('rb'),content_type='video/mp4' if field=='video' else 'image/jpeg')
    response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response
