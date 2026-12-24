"""Reconcile web-subscription reversal postings to immutable origin evidence.

This is a closed-period accounting component, not a cash-settlement allocation
or a university eligible-profit methodology. Google Play has its own principal
adjustment chain; it must not be inferred from these web-payment records.
"""
import hashlib
import json

from django.db.models import Q
from cwic.models import JournalEntry, PaymentReversal055k
from cwic.finance055k import verify_reversal_source
from .models import SettledPaymentEvidenceM13
from .payment_guard034 import is_opay_reference
from .university_profit_rules_m54a import MAX_LINES


def _origin(payment):
    """No current profile lookup or replacement of historical unknown campus."""
    from .financial_core_m14 import _verify_evidence, _receipt_for_evidence
    provider = 'opay' if is_opay_reference(payment.external_reference) else 'paystack'
    evidence = SettledPaymentEvidenceM13.objects.filter(
        provider=provider, source_id=payment.pk).first()
    if evidence is None:
        return provider, None, None
    source = _verify_evidence(evidence, read_only=True)
    _receipt_for_evidence(evidence)
    if source.pk != payment.pk or evidence.user_id != payment.user_id:
        raise ValueError('Original reversal settlement conflicts with payment')
    if evidence.campus_attribution_verified:
        if (not evidence.university_id or not evidence.membership_verified_at
                or evidence.membership_verified_at > min(evidence.service_start, evidence.bank_at)):
            raise ValueError('Invalid historical reversal university snapshot')
    elif evidence.university_id is not None or evidence.membership_verified_at is not None:
        raise ValueError('Unverified historical attribution must be unassigned')
    return provider, evidence.university_id, evidence.pk


def period_inventory(start, end):
    """Called inside the existing owner-reviewed consistent financial snapshot."""
    # Enumerate expected original rows by accounting posting date rather than
    # provider event date; detect journal rows that lack a corresponding source.
    rows = list(PaymentReversal055k.objects.filter(
        Q(reversalposting055m__posting_at__gte=start, reversalposting055m__posting_at__lt=end) |
        Q(reversalposting055m__isnull=True, occurred_at__gte=start, occurred_at__lt=end)
    ).select_related('payment', 'reversalposting055m').order_by('pk')[:MAX_LINES+1])
    journals = list(JournalEntry.objects.filter(
        reference__startswith='reversal:', occurred_at__gte=start, occurred_at__lt=end
    ).order_by('pk').values_list('pk', 'reference', 'occurred_at')[:MAX_LINES+1])
    if len(rows) > MAX_LINES or len(journals) > MAX_LINES:
        raise ValueError('Month exceeds bounded subscription reversal review')
    expected = {f'reversal:{row.pk}' for row in rows}
    if expected != {ref for _, ref, _ in journals}:
        raise ValueError('Missing or orphaned subscription reversal journal')
    matched = {ref: (pk, posted) for pk, ref, posted in journals}
    origins, summaries, witnesses = {}, {}, []
    for row in rows:
        payment = row.payment
        if payment.pk not in origins:
            from .paystack_refund_evidence_r37 import verified_total
            # Check the entire historical chain, not only the selected month.
            verified_total(payment)
            origins[payment.pk] = _origin(payment)
        provider, university, evidence_id = origins[payment.pk]
        verify_reversal_source(row, payment)
        journal_id, posted = matched[f'reversal:{row.pk}']
        key = (provider, university)
        total = summaries.setdefault(key, dict(provider=provider, university_id=university,
            reversal_count=0, gross_reversal_kobo=0, earned_reversal_kobo=0,
            deferred_reversal_kobo=0, unlinked_count=0))
        total['reversal_count'] += 1
        total['gross_reversal_kobo'] += row.amount_kobo
        total['earned_reversal_kobo'] += row.revenue_kobo
        total['deferred_reversal_kobo'] += row.deferred_kobo
        total['unlinked_count'] += int(evidence_id is None)
        witnesses.append(dict(reversal_id=row.pk, journal_id=journal_id,
            source_payment_id=payment.pk, origin_evidence_id=evidence_id, provider=provider,
            university_id=university, kind=row.kind, occurred_at=row.occurred_at.isoformat(),
            posting_at=posted.isoformat(), gross_kobo=row.amount_kobo,
            earned_kobo=row.revenue_kobo, deferred_kobo=row.deferred_kobo,
            source_sha256=row.evidence_sha256))
    digest = hashlib.sha256(json.dumps([start.isoformat(),end.isoformat(),witnesses],
        sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(rows=sorted(summaries.values(),key=lambda r:(r['provider'],
                r['university_id'] is None,r['university_id'] or 0)),
        reversal_count=len(rows), inventory_sha256=digest, sources=witnesses,
        complete_university_attribution=all(w['university_id'] is not None for w in witnesses),
        basis='web_subscription_reversal_posting_period_not_cash_or_profit',
        payout_authorized=False, money_moved=False)
