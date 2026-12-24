"""Owner-only operational overview and source-ledger audit export; not an audited statement."""
import csv
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden, JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET
from django.db.models import Sum
from accounts.models import SubscriptionPayment, ReferralReward
from .operations import overview
from .models import OperationRun

class Echo:
    def write(self,value):return value

def safe_cell(v):
    # Prevent spreadsheet formula injection in external references and partner codes.
    s=str(v if v is not None else '')
    return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s

def export_rows(kind):
    if kind=='payments':
        yield ('reference','plan','amount_ngn','verified_at','service_start','service_end')
        yield from SubscriptionPayment.objects.filter(verified=True).order_by('pk').values_list('external_reference','plan','amount_ngn','verified_at','service_starts_at','service_ends_at').iterator(chunk_size=1000)
    elif kind=='rewards':
        yield ('reference','partner','program','plan','amount_ngn','paid_out','payout_reference','paid_at')
        yield from ReferralReward.objects.order_by('pk').values_list('payment__external_reference','partner__code','user__referralattribution__reward_program','payment__plan','amount_ngn','paid_out','payout_reference','paid_at').iterator(chunk_size=1000)
    elif kind=='journal':
        from .models import JournalLine
        yield ('reference','occurred_at','account','debit_kobo','credit_kobo')
        yield from JournalLine.objects.order_by('entry_id','pk').values_list('entry__reference','entry__occurred_at','account','debit_kobo','credit_kobo').iterator(chunk_size=1000)
    elif kind=='settlements':
        from .models import BankSettlement
        yield ('reference','bank_reference','settled_at','gross_kobo','fee_kobo','net_kobo','deduction_kobo','evidence_sha256')
        yield from BankSettlement.objects.order_by('pk').values_list('reference','bank_reference','settled_at','gross_kobo','fee_kobo','net_kobo','deduction_kobo','evidence_sha256').iterator(chunk_size=1000)
    elif kind=='settlement_payments':
        from .models import BankSettlementPayment
        yield ('settlement_reference','payment_reference')
        yield from BankSettlementPayment.objects.order_by('pk').values_list('settlement__reference','payment__external_reference').iterator(chunk_size=1000)
    elif kind=='bank_statement':
        from .models import BankStatementLine
        yield ('reference','occurred_at','signed_kobo','settlement_reference','fingerprint')
        yield from BankStatementLine.objects.order_by('pk').values_list('bank_reference','occurred_at','signed_kobo','settlement__reference','fingerprint').iterator(chunk_size=1000)
    elif kind=='period_closes':
        from .models import FinanceCloseHistory
        yield ('closed_before','actor_id','evidence_sha256','created_at')
        yield from FinanceCloseHistory.objects.order_by('pk').values_list('closed_before','actor_id','evidence_sha256','created_at').iterator(chunk_size=1000)
    elif kind=='payout_bank_matches':
        from .models import PayoutBankMatch
        yield ('reference','bank_reference','signed_kobo','recorded_at','evidence_sha256')
        yield from PayoutBankMatch.objects.order_by('pk').values_list('reference','statement__bank_reference','statement__signed_kobo','recorded_at','evidence_sha256').iterator(chunk_size=1000)
    elif kind=='payout_bank_rewards':
        from .models import PayoutBankReward
        yield ('match_reference','reward_id','payment_reference','amount_ngn')
        yield from PayoutBankReward.objects.order_by('pk').values_list('match__reference','reward_id','reward__payment__external_reference','reward__amount_ngn').iterator(chunk_size=1000)
    elif kind=='reversals':
        from .models import PaymentReversal055k
        yield ('reference','payment','kind','amount_kobo','revenue_kobo','deferred_kobo','commission_kobo','commission_paid','clearing','occurred_at','entitlement_result','evidence_sha256')
        yield from PaymentReversal055k.objects.order_by('pk').values_list('reference','payment__external_reference','kind','amount_kobo','revenue_kobo','deferred_kobo','commission_kobo','commission_paid','clearing','occurred_at','entitlement_result','evidence_sha256').iterator(chunk_size=1000)
    elif kind=='adjustments':
        from .models import FinancialAdjustment055k
        yield ('reference','journal_reference','reason','occurred_at','evidence_sha256')
        yield from FinancialAdjustment055k.objects.order_by('pk').values_list('reference','journal__reference','reason','journal__occurred_at','evidence_sha256').iterator(chunk_size=1000)
    elif kind=='bank_debit_reviews':
        from .models import BankDebitReview055l
        yield ('bank_reference','signed_kobo','expense_reference','reversal_reference','evidence_sha256','created_at')
        yield from BankDebitReview055l.objects.order_by('pk').values_list('statement__bank_reference','statement__signed_kobo','expense__reference','reversal__reference','evidence_sha256','created_at').iterator(chunk_size=1000)
    elif kind=='provider_cases':
        from .models import ProviderCase055l
        yield ('kind','provider_id','status','event_digest','snapshot','updated_at')
        yield from ProviderCase055l.objects.order_by('pk').values_list('kind','provider_id','status','event_digest','snapshot','updated_at').iterator(chunk_size=1000)
    elif kind=='bank_balance_proofs':
        from .models import BankBalanceProof055m
        yield ('period_start', 'period_end', 'opening_kobo', 'closing_kobo', 'movement_kobo', 'statement_digest', 'evidence_sha256', 'created_at')
        yield from BankBalanceProof055m.objects.order_by('pk').values_list(*('period_start', 'period_end', 'opening_kobo', 'closing_kobo', 'movement_kobo', 'statement_digest', 'evidence_sha256', 'created_at')).iterator(chunk_size=1000)
    elif kind=='bank_movements':
        from .models import BankMovement055m
        yield ('statement__bank_reference', 'statement__signed_kobo', 'kind', 'journal__reference', 'partner_id', 'evidence_sha256', 'created_at')
        yield from BankMovement055m.objects.order_by('pk').values_list(*('statement__bank_reference', 'statement__signed_kobo', 'kind', 'journal__reference', 'partner_id', 'evidence_sha256', 'created_at')).iterator(chunk_size=1000)
    elif kind=='expense_fx':
        from .models import ExpenseFX055m
        yield ('expense__reference', 'currency', 'original_amount', 'rate_ngn', 'evidence_sha256', 'created_at')
        yield from ExpenseFX055m.objects.order_by('pk').values_list(*('expense__reference', 'currency', 'original_amount', 'rate_ngn', 'evidence_sha256', 'created_at')).iterator(chunk_size=1000)
    elif kind=='payout_approvals':
        from .models import PayoutApproval055m
        yield ('reference', 'partner_id', 'amount_kobo', 'items', 'state', 'bank_match_id', 'evidence_sha256', 'created_at', 'updated_at')
        yield from PayoutApproval055m.objects.order_by('pk').values_list(*('reference', 'partner_id', 'amount_kobo', 'items', 'state', 'bank_match_id', 'evidence_sha256', 'created_at', 'updated_at')).iterator(chunk_size=1000)
    elif kind=='reversal_postings':
        from .models import ReversalPosting055m
        yield ('reversal__reference', 'reversal__occurred_at', 'posting_at', 'reason', 'reviewed_by_id', 'created_at')
        yield from ReversalPosting055m.objects.order_by('pk').values_list(*('reversal__reference', 'reversal__occurred_at', 'posting_at', 'reason', 'reviewed_by_id', 'created_at')).iterator(chunk_size=1000)
    elif kind=='settlement_deductions':
        from .models import SettlementReversal055m
        yield ('settlement__reference', 'reversal__reference', 'reversal__amount_kobo')
        yield from SettlementReversal055m.objects.order_by('pk').values_list(*('settlement__reference', 'reversal__reference', 'reversal__amount_kobo')).iterator(chunk_size=1000)
    elif kind=='expenses':
        from .models import ExpenseEvidence
        yield ('reference','supplier','account','amount_kobo','paid_at','evidence_sha256')
        yield from ExpenseEvidence.objects.order_by('pk').values_list('reference','supplier','account','amount_kobo','paid_at','evidence_sha256').iterator(chunk_size=1000)

