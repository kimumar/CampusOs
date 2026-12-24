"""Account-scoped, opt-in in-app retention and server-timed personal goals.
No notifications off-app, no payment, no award or learning-verification claim.
"""
from datetime import timedelta
from zoneinfo import ZoneInfo
from django.db import transaction, IntegrityError, OperationalError
from django.db.models import Sum
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from cwic.access056 import allowed
from .models import StudentUser, GrowthEnrollmentM03 as Enrollment, GrowthFocusM03 as Focus, GrowthConsentM03 as Consent
from .growth_rules_m03 import SPECS, challenge_window, focus_credit, challenge_progress, retention_prompt, verified_focus_days

ZONE = ZoneInfo('Africa/Lagos')


def day(now):
    return timezone.localdate(now, timezone=ZONE)


def response(data, status=200):
    r = Response(data, status=status); r['Cache-Control'] = 'private, no-store'; return r


def progress(user, goal, today):
    rows = list(Focus.objects.filter(user=user, state='complete', study_day__gte=goal.start_day, study_day__lte=min(goal.end_day,today), started_at__gte=goal.created_at).order_by('started_at','pk').values('id','study_day','started_at','finished_at','credited_minutes')[:1001])
    totals=verified_focus_days(rows,now=timezone.now(),zone=ZONE) if len(rows)<=1000 else {}
    from cwic.models import DomainEvent
    reviewed=DomainEvent.objects.filter(key=f'challenge-review:{goal.pk}',kind='academic.challenge_reviewed_m08').exists()
    return {'id':goal.pk,'evidence_reviewed':reviewed,'reward_authorized':False,'kind':goal.kind,'start':goal.start_day.isoformat(),'end':goal.end_day.isoformat(),'ended':today>goal.end_day,
            **challenge_progress(goal.kind,totals)}


def status(user, now):
    today=day(now); goals=[]
    for kind in SPECS:
        goal=Enrollment.objects.filter(user=user,kind=kind).order_by('-start_day','-pk').first()
        if goal:goals.append(progress(user,goal,today))
    active=Focus.objects.filter(user=user,state='open',started_at__gte=now-timedelta(hours=2),study_day=today).first()
    consent=Consent.objects.filter(user=user).first()
    from .growth_campaigns_m03 import student_campaigns
    return {'goals':goals,'campaigns':student_campaigns(user,now),'history':list(Enrollment.objects.filter(user=user).order_by('-pk').values('id','kind','start_day','end_day')[:30]),
            'active_focus':{'id':active.pk,'ready_at':(active.started_at+timedelta(minutes=25)).isoformat()} if active else None,
            'opted_in':bool(consent and consent.opted_in),'prompt':consent.prompt_code if consent and consent.opted_in else '',
            'evidence':'Server elapsed focus blocks; not proof of learning. No cash, certificate or Plus reward.'}


