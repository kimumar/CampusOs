"""Shared local-history preflight for attribution and reward calculation.
No provider-wide completeness assertion is made by a successful check.
"""
from django.db.models import Exists,OuterRef
from .models import ProviderHistoryObservationM13,PaystackRenewalInvoiceM01


def assert_local_history_resolved(user_id):
    from .google_history_m01 import missing_known_orders
    if missing_known_orders().filter(receipt__user_id=user_id).exists():raise ValueError('Known Google order absent from verified history')
    if PaystackRenewalInvoiceM01.objects.filter(renewal__user_id=user_id).exclude(state='posted').exists():raise ValueError('Unresolved historical renewal invoice')
    if ProviderHistoryObservationM13.objects.filter(renewal__user_id=user_id,state='review').exists():raise ValueError('Unresolved provider history observation')
    # Imported invoice signal is not itself a verified payment.
    imported=ProviderHistoryObservationM13.objects.filter(renewal__user_id=user_id,state='imported')
    verified=PaystackRenewalInvoiceM01.objects.filter(transaction_reference=OuterRef('external_reference'),renewal_id=OuterRef('renewal_id'),state='posted',payment__verified=True)
    if imported.filter(~Exists(verified)).exists():raise ValueError('Provider history invoice not yet verified')
    return True
