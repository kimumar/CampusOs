from datetime import datetime, timezone as tz
from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError, transaction
from django.http import HttpResponseForbidden,JsonResponse,HttpResponse,Http404
from django.shortcuts import render
from django.views.decorators.http import require_http_methods,require_GET
from django.views.decorators.csrf import csrf_protect
from django.utils import timezone
from .finance_rules053 import minor,EXPENSE_ACCOUNTS
from .finance053 import match_settlement,record_expense,financial_report
from .evidence053 import capture
from .models import FinanceAttachment

def instant(raw):
    d=datetime.fromisoformat(raw.replace('Z','+00:00'))
    if timezone.is_naive(d):raise ValueError('ISO datetime with UTC offset required')
    return d

@staff_member_required(login_url='/admin/login/')
@require_http_methods(['GET','POST'])
@csrf_protect
def finance_console(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    if request.method=='GET':
        from .assets056 import summary
        from .finance_health056 import diagnostics
        from accounts.opay_reversal_m51a import FINAL_REVERSAL_CONTRACT_ACCEPTED
        from accounts.opay_contract_m51a import LIVE_CONTRACT_ACCEPTED
        return render(request,'cwic/finance053.html',{'opay_bank_ready':LIVE_CONTRACT_ACCEPTED,'opay_reversal_ready':FINAL_REVERSAL_CONTRACT_ACCEPTED and LIVE_CONTRACT_ACCEPTED,'accounts':sorted(EXPENSE_ACCOUNTS),'assets056':summary(),'finance_health056':diagnostics()})
    d=request.POST
    from .owner_mfa055d import locked_owner_write
    def authorize_write():
        if not locked_owner_write(request,require_mfa=False):raise PermissionError('Owner authorization changed')
    try:
        action=d.get('action')
        if action=='opay_subscription_bank_credit':
            from django.core.exceptions import ObjectDoesNotExist
            from accounts.opay_subscription_bank_m51a import fund
            try:
                with transaction.atomic():
                    if not locked_owner_write(request,require_mfa=True):raise PermissionError('Fresh owner MFA required')
                    row=fund(request.user,payment_reference=d['payment_reference'],statement_id=int(d['statement_id']),order=d['provider_order'],gross=minor(d['gross']),fee=minor(d['fee']),net=minor(d['net']),report_digest=d['report_evidence'],bank_digest=d['bank_evidence'],attested=d.get('confirm_review')=='yes')
            except ObjectDoesNotExist:raise ValueError('Unknown payment, statement or evidence')
            return JsonResponse({'recorded_id':row.pk,'status':'Reviewed single subscription bank credit'})
        if action=='nonbank_adjustment_m27a':
            from accounts.business_views_m09 import fresh
            from .finance055k import review_nonbank_adjustment
            if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
            raw=d['amount'];signed=-minor(raw[1:]) if raw.startswith('-') else minor(raw)
            with transaction.atomic():
                authorize_write()
                upload=request.FILES.get('evidence_file')
                evidence=capture(request.user,upload) if upload else d.get('evidence_sha256','')
                row=review_nonbank_adjustment(actor=request.user,reference=d['reference'],reason=d['reason'],evidence=evidence,occurred_at=instant(d['occurred_at']),debit=d['debit'],credit=d['credit'],signed_kobo=signed,attested=d.get('confirm_review')=='yes')
            return JsonResponse({'recorded_id':row.pk,'status':'review recorded','journal_posted':bool(signed)})
        if action in {'asset_register','asset_depreciate','asset_dispose'}:
            from .assets056 import register,post_depreciation,dispose
            from django.core.exceptions import ObjectDoesNotExist
            if d.get('confirm_review')!='yes':raise ValueError('Confirm independent accounting review')
            try:
                with transaction.atomic():
                    authorize_write()
                    common=dict(actor=request.user,evidence=d['evidence_sha256'])
                    if action=='asset_register':row=register(**common,movement_id=int(d['movement_id']),label=d['label'],residual=minor(d['residual']),life_days=int(d['life_days']),available_at=instant(d['available_at']))
                    elif action=='asset_depreciate':row=post_depreciation(**common,asset_id=int(d['asset_id']),cutoff=instant(d['cutoff']))
                    else:row=dispose(**common,asset_id=int(d['asset_id']),disposed_at=instant(d['disposed_at']),statement_id=int(d['statement_id']) if d.get('statement_id') else None)
            except ObjectDoesNotExist:raise ValueError('Unknown asset or movement')
            return JsonResponse({'recorded_id':row.pk if row else None,'status':'recorded after owner review' if row else 'no additional depreciation due'})
        if action in {'bank_balance_proof','bank_movement','tax_assessment','expense_fx','receipt_ocr','payout_approve','payout_verify','payout_cancel','payout_confirm_approved'}:
            from . import accounting055m as accounting
            from . import payout_approval055m as approval
            from django.core.exceptions import ObjectDoesNotExist
            if action!='receipt_ocr' and d.get('confirm_review')!='yes':raise ValueError('Confirm independent evidence review')
            # External read-only transfer lookup must not hold a database transaction open.
            if action=='payout_verify':
                try:row=approval.independently_verify(actor=request.user,reference=d['reference'],authorize_commit=authorize_write)
                except ObjectDoesNotExist:raise ValueError('Unknown payout approval')
                return JsonResponse({'reference':row.reference,'state':row.state,'verified_transfer':row.provider_snapshot,'posted':False})
            if action=='receipt_ocr':
                from .receipt_ocr055m import preview as ocr
                upload=request.FILES.get('evidence_file')
                with transaction.atomic():
                    authorize_write()
                    evidence=capture(request.user,upload) if upload else d.get('evidence_sha256','')
                response=JsonResponse(ocr(request.user,evidence));response['Cache-Control']='private, no-store';return response
            def signed_amount(raw):
                return -minor(raw[1:]) if raw.startswith('-') else minor(raw)
            try:
                with transaction.atomic():
                    authorize_write()
                    upload=request.FILES.get('evidence_file')
                    evidence=capture(request.user,upload) if upload else d.get('evidence_sha256','')
                    common=dict(actor=request.user,evidence=evidence)
                    if action=='bank_balance_proof':row=accounting.approve_balance(**common,start=instant(d['start']),end=instant(d['end']),opening=signed_amount(d['opening']),closing=signed_amount(d['closing']))
                    elif action=='bank_movement':row=accounting.record_bank_movement(**common,statement_id=int(d['statement_id']),kind=d['kind'],partner_id=int(d['partner_id']) if d.get('partner_id') else None)
                    elif action=='tax_assessment':row=accounting.assess_tax(**common,reference=d['reference'],amount=minor(d['amount']),date=instant(d['occurred_at']),reason=d['reason'])
                    elif action=='expense_fx':row=accounting.attach_fx(**common,expense_id=int(d['expense_id']),currency=d['currency'],original=d['original'],rate=d['rate'])
                    elif action=='payout_approve':row=approval.approve(**common,reference=d['reference'],partner_id=int(d['partner_id']),reward_ids=[int(x.strip()) for x in d['reward_ids'].splitlines() if x.strip()],recipient_code=d.get('recipient_code','').strip())
                    elif action=='payout_cancel':row=approval.cancel(**common,reference=d['reference'])
                    else:row=approval.confirm_manual(**common,reference=d['reference'],statement_id=int(d['statement_id']))
            except ObjectDoesNotExist:raise ValueError('Unknown financial record')
            return JsonResponse({'recorded_id':row.pk,'status':getattr(row,'state','recorded after owner review')})
        if action=='payout_approvals':
            from .models import PayoutApproval055m
            return JsonResponse({'approvals':list(PayoutApproval055m.objects.order_by('-pk').values('reference','partner_id','amount_kobo','state','items','updated_at')[:100])})
        if action=='payout_preview':
            from .payout_preview055l import preview
            return JsonResponse(preview(request.user,int(d['partner_id'])))
        if action=='entitlement_reconcile_preview':
            from .entitlement_reconcile056 import preview
            response=JsonResponse(preview(request.user,d['payment_reference']))
            response['Cache-Control']='private, no-store'
            return response
        if action=='provider_cases':
            from .models import ProviderCase055l
            rows=list(ProviderCase055l.objects.order_by('-updated_at','-pk').values('pk','kind','provider_id','status','snapshot','attempts','updated_at')[:100])
            return JsonResponse({'cases':rows,'scope':'Review only; no automated money movement'})
        if action=='provider_case_refresh':
            from .models import ProviderCase055l
            with transaction.atomic():
                authorize_write()
                changed=ProviderCase055l.objects.filter(pk=int(d['case_id'])).exclude(status='recorded').update(status='queued',next_due=timezone.now(),attempts=0,updated_at=timezone.now())
            if changed!=1:raise ValueError('Available case required')
            return JsonResponse({'status':'queued for independent verification'})
        if action=='provider_case_confirm':
            from .provider_cases055l import confirm_case
            from django.core.exceptions import ObjectDoesNotExist
            if d.get('confirm_review')!='yes':raise ValueError('Confirm independent provider and accounting evidence')
            try:
                with transaction.atomic():
                    authorize_write()
                    upload=request.FILES.get('evidence_file')
                    evidence=capture(request.user,upload) if upload else d.get('evidence_sha256','')
                    row=confirm_case(actor=request.user,case_id=int(d['case_id']),evidence=evidence,posting_at=instant(d['posting_at']) if d.get('posting_at') else None,posting_reason=d.get('posting_reason',''))
            except ObjectDoesNotExist:raise ValueError('Unknown provider case')
            return JsonResponse({'recorded_id':row.pk})
        if action=='bank_debit_review':
            from .bank_review055l import match_debit
            from django.core.exceptions import ObjectDoesNotExist
            if d.get('confirm_review')!='yes':raise ValueError('Confirm actual direct bank debit and source evidence')
            try:
                with transaction.atomic():
                    authorize_write()
                    upload=request.FILES.get('evidence_file')
                    evidence=capture(request.user,upload) if upload else d.get('evidence_sha256','')
                    row=match_debit(actor=request.user,statement_id=int(d['statement_id']),kind=d['kind'],source_id=int(d['source_id']),evidence=evidence)
            except ObjectDoesNotExist:raise ValueError('Unknown statement or source')
            return JsonResponse({'recorded_id':row.pk})
        if action=='report':
            from .finance054 import statements
            return JsonResponse(statements(instant(d['start']),instant(d['end'])))
        if action=='statement_import':
            from .finance054 import import_statement,match_statement
            upload=request.FILES.get('statement')
            if upload is None or upload.size>2_000_000:raise ValueError('CSV required (maximum 2 MB)')
            raw=upload.read(2_000_001)
            with transaction.atomic():
                authorize_write()
                result=import_statement(request.user,raw)
            with transaction.atomic():
                authorize_write()
                result.update(match_statement())
            return JsonResponse(result)
        if action=='close':
            from .finance054 import close_period
            if d.get('confirm_review')!='yes':raise ValueError('Confirm accounting review')
            with transaction.atomic():
                authorize_write()
                return JsonResponse(close_period(request.user,instant(d['end']),d['evidence_sha256']))
        with transaction.atomic():
            authorize_write()
            upload=request.FILES.get('evidence_file')
            evidence=capture(request.user,upload) if upload else d.get('evidence_sha256','')
            common=dict(actor=request.user,reference=d['reference'],evidence=evidence)
            if action=='opay_reviewed_reversal':
                from .owner_mfa055d import locked_owner_write
                if not locked_owner_write(request,require_mfa=True):raise PermissionError('Fresh owner MFA required')
                from accounts.opay_reversal_m51a import record_reviewed
                r=record_reviewed(actor=request.user,payment_reference=d['payment_reference'],case_id=d['reference'],kind=d['kind'],amount=minor(d['amount']),occurred_at=instant(d['occurred_at']),report_digest=evidence,clearing_digest=d['clearing_evidence'],attested=d.get('confirm_review')=='yes',posting_at=instant(d['posting_at']) if d.get('posting_at') else None,posting_reason=d.get('posting_reason',''))
            elif action in {'reversal','adjustment','confirm_bank_payout'}:
                if d.get('confirm_review')!='yes':raise ValueError('Confirm review of actual evidence')
                if action=='reversal':
                    if d['reference'].startswith('paystack:'):raise ValueError('Use the independently verified provider case workflow')
                    from .finance055k import record_reversal
                    r=record_reversal(**common,payment_reference=d['payment_reference'],kind=d['kind'],amount=minor(d['amount']),occurred_at=instant(d['occurred_at']),clearing=d.get('clearing','provider_clearing'),posting_at=instant(d['posting_at']) if d.get('posting_at') else None,posting_reason=d.get('posting_reason',''))
                elif action=='adjustment':
                    from .finance055k import record_adjustment
                    r=record_adjustment(**common,reason=d['reason'],amount=minor(d['amount']),occurred_at=instant(d['occurred_at']),debit=d['debit'],credit=d['credit'])
                else:
                    from .payout055k import confirm_bank_payout
                    r=confirm_bank_payout(**common,statement_id=int(d['statement_id']),reward_ids=[int(x.strip()) for x in d['reward_ids'].splitlines() if x.strip()])
            elif action=='payout_match':
                from .payout_match055c import match_payout
                if d.get('confirm_review')!='yes':raise ValueError('Confirm bank payout review')
                r=match_payout(**common,statement_id=int(d['statement_id']),reward_ids=[int(x.strip()) for x in d['reward_ids'].splitlines() if x.strip()])
            elif action=='expense':
                r=record_expense(**common,supplier=d['supplier'],account=d['account'],amount=minor(d['amount']),paid_at=instant(d['occurred_at']))
            elif action=='settlement':
                r=match_settlement(**common,bank_reference=d['bank_reference'],settled_at=instant(d['occurred_at']),gross=minor(d['gross']),fee=minor(d['fee']),net=minor(d['net']),payment_refs=[x.strip() for x in d['payment_refs'].splitlines() if x.strip()],reversal_ids=[int(x.strip()) for x in d.get('reversal_ids','').splitlines() if x.strip()])
            else:raise ValueError('Unknown action')
        return JsonResponse({'recorded_id':r.pk,'status':'recorded after owner review'})
    except PermissionError:return HttpResponseForbidden('Owner authorization changed')
    except (OSError,TimeoutError):return JsonResponse({'detail':'External verification unavailable; no financial action taken'},status=503)
    except (ValueError,KeyError,TypeError) as exc:return JsonResponse({'detail':str(exc) if isinstance(exc,ValueError) else 'Invalid form'},status=400)
    except IntegrityError:return JsonResponse({'detail':'Conflicting or already recorded financial reference'},status=409)

@staff_member_required(login_url='/admin/login/')
@require_GET
def download_evidence(request,digest):
    if not request.user.is_superuser:return HttpResponseForbidden()
    record=FinanceAttachment.objects.filter(sha256=digest).first()
    if not record:raise Http404()
    ext={'application/pdf':'pdf','image/jpeg':'jpg','image/png':'png','text/csv':'csv'}[record.content_type]
    response=HttpResponse(bytes(record.content),content_type='application/octet-stream')
    response['Content-Disposition']=f'attachment; filename="evidence-{record.sha256}.{ext}"'
    response['Cache-Control']='no-store';response['X-Content-Type-Options']='nosniff'
    return response
