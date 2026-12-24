"""Owner-only historical reconciliation preview; no monetary or access mutations."""
from django.db.models import Sum
from accounts.models import SubscriptionPayment
from .models import JournalLine, PaymentReversal055k, SettlementReversal055m, BankDebitReview055l, BankSettlementPayment
from .finance_math051 import kobo
from .finance_rules055k import reversal_lines
from .entitlement_reconcile_rules056 import tail_preview, allocation_totals, direct_debit_evidence
from .finance_rules053 import settlement_lines
from .finance_rules055m import deducted_settlement_lines

MAX_HISTORY=500
MAX_REVERSALS=500


def settlement_evidence(payment):
    link=BankSettlementPayment.objects.filter(payment=payment).select_related('settlement').first()
    if link is None:return None
    row=link.settlement
    payments=list(row.payments.select_related('payment').order_by('pk')[:501])
    reversals=list(row.deductions055m.select_related('reversal').order_by('pk')[:501])
    if len(payments)>500 or len(reversals)>500:
        return {'reference':row.reference,'state':'assisted review required; allocation exceeds limit'}
    total=sum(kobo(p.payment.amount_ngn) for p in payments)
    reversed_total=sum(r.reversal.amount_kobo for r in reversals)
    actual=list(JournalLine.objects.filter(entry__reference=f'bank-settlement:{row.pk}').values_list('account','debit_kobo','credit_kobo'))
    try:
        expected=deducted_settlement_lines(row.gross_kobo,row.fee_kobo,row.net_kobo,row.deduction_kobo) if row.deduction_kobo else settlement_lines(row.gross_kobo,row.fee_kobo,row.net_kobo)
        matches=sorted(actual)==sorted(expected)
    except ValueError:matches=False
    from .models import BankStatementLine
    bank=BankStatementLine.objects.filter(settlement=row).first();bank_credit=bank.signed_kobo if bank else None
    if row.commercial_batch_movement_id:
        from accounts.mixed_paystack_r72 import bank_evidence
        from django.core.exceptions import ObjectDoesNotExist
        try:bank,bank_credit=bank_evidence(row);matches=True
        except (ValueError,TypeError,KeyError,ObjectDoesNotExist):bank=None;bank_credit=None;matches=False
    return {'reference':row.reference,'state':'recorded evidence only',
            **allocation_totals(row.gross_kobo,row.fee_kobo,row.net_kobo,row.deduction_kobo,total,reversed_total),
            'journal_matches':matches,'bank_line_present':bank is not None,
            'bank_amount_matches':bank_credit==row.net_kobo if bank else None,
            'all_payments_verified_before_settlement':all(p.payment.verified and p.payment.verified_at and p.payment.verified_at<=row.settled_at for p in payments),
            'all_reversals_before_settlement':all(r.reversal.occurred_at<=row.settled_at for r in reversals)}