@staff_member_required(login_url='/admin/login/')
@require_GET
def dashboard(request):
    if not request.user.is_superuser:return HttpResponseForbidden()
    return render(request,'cwic/owner.html',{'metrics':overview(),'executive055n':__import__('cwic.operations055n',fromlist=['executive']).executive(),'operational055c':__import__('cwic.owner_metrics055c',fromlist=['owner_metrics']).owner_metrics(),'operations':OperationRun.objects.order_by('task'), 'receipts':SubscriptionPayment.objects.filter(verified=True).aggregate(v=Sum('amount_ngn'))['v'] or 0,'rewards':ReferralReward.objects.aggregate(v=Sum('amount_ngn'))['v'] or 0,'unpaid':ReferralReward.objects.filter(paid_out=False).aggregate(v=Sum('amount_ngn'))['v'] or 0})

@staff_member_required(login_url='/admin/login/')
@require_GET
def export(request,kind):
    if not request.user.is_superuser:return HttpResponseForbidden()
    if kind not in {'payments','rewards','journal','settlements','settlement_payments','expenses','bank_statement','period_closes','payout_bank_matches','payout_bank_rewards','reversals','adjustments','bank_debit_reviews','provider_cases','bank_balance_proofs','bank_movements','expense_fx','payout_approvals','reversal_postings','settlement_deductions'}:return JsonResponse({'detail':'Unknown export'},status=404)
    writer=csv.writer(Echo())
    response=StreamingHttpResponse((writer.writerow([safe_cell(v) for v in row]) for row in export_rows(kind)),content_type='text/csv; charset=utf-8')
    response['Content-Disposition']=f'attachment; filename="CampusWalk_{kind}.csv"'
    response['Cache-Control']='no-store'
    return response