def touch(user, now):
    # Do not create a tracking profile before consent. Focus records are requested
    # by the user and separate from optional retention profiling.
    Consent.objects.filter(user=user,opted_in=True).update(last_activity_at=now,prompt_code='continue_focus',next_review_at=now+timedelta(days=1))


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def growth(request):
    try:
        with transaction.atomic():
            user=StudentUser.objects.select_for_update().filter(pk=request.user.pk).first()
            now=timezone.now(); today=day(now)
            if not user or not allowed(user,'account',now):return response({'detail':'Verified account required.'},403)
            from .remote_enforcement_m11_r36 import fresh_content_state
            from .remote_enforcement_rules_r36 import rights_action
            rights=rights_action(request.path,request.method,request.data if request.method=='POST' else None)
            if not rights and fresh_content_state(user,'challenges') is None:return response({'detail':'Academic access unavailable.'},403)
            if request.method=='GET':
                result=status(user,now)
                if fresh_content_state(user,'challenges') is None:return response({'detail':'Academic access changed.'},403)
                return response(result)
            if not isinstance(request.data,dict):return response({'detail':'Invalid request.'},400)
            action=request.data.get('action')
            if action=='consent':
                flag=request.data.get('opted_in')
                if type(flag) is not bool:return response({'detail':'Explicit consent required.'},400)
                prior=Consent.objects.filter(user=user).first()
                if prior is None or prior.opted_in!=flag:
                    Consent.objects.update_or_create(user=user,defaults={'opted_in':flag,'consent_changed_at':now,'last_activity_at':None,'next_review_at':now,'prompt_code':'first_focus' if flag else ''})
            elif action in {'accept_campaign','leave_campaign'}:
                from .growth_campaigns_m03 import student_campaign_action
                try:student_campaign_action(user,action,request.data.get('id'),now)
                except ValueError:return response({'detail':'Campaign not available.'},409)
            elif action=='enroll':
                kind=request.data.get('kind')
                if not isinstance(kind,str) or kind not in SPECS:return response({'detail':'Unknown goal.'},400)
                current=Enrollment.objects.filter(user=user,kind=kind,end_day__gte=today).first()
                if not current:
                    end,_,_=challenge_window(kind,today)
                    Enrollment.objects.create(user=user,kind=kind,start_day=today,end_day=end)
                touch(user,now)
            elif action=='start_focus':
                if not Enrollment.objects.filter(user=user,start_day__lte=today,end_day__gte=today).exists():return response({'detail':'Join a server goal first.'},409)
                Focus.objects.filter(user=user,state='open',started_at__lt=now-timedelta(hours=2)).update(state='cancelled',finished_at=now)
                Focus.objects.filter(user=user,state='open').exclude(study_day=today).update(state='cancelled',finished_at=now)
                if not Focus.objects.filter(user=user,state='open').exists():
                    total=Focus.objects.filter(user=user,study_day=today,state='complete').aggregate(n=Sum('credited_minutes'))['n'] or 0
                    if total+25>240:return response({'detail':'Daily focus credit limit reached.'},409)
                    Focus.objects.create(user=user,started_at=now,study_day=today)
                touch(user,now)
            elif action in {'finish_focus','cancel_focus'}:
                pk=request.data.get('id')
                if type(pk) is not int or not 1<=pk<=2**63-1:return response({'detail':'Invalid focus ID.'},400)
                row=Focus.objects.select_for_update().filter(pk=pk,user=user).first()
                if not row:return response({'detail':'Focus not found.'},404)
                if row.state=='open':
                    if action=='cancel_focus':row.state='cancelled'
                    else:
                        if now<row.started_at+timedelta(minutes=25):return response({'detail':'Complete the 25-minute focus block first.'},409)
                        total=Focus.objects.filter(user=user,study_day=today,state='complete').aggregate(n=Sum('credited_minutes'))['n'] or 0
                        row.credited_minutes=focus_credit(row.started_at,now,same_day=row.study_day==today,prior_minutes=total)
                        row.state='complete' if row.credited_minutes else 'cancelled'
                    row.finished_at=now;row.save(update_fields=['state','credited_minutes','finished_at']);touch(user,now)
            else:return response({'detail':'Unknown action.'},400)
            result=status(user,now) if fresh_content_state(user,'challenges') is not None else {'accepted':True}
            if fresh_content_state(user,'challenges') is None:
                if not rights:
                    transaction.set_rollback(True);return response({'detail':'Academic access changed.'},403)
                if fresh_content_state(user,'account',rights=True) is None:
                    transaction.set_rollback(True);return response({'detail':'Verified account required.'},403)
                result={'accepted':True}
            return response(result)
    except (IntegrityError,OperationalError):
        # SQLite concurrent writes may fail safely; no action is implicitly retried.
        return response({'detail':'Concurrent request or database unavailable. Refresh status before retrying.'},409)


def review_retention(limit=100):
    """Only prepare in-app next steps for consenting active students. No sends."""
    now=timezone.now(); ids=list(Consent.objects.filter(opted_in=True,next_review_at__lte=now).order_by('next_review_at','pk').values_list('user_id',flat=True)[:min(max(int(limit),1),100)])
    reviewed=0
    for uid in ids:
        with transaction.atomic():
            user=StudentUser.objects.select_for_update().filter(pk=uid).first()
            row=Consent.objects.select_for_update().filter(user_id=uid,opted_in=True,next_review_at__lte=now).first()
            if not row:continue
            if not user or not allowed(user,'account',now):row.opted_in=False;row.prompt_code='';row.last_activity_at=None
            else:
                from .remote_enforcement_m11_r36 import fresh_content_state
                row.prompt_code=retention_prompt(row.last_activity_at,now) if fresh_content_state(user,'challenges') is not None else ''
            row.next_review_at=now+timedelta(days=1);row.save(update_fields=['opted_in','prompt_code','last_activity_at','next_review_at']);reviewed+=1
    return {'reviewed':reviewed,'external_messages_sent':0}
