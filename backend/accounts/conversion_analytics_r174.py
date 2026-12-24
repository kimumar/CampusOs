"""Bounded, nonbillable association; no causal or unsupported conversion claims."""
from datetime import timedelta
from django.db import transaction
from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone
from cwic.models import DomainEvent
from cwic.services import record_event
from .models import SettledPaymentEvidenceM13
from .campaign_delivery_r65 import identity
PREVIEW='campuswalk.academic_preview_delivered_r174'
LIMIT=250
DAYS=30


def record_preview(user,origin):
    from cwic.ai_quota_m25b import _ordinary_free
    now=timezone.now()
    if not _ordinary_free(user,now):return
    key=identity(user,'house-m27c')
    record_event(key=f'preview-r174:{key}:{origin}:{now.date()}',kind=PREVIEW,payload={'analytics_account':key,'origin':origin})


def last_touch(events,paid_at):
    """Latest eligible touch only, across both promotion and preview channels."""
    valid=[event for event in events if paid_at-timedelta(days=DAYS)<=event.created_at<paid_at]
    return max(valid,key=lambda e:(e.created_at,e.pk)) if valid else None


def associations(now=None, *, read_only=False):
    from .commercial_metrics_m27c import HOUSE_CLICK
    from .financial_core_m14 import _verify_evidence,_receipt_for_evidence,_refund_gross
    now=now or timezone.now();start=now-timedelta(days=DAYS)
    candidates=list(SettledPaymentEvidenceM13.objects.filter(service_start__gte=start,service_start__lte=now).select_related('user').order_by('-service_start','-pk')[:LIMIT+1])
    result={'window_days':DAYS,'scanned':0,'verified_intro':0,'house_linked':0,'preview_linked':0,'unlinked':0,'unverifiable':0,'truncated':len(candidates)>LIMIT,'preview_delivered':DomainEvent.objects.filter(kind=PREVIEW,created_at__gte=start).count()}
    seen=set()
    for evidence in candidates[:LIMIT]:
        result['scanned']+=1
        try:
            with transaction.atomic():
                source=_verify_evidence(evidence,read_only=read_only);_receipt_for_evidence(evidence)
                if evidence.provider=='paystack':
                    if not source.verified or source.pricing_basis!='intro':continue
                    paid_at=source.verified_at
                elif evidence.provider=='google':
                    if not source.intro:continue
                    paid_at=source.event_at
                else:continue
                if not paid_at or not start<=paid_at<=now or _refund_gross(evidence)!=0:continue
            if evidence.user_id in seen:continue
            seen.add(evidence.user_id);result['verified_intro']+=1
            key=identity(evidence.user,'house-m27c')
            event=DomainEvent.objects.filter(kind__in=[HOUSE_CLICK,PREVIEW],payload__analytics_account=key,created_at__gte=paid_at-timedelta(days=DAYS),created_at__lt=paid_at).order_by('-created_at','-pk').first()
            result['house_linked' if event and event.kind==HOUSE_CLICK else 'preview_linked' if event else 'unlinked']+=1
        except (ValueError,ObjectDoesNotExist,KeyError,TypeError):result['unverifiable']+=1
    return result


def expire(now=None):
    """Remove only nonfinancial internal events after 90 days, in bounded batches."""
    from .commercial_metrics_m27c import HOUSE_VIEW,HOUSE_CLICK
    from .campaign_delivery_r65 import INTERNAL_SERVED
    cutoff=(now or timezone.now())-timedelta(days=90)
    ids=list(DomainEvent.objects.filter(kind__in=[PREVIEW,HOUSE_VIEW,HOUSE_CLICK,INTERNAL_SERVED],created_at__lt=cutoff).order_by('pk').values_list('pk',flat=True)[:1000])
    return DomainEvent.objects.filter(pk__in=ids).delete()[0]


def retention(now=None, *, read_only=False):
    """Measured follow-on settlements, not churn or a prediction. Bounded cohort."""
    from .financial_core_m14 import _verify_evidence,_receipt_for_evidence,_refund_gross
    now=now or timezone.now();start=now-timedelta(days=90)
    rows=list(SettledPaymentEvidenceM13.objects.filter(service_start__gte=start,service_start__lte=now).order_by('-service_start','-pk')[:LIMIT+1])
    if len(rows)>LIMIT:return {'available':False,'reason':'Cohort exceeds bounded evidence scan'}
    intro={};follow={};unknown=0
    for row in rows:
        try:
            with transaction.atomic():
                payment=_verify_evidence(row,read_only=read_only);_receipt_for_evidence(row)
                if _refund_gross(row)!=0:continue
                if row.provider=='paystack':
                    if not payment.verified:continue
                    first=payment.pricing_basis=='intro'
                elif row.provider=='google':first=payment.intro
                else:continue
            if first:
                if row.user_id not in intro or intro[row.user_id].service_start>row.service_start:intro[row.user_id]=row
            else:follow.setdefault(row.user_id,[]).append(row)
        except (ValueError,ObjectDoesNotExist,KeyError,TypeError):unknown+=1
    mature={u:r for u,r in intro.items() if r.service_end+timedelta(days=7)<=now}
    observed=sum(any(r.service_end<=x.service_start<=r.service_end+timedelta(days=7) for x in follow.get(u,[])) for u,r in mature.items())
    return {'available':True,'mature_verified_intro':len(mature),'observed_follow_on':observed,'unverifiable':unknown,'window_days':90,'grace_days':7}
