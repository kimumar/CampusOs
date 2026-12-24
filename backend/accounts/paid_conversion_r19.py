"""Reporting-only evidence: include missing local captures as review, never as zero activity."""
from django.db.models import Q
from django.db import transaction
from django.core.exceptions import ObjectDoesNotExist
from .models import (ReferralPolicyBindingM13, SettledPaymentEvidenceM13, AmbassadorServicePeriodM12,
    SubscriptionPayment, GoogleOrderM01, StudentReferralAttribution, ProviderHistoryObservationM13)
from .settled_evidence_m13 import complete_current_history
from .financial_core_m14 import _refund_gross
from .paid_conversion_rules_r19 import first_retained_period


@transaction.atomic
def weekly_conversion_evidence(appointment_ids,start,end,limit=1000):
    if type(limit) is not int or not 1<=limit<=5000:raise ValueError('Invalid reporting capacity')
    pay=SubscriptionPayment.objects.filter(verified=True,verified_at__gte=start,verified_at__lt=end).values('user_id')
    google=GoogleOrderM01.objects.filter(purchase__receipt__sandbox=False,event_at__gte=start,event_at__lt=end).values('purchase__receipt__user_id')
    captured=SettledPaymentEvidenceM13.objects.filter(bank_at__gte=start,bank_at__lt=end).values('user_id')
    observed=ProviderHistoryObservationM13.objects.filter(provider_paid_at__gte=start,provider_paid_at__lt=end).exclude(state='ignored').values('renewal__user_id')
    from .google_history_m01 import missing_known_orders
    missing=missing_known_orders().values('receipt__user_id')
    candidates=list(ReferralPolicyBindingM13.objects.filter(appointment_id__in=appointment_ids,kind='ambassador',bound_at__lt=end)
        .filter(Q(attribution__user_id__in=pay)|Q(attribution__user_id__in=google)|Q(attribution__user_id__in=captured)|Q(attribution__user_id__in=observed)|Q(attribution__user_id__in=missing))
        .select_related('attribution','appointment').order_by('pk')[:limit+1])
    if len(candidates)>limit:raise ValueError('Paid conversion evidence exceeds reporting capacity; no incomplete totals')
    counts={};reviews={};financial={}
    from .worker_run056y import checkpoint
    for binding in candidates:
        checkpoint()
        ap=binding.appointment_id;user=binding.attribution.user_id
        try:
            if binding.attribution.referrer_id!=binding.appointment.user_id:
                raise ValueError('Referral identity mismatch')
            if ProviderHistoryObservationM13.objects.filter(renewal__user_id=user,state='review').exists():raise ValueError('Unresolved provider history observation')
            if missing_known_orders().filter(receipt__user_id=user).exists():raise ValueError('Known Google order missing from local evidence')
            history=complete_current_history(user,allow_refunds=True,reporting_refunds=True)
            if not history:raise ValueError('Missing settlement evidence')
            refund_by_source={}
            for part in history:
                source=SettledPaymentEvidenceM13.objects.get(provider=part['provider'],source_id=part['source_id'],user_id=user)
                refund_by_source[(source.provider,source.source_id)]=_refund_gross(source)
            first=first_retained_period(history,refund_by_source,binding.bound_at,start,end)
            # Only service intervals belonging to this appointment may contribute.
            periods=AmbassadorServicePeriodM12.objects.filter(appointment_id=ap)
            def in_service(at):
                return periods.filter(starts_at__lte=at,expires_at__gt=at).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=at)).exists()
            if first is not None and in_service(first['bank_at']):counts[ap]=counts.get(ap,0)+1
            for part in history:
                at=part['bank_at']
                if not start<=at<end or part['service_start']<binding.bound_at or not in_service(at):continue
                provider=part['provider']; totals=financial.setdefault(ap,{}).setdefault(provider,{'payments':0,'gross_kobo':0,'bank_net_kobo':0,'recorded_refund_gross_kobo':0})
                totals['payments']+=1;totals['gross_kobo']+=part['gross_kobo'];totals['bank_net_kobo']+=part['net_kobo'];totals['recorded_refund_gross_kobo']+=refund_by_source[(provider,part['source_id'])]
        except (ValueError,ObjectDoesNotExist):
            reviews[ap]=reviews.get(ap,0)+1
    # Unbound attribution cannot be assigned as earned activity. Surface a
    # possible historical match only for recorded service intervals at registration.
    periods=AmbassadorServicePeriodM12.objects.filter(appointment_id__in=appointment_ids).select_related('appointment')
    possible=list(StudentReferralAttribution.objects.filter(referrer_id__in=periods.values('appointment__user_id'),created_at__lt=end,policy_binding_m13__isnull=True)
        .filter(Q(user_id__in=pay)|Q(user_id__in=google)|Q(user_id__in=captured)|Q(user_id__in=observed)|Q(user_id__in=missing)).order_by('pk')[:limit+1])
    if len(possible)>limit:raise ValueError('Unbound attribution review exceeds reporting capacity')
    for item in possible:
        checkpoint();matches=periods.filter(appointment__user_id=item.referrer_id,starts_at__lte=item.created_at,expires_at__gt=item.created_at).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=item.created_at)).values_list('appointment_id',flat=True).distinct()
        for ap in matches:reviews[ap]=reviews.get(ap,0)+1
    return counts,reviews,financial


def weekly_paid_conversions(appointment_ids,start,end,limit=1000):
    counts,reviews,_=weekly_conversion_evidence(appointment_ids,start,end,limit)
    return counts,reviews
