"""Read-only evidence reporting with append-only owner-reviewed weekly snapshots."""
from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo
from django.db import transaction
from django.utils import timezone
from django.db.models import Q,Sum,Count,Exists,OuterRef,Max,Min
from cwic.models import DomainEvent
from cwic.services import record_event
from .models import AmbassadorAppointmentM12,AmbassadorServicePeriodM12,CommercialLeadM15,CommercialSettlementM15,CommercialRefundM15,CommerceScanCursorM01
from .business_m09 import owner
from .r12_rules import week_bounds,score
from .remote_m11_r12 import locked

ZONE=ZoneInfo('Africa/Lagos')

def commercial_week_projection(ids,start,end):
    """Read-only projection shared by weekly reports and commercial reconciliation.

    Retains the approved bank-credit week attribution and retrospective refunds.
    An independently reviewed earned settlement is required; unearned advances
    never count as new funded contracts here.
    """
    periods=AmbassadorServicePeriodM12.objects
    service=Exists(periods.filter(appointment_id=OuterRef('agreement__lead__appointment_id'),starts_at__lte=OuterRef('receipt_at'),expires_at__gt=OuterRef('receipt_at')).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=OuterRef('receipt_at'))))
    from django.db.models import DateTimeField,F
    from django.db.models.functions import Coalesce,Cast
    from django.db.models.fields.json import KeyTextTransform
    funded=CommercialSettlementM15.objects.filter(agreement__lead__appointment_id__in=ids).annotate(receipt_at=Coalesce(F('movement__statement__occurred_at'),Cast(KeyTextTransform('receipt_at','zero_advance__payload'),DateTimeField()))).filter(receipt_at__gte=start,receipt_at__lt=end).filter(service)
    from .commercial_audit_r67 import agreement_state
    from .models import CommercialAgreementM15
    # Read back actual journal, source and reward evidence before projecting.
    from django.core.exceptions import ObjectDoesNotExist
    for agreement in CommercialAgreementM15.objects.filter(pk__in=funded.values('agreement_id')).iterator(chunk_size=100):
        try:agreement_state(agreement)
        except (ObjectDoesNotExist,KeyError,TypeError,AttributeError,OverflowError) as exc:raise ValueError('Commercial evidence requires reconciliation') from exc
    settled={x['agreement__lead__appointment_id']:x for x in funded.values('agreement__lead__appointment_id').annotate(n=Count('agreement_id',distinct=True),total=Sum('amount_kobo'),tax=Sum('tax_kobo'),cost=Sum('direct_cost_kobo'),commission=Sum('commission_kobo'))}
    returns={x['settlement__agreement__lead__appointment_id']:x for x in CommercialRefundM15.objects.filter(settlement__in=funded).values('settlement__agreement__lead__appointment_id').annotate(refund=Sum('amount_kobo'),reversed_commission=Sum('commission_reversed_kobo'))}
    from .report_history_rules_r36 import commercial_evidence
    out={}
    for key in ids:
        paid=settled.get(key,{});returned=returns.get(key,{})
        out[key]={'funded_contracts':paid.get('n',0),'gross_collected_kobo':paid.get('total') or 0,'commercial_evidence':commercial_evidence(paid.get('total') or 0,returned.get('refund') or 0,paid.get('tax') or 0,paid.get('cost') or 0,paid.get('commission') or 0,returned.get('reversed_commission') or 0)}
    return out


