"""Recorded service-interval continuation, not a cancellation or churn estimate."""
from datetime import timedelta
from django.db.models import Exists, OuterRef, F, ExpressionWrapper, DateTimeField
from .models import SubscriptionPayment
from cwic.operations_rules056 import proportion
from cwic.models import PaymentReversal055k


def renewal_observations(filters, now):
    # Restrict denominator to ended intervals with a complete seven-day observation window.
    # Count intervals (not people); historical reversal reconstruction is not yet available.
    base = SubscriptionPayment.objects.filter(verified=True, verified_at__isnull=False, verified_at__lte=now,
        service_starts_at__isnull=False, service_ends_at__lte=now-timedelta(days=7),
        service_ends_at__gt=F('service_starts_at'), user__is_staff=False)
    # Exclude intervals with a recorded reversal as of the report cutoff. This
    # is a conservative clean-payment cohort, not entitlement reconstruction.
    reversal=PaymentReversal055k.objects.filter(payment_id=OuterRef('pk'),occurred_at__lte=now)
    base=base.filter(~Exists(reversal))
    if filters['window'] != 'all':
        base = base.filter(service_ends_at__gte=now-timedelta(days=int(filters['window'])))
    cutoff = ExpressionWrapper(OuterRef('service_ends_at')+timedelta(days=7), output_field=DateTimeField())
    next_payment = SubscriptionPayment.objects.filter(user_id=OuterRef('user_id'), verified=True,
        verified_at__isnull=False, verified_at__lte=cutoff, service_starts_at__gte=OuterRef('service_ends_at'),
        service_starts_at__lte=cutoff, service_ends_at__gt=F('service_starts_at')).exclude(pk=OuterRef('pk')).filter(~Exists(reversal))
    base = base.annotate(continued=Exists(next_payment))
    result=[]
    for key in ('monthly','quarterly'):
        cohort=base.filter(plan=key); n=cohort.count(); c=cohort.filter(continued=True).count()
        result.append((key,n,c,proportion(c,n)))
    return result
