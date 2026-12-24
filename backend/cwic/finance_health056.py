"""Read-only exception inventory; no assumptions about missing payment history."""
from django.db.models import Exists, OuterRef, Value, CharField, F, Q, Sum, Count
from django.db.models.functions import Concat, Cast
from accounts.models import SubscriptionPayment, ReferralReward
from .models import JournalEntry, JournalLine, PaymentReversal055k, ProviderCase055l, PayoutApproval055m, SettlementReversal055m, BankDebitReview055l, BankStatementLine, PayoutBankMatch, BankMovement055m


def diagnostics():
    paid=SubscriptionPayment.objects.filter(verified=True)
    def missing(q,prefix):
        return q.annotate(ledger_ref=Concat(Value(prefix),Cast('pk',CharField()))).filter(~Exists(JournalEntry.objects.filter(reference=OuterRef('ledger_ref')))).count()
    reversals=PaymentReversal055k.objects.all()
    settled=Exists(SettlementReversal055m.objects.filter(reversal_id=OuterRef('pk')))
    banked=Exists(BankDebitReview055l.objects.filter(reversal_id=OuterRef('pk')))
    entries=JournalEntry.objects.annotate(line_count=Count('lines'),debits=Sum('lines__debit_kobo'),credits=Sum('lines__credit_kobo'))
    excessive=reversals.values('payment_id','payment__amount_ngn').annotate(total=Sum('amount_kobo')).filter(total__gt=F('payment__amount_ngn')*100)
    clearing=JournalLine.objects.filter(account='provider_clearing').aggregate(debits=Sum('debit_kobo'),credits=Sum('credit_kobo'))
    # All four existing match routes, in the existing consolidated NGN bank scope.
    # Report contradictory allocations, never infer bank balances or repair journals.
    from .accounting055m import unmatched
    unallocated=unmatched(BankStatementLine.objects.all()).aggregate(
        receipts=Count('pk',filter=Q(signed_kobo__gt=0)),
        debits=Count('pk',filter=Q(signed_kobo__lt=0)),
        receipt_kobo=Sum('signed_kobo',filter=Q(signed_kobo__gt=0)),
        debit_kobo=Sum('signed_kobo',filter=Q(signed_kobo__lt=0)))
    matched=BankStatementLine.objects.annotate(
        debit_match=Exists(BankDebitReview055l.objects.filter(statement_id=OuterRef('pk'))),
        payout_match=Exists(PayoutBankMatch.objects.filter(statement_id=OuterRef('pk'))),
        movement_match=Exists(BankMovement055m.objects.filter(statement_id=OuterRef('pk'))))
    conflicting=matched.filter(
        (Q(settlement__isnull=False)&(Q(debit_match=True)|Q(payout_match=True)|Q(movement_match=True)))|
        (Q(debit_match=True)&(Q(payout_match=True)|Q(movement_match=True)))|
        (Q(payout_match=True)&Q(movement_match=True)))
    opay=paid.filter(external_reference__startswith='opay_')
    from .models import BankSettlementPayment
    return {
        'opay_verified_unallocated_subscriptions':opay.filter(~Exists(BankSettlementPayment.objects.filter(payment_id=OuterRef('pk')))).count(),
        'opay_bank_allocated_subscriptions':opay.filter(Exists(BankSettlementPayment.objects.filter(payment_id=OuterRef('pk')))).count(),
        'unallocated_bank_receipts_count':unallocated['receipts'],
        'unallocated_bank_debits_count':unallocated['debits'],
        'unallocated_bank_receipts_kobo':unallocated['receipt_kobo'] or 0,
        'unallocated_bank_debits_kobo':-(unallocated['debit_kobo'] or 0),
        'bank_lines_with_conflicting_match_routes':conflicting.count(),
        'invalid_journal_entries':entries.filter(Q(line_count__lt=2)|~Q(debits=F('credits'))).count(),
        'payments_with_excess_recorded_reversals':excessive.count(),
        'recorded_provider_clearing_net_kobo':(clearing['debits'] or 0)-(clearing['credits'] or 0),
        'verified_without_date':paid.filter(verified_at__isnull=True).count(),
        'missing_or_invalid_service_interval':paid.filter(Q(service_starts_at__isnull=True)|Q(service_ends_at__isnull=True)|Q(service_ends_at__lte=F('service_starts_at'))).count(),
        'missing_receipt_journal':missing(paid.filter(verified_at__isnull=False,amount_ngn__gt=0),'receipt:'),
        'missing_commission_journal':missing(ReferralReward.objects.filter(payment__verified=True,amount_ngn__gt=0),'reward:'),
        'paid_rewards_missing_date':ReferralReward.objects.filter(paid_out=True,paid_at__isnull=True).count(),
        'reversal_entitlement_review':PaymentReversal055k.objects.filter(entitlement_result__in=['partial_review','full_manual_review']).count(),
        'reversal_missing_journal':missing(reversals,'reversal:'),
        'reversal_unmatched_allocation':reversals.filter(~settled,~banked).count(),
        'reversal_conflicting_allocation':reversals.filter(settled,banked).count(),
        'provider_cases_review':ProviderCase055l.objects.filter(status__in=['review','manual']).count(),
        'open_payout_approvals':PayoutApproval055m.objects.filter(state__in=['approved','provider_verified']).count(),
    }