@transaction.atomic
def report(day):
    locked()
    a,b=week_bounds(day);start=datetime.combine(a,time.min,ZONE);end=datetime.combine(b,time.min,ZONE)
    if end>timezone.now():raise ValueError('Only closed weeks can be scored')
    rows=[]
    periods=AmbassadorServicePeriodM12.objects
    overlapping=periods.filter(appointment_id=OuterRef('pk'),starts_at__lt=end,expires_at__gt=start).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=start))
    appointments=list(AmbassadorAppointmentM12.objects.filter(Exists(overlapping)).order_by('pk').values('pk','university_id','role')[:5001])
    if len(appointments)>5000:raise ValueError('Weekly report exceeds bounded review capacity; no incomplete ranking published')
    from .paid_conversion_r19 import weekly_conversion_evidence
    conversions,reviews,financial=weekly_conversion_evidence([x['pk'] for x in appointments],start,end)
    def within_service(appointment,event):
        return Exists(periods.filter(appointment_id=OuterRef(appointment),starts_at__lte=OuterRef(event),expires_at__gt=OuterRef(event)).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=OuterRef(event))))
    for offset in range(0,len(appointments),200):
        batch=appointments[offset:offset+200];ids=[x['pk'] for x in batch]
        leads={x['appointment_id']:x['n'] for x in CommercialLeadM15.objects.filter(appointment_id__in=ids,reviewed_at__gte=start,reviewed_at__lt=end,state='reviewed').filter(within_service('appointment_id','reviewed_at')).values('appointment_id').annotate(n=Count('pk'))}
        commercial= commercial_week_projection(ids,start,end)
        for ap in batch:
            key=ap['pk'];projection=commercial[key]
            metrics={'verified_new_paid':conversions.get(key,0),'reviewed_leads':leads.get(key,0),'funded_contracts':projection['funded_contracts']}
            rows.append({'commercial_evidence':projection['commercial_evidence'],'appointment':key,'university':ap['university_id'],'role':ap['role'],'metrics':metrics,'score':score(metrics),'gross_collected_kobo':projection['gross_collected_kobo'],'conversion_review_count':reviews.get(key,0),'subscription_evidence':financial.get(key,{}),'exceptions':['Counts require exact complete local settlement history and recorded service periods; provider history may still be incomplete. Zero is not proof of no activity.']})
    rows.sort(key=lambda x:(-x['score'],x['appointment']))
    from .report_rules_m12_r35 import campus_rows
    campuses=campus_rows(rows)
    review_count=sum(row['conversion_review_count'] for row in rows)
    return {'week':a.isoformat(),'end_exclusive':b.isoformat(),'timezone':'Africa/Lagos','scoring_version':'provisional-v3-provider-bank-evidence','financial_authority':False,'individuals':rows,'campuses':campuses,
            'local_conversion_review_count':review_count,'local_conversion_review_clear':review_count==0,
            'provider_history_complete':False,'ranking_status':'provisional_review_required' if review_count else 'provisional_local_evidence_only'}

@transaction.atomic
def snapshot(actor,day,reason):
    owner(actor);locked()
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Review reason required')
    from .policy_runtime_m09 import digest
    value=report(day);old=DomainEvent.objects.filter(kind='business.weekly_performance_r12',payload__week=value['week']).order_by('-pk').first()
    return record_event(key=f'r12-performance:{value["week"]}:{old.pk if old else 0}',kind='business.weekly_performance_r12',payload={**value,'evidence_sha256':digest(value),'reviewed':True,'previous':old.pk if old else None,'actor':str(actor.pk),'reason':reason.strip()})


REPORT_FAILURE_KIND='business.weekly_performance_refresh_failed_r40'

def _latest_failure(week):
    return DomainEvent.objects.filter(kind=REPORT_FAILURE_KIND,payload__week=week).order_by('-pk').first()

@transaction.atomic
def record_refresh_failure(day):
    locked()
    week=week_bounds(day)[0].isoformat()
    prior=DomainEvent.objects.filter(kind='business.weekly_performance_r12',payload__week=week).order_by('-pk').first()
    return record_event(key=f'r40-week-refresh-failure:{week}:{prior.pk if prior else 0}',kind=REPORT_FAILURE_KIND,payload={'week':week,'previous_snapshot':prior.pk if prior else None,'reason':'Evidence validation failed; prior ranking requires recheck','financial_authority':False})