def preview(actor, payment_reference):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    if not isinstance(payment_reference,str) or not 1<=len(payment_reference)<=120:raise ValueError('Payment reference required')
    payment=SubscriptionPayment.objects.filter(external_reference=payment_reference,verified=True).select_related('user').first()
    if payment is None:raise ValueError('Verified payment not found')
    history=list(SubscriptionPayment.objects.filter(user_id=payment.user_id,verified=True).order_by('service_starts_at','pk')[:MAX_HISTORY+1])
    if len(history)>MAX_HISTORY:raise ValueError('Payment history exceeds preview limit; assisted review required')
    totals={r['payment_id']:r['n'] for r in PaymentReversal055k.objects.filter(payment__in=history).values('payment_id').annotate(n=Sum('amount_kobo'))}
    intervals=[(p.service_starts_at,p.service_ends_at,kobo(p.amount_ngn),totals.get(p.pk,0)) for p in history]
    tail=tail_preview(payment.user.paid_until,intervals)
    rows=list(PaymentReversal055k.objects.filter(payment=payment).order_by('pk')[:MAX_REVERSALS+1])
    if len(rows)>MAX_REVERSALS:raise ValueError('Reversal history exceeds preview limit')
    refs=[f'reversal:{r.pk}' for r in rows]+[f'bank-refund:{r.pk}' for r in rows]+[f'receipt:{payment.pk}']
    postings={ref:[] for ref in refs}
    for offset in range(0,len(refs),250):
        for ref,account,debit,credit in JournalLine.objects.filter(entry__reference__in=refs[offset:offset+250]).values_list('entry__reference','account','debit_kobo','credit_kobo'):
            postings[ref].append((account,debit,credit))
    settlement_ids=set(SettlementReversal055m.objects.filter(reversal__in=rows).values_list('reversal_id',flat=True))
    bank_matches={r.reversal_id:r.statement for r in BankDebitReview055l.objects.filter(reversal__in=rows).select_related('statement')}
    bank_ids=set(bank_matches)
    gross=kobo(payment.amount_ngn)
    details=[]
    for row in rows:
        try:
            expected=sorted(reversal_lines(row.amount_kobo,row.revenue_kobo,row.deferred_kobo,row.commission_kobo,row.commission_paid,row.clearing))
            actual=postings[f'reversal:{row.pk}']
            journal='matching' if sorted(actual)==expected else ('missing' if not actual else 'mismatch')
        except ValueError:journal='invalid recorded reversal'
        allocation='conflicting allocations' if row.pk in settlement_ids and row.pk in bank_ids else ('settlement deduction' if row.pk in settlement_ids else ('direct bank debit' if row.pk in bank_ids else 'unmatched'))
        from accounts.netted_cases_r73 import KIND as NETTED
        from .models import DomainEvent
        netted=list(DomainEvent.objects.filter(kind=NETTED,payload__reversal=row.pk)[:501])
        if netted:
            if len(netted)>500 or row.pk in settlement_ids or row.pk in bank_ids:allocation='conflicting allocations'
            else:
                from accounts.campaign_settlement_r67 import BATCH,validate_batch
                from django.core.exceptions import ObjectDoesNotExist
                try:
                    from accounts.split_case_rules_r74 import remaining
                    for entry in netted:validate_batch(DomainEvent.objects.get(kind=BATCH,pk=entry.payload['batch']))
                    left=remaining(row.amount_kobo,[(e.payload['batch'],e.payload['amount']) for e in netted])
                    allocation=f'partially matched mixed deduction; {left} kobo outstanding' if left else 'reviewed mixed settlement deduction'
                except (ValueError,TypeError,KeyError,ObjectDoesNotExist):allocation='mixed allocation conflict'
        details.append({'id':row.pk,'reference':row.reference,'amount_kobo':row.amount_kobo,'journal':journal,'allocation':allocation,'entitlement_result':row.entitlement_result,
                        'direct_debit_evidence':direct_debit_evidence(row.amount_kobo,bank_matches[row.pk].signed_kobo,row.occurred_at,bank_matches[row.pk].occurred_at,postings[f'bank-refund:{row.pk}']) if row.pk in bank_ids else None})
    return {'scope':'Read-only recorded evidence, not a consistent accounting snapshot or authorization to shorten access. Independent grants, disputed histories and partial refunds require review.',
            'payment_reference':payment_reference,'plan':payment.plan,'gross_kobo':gross,'reversed_kobo':totals.get(payment.pk,0),
            'receipt_journal_matches':sorted(postings[f'receipt:{payment.pk}'])==[('deferred_revenue',0,gross),('provider_clearing',gross,0)],
            'settlement_recorded':BankSettlementPayment.objects.filter(payment=payment).exists(),
            'settlement_evidence':settlement_evidence(payment),
            'recorded_paid_until':payment.user.paid_until,'complimentary_lifetime':payment.user.complimentary_lifetime,
            'history':[{'payment_id':p.pk,'plan':p.plan,'starts':p.service_starts_at,'ends':p.service_ends_at,'gross_kobo':kobo(p.amount_ngn),'reversed_kobo':totals.get(p.pk,0)} for p in history],
            'tail_evidence':tail,'reversals':details}


def current_personal_payment_end(user, now):
    """Read only the existing reviewed reversal rows; never rewrite a grant or ledger.

    Legacy projections without a recorded full-refund conflict retain existing behavior.
    Ambiguous fully reversed records require independent positive coverage.
    Known fully reversed intervals block or cap the Paystack/recorded-payment
    projection independently of Google, sponsorship and complimentary grants.
    """
    from django.db.models import F, Q
    from .subscription_rules055i import current_expiry, aware_datetime
    from .entitlement_reconcile_rules056 import expiry_before_refunded_period, continuous_recorded_end
    projected = aware_datetime(user.paid_until)
    if not current_expiry(projected, now):
        return projected
    # Legacy rows with missing or contradictory bounds cannot be assigned a
    # service interval. A recorded full reversal of such a row is a conflict,
    # not permission to assume the stored projection is independently valid.
    invalid = (Q(service_starts_at__isnull=True) | Q(service_ends_at__isnull=True)
               | Q(service_ends_at__lte=F('service_starts_at')) | Q(verified_at__isnull=True))
    relevant = Q(service_ends_at__gt=now, service_starts_at__lt=projected) | invalid
    records = SubscriptionPayment.objects.filter(
        Q(verified_at__lte=now) | Q(verified_at__isnull=True), relevant,
        user_id=user.pk, verified=True, amount_ngn__gt=0,
    ).annotate(returned=Sum('reversals055k__amount_kobo', filter=Q(
        reversals055k__occurred_at__lte=now, reversals055k__recorded_at__lte=now,
    )))
    rows = list(records.filter(returned__gte=F('amount_ngn')*100)
        .values_list('service_starts_at','service_ends_at','verified_at')
        .order_by('service_starts_at','pk')[:MAX_HISTORY+1])
    if len(rows)>MAX_HISTORY:
        return None
    if not rows:
        return projected
    surviving = list(records.exclude(invalid).filter(
        Q(returned__isnull=True) | Q(returned__lt=F('amount_ngn')*100))
        .values_list('service_starts_at','service_ends_at')
        .order_by('service_starts_at','pk')[:MAX_HISTORY+1])
    if len(surviving)>MAX_HISTORY:
        return None
    if any(aware_datetime(start) is None or aware_datetime(end) is None or end<=start
           or aware_datetime(verified) is None for start,end,verified in rows):
        return continuous_recorded_end(projected,now,surviving)
    return expiry_before_refunded_period(projected, now,
        [(start,end) for start,end,_ in rows], surviving)