@transaction.atomic
def refresh_week(day):
    """Append a revision only when the evidence changes; never edit a prior report."""
    locked()
    from .policy_runtime_m09 import digest
    value=report(day);fingerprint=digest(value)
    prior=DomainEvent.objects.filter(kind='business.weekly_performance_r12',payload__week=value['week']).order_by('-pk').first()
    failure=_latest_failure(value['week'])
    if prior and prior.payload.get('evidence_sha256')==fingerprint and (not failure or failure.pk<prior.pk):return False,prior
    if prior and prior.payload.get('reviewed') is True:
        # Retain review history; the changed evidence requires another review.
        value['previous_review_requires_recheck']=True
    event=record_event(key=f'r35-performance:{value["week"]}:{prior.pk if prior else 0}:{fingerprint}',kind='business.weekly_performance_r12',payload={**value,'evidence_sha256':fingerprint,'previous':prior.pk if prior else None,'actor':'scheduled_worker','reviewed':False,'reason':'Automatic revised closed-week evidence snapshot'})
    return True,event


def latest_closed_week():
    """Refresh recent weeks and rotate through every recorded service week.

    Cursor advances after the bounded batch, so interruptions replay safely. An
    isolated invalid week is reported and revisited on the next rotation.
    """
    from .worker_run056y import checkpoint
    from .report_history_rules_r36 import older_weeks
    today=timezone.now().astimezone(ZONE).date();latest=today-timedelta(days=today.weekday()+7)
    first=AmbassadorServicePeriodM12.objects.aggregate(first=Min('starts_at'))['first']
    earliest=first.astimezone(ZONE).date() if first else latest
    earliest-=timedelta(days=earliest.weekday())
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='m12-weekly-retrospective')
    prior=cursor.cursor
    old,next_cursor=older_weeks(latest,earliest,prior)
    results=[]
    for day in [latest-timedelta(weeks=i) for i in range(4)]+old:
        checkpoint()
        try:
            created,event=refresh_week(day)
            results.append({'week':day.isoformat(),'snapshot':event.pk,'created':created})
        except ValueError as exc:
            failure=record_refresh_failure(day)
            results.append({'week':day.isoformat(),'state':'review_required','failure_event':failure.pk,'error_class':type(exc).__name__})
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,cursor=prior).update(cursor=next_cursor,updated_at=timezone.now()):
        raise ValueError('Concurrent retrospective cursor change')
    return {'weeks':results,'retrospective_next':next_cursor,'money_moved':False}


def private_reports(user,before=None):
    """Newest revision per week, account-scoped, keyset-paged by week."""
    from datetime import date
    ids=set(AmbassadorAppointmentM12.objects.filter(user=user).values_list('pk',flat=True))
    if not ids:return []
    q=DomainEvent.objects.filter(kind='business.weekly_performance_r12',payload__week__isnull=False)
    if before:
        parsed=date.fromisoformat(before)
        if parsed.weekday()!=0 or parsed.isoformat()!=before:raise ValueError('Invalid report page')
        q=q.filter(payload__week__lt=before)
    # Group by week before applying the page bound: revisions of one week cannot
    # crowd out a different week. Stream until twelve matching weeks are found.
    weeks=q.order_by().values('payload__week').annotate(last=Max('pk')).order_by('-payload__week')
    result=[]
    for item in weeks.iterator(chunk_size=100):
        event=DomainEvent.objects.get(pk=item['last']);payload=event.payload;week=payload['week']
        own=[row for row in payload.get('individuals',[]) if row.get('appointment') in ids]
        if own:
            failure=_latest_failure(week)
            stale=bool(failure and failure.pk>event.pk)
            result.append({'week':week,'end_exclusive':payload.get('end_exclusive'),'revision':event.pk,'created_at':event.created_at,'ranking_status':'provisional_refresh_failed' if stale else payload.get('ranking_status'),'refresh_failed':stale,'provider_history_complete':False,'individuals':own,'financial_authority':False})
        if len(result)>=12:break
    return result
