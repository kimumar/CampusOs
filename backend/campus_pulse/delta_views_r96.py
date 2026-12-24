import hashlib,hmac,json
from datetime import date,timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import transaction
from django.http import JsonResponse
from .models import DailyProgress,ProgressSequenceR96
from .delta_rules_r96 import desired,action

SALT='cw.pulse.delta.r96'


def private(data,status=200):
    response=JsonResponse(data,status=status);response['Cache-Control']='private, no-store';return response


def state(row):
    if row is None:return None
    return row.deleted_r96,row.assigned,row.completed


def token(row):
    if row is None:return None
    payload=json.dumps([str(row.user_id),row.study_date.isoformat(),row.revision_r96,row.updated_at.isoformat(),state(row)],separators=(',',':'))
    return hmac.new(settings.SECRET_KEY.encode(),payload.encode(),hashlib.sha256).hexdigest()


def record(row):
    return {'date':row.study_date.isoformat(),'deleted':row.deleted_r96,'assigned':row.assigned,'completed':row.completed,'revision':token(row)}


def lock_sequence(user):
    # Call under account row lock in all versions. No sequence reset on expiry.
    return ProgressSequenceR96.objects.select_for_update().get_or_create(user=user)[0]


def write(user,day,row,target,seq,*,managed=False):
    seq.sequence+=1
    deleted,assigned,completed=target
    if row is None:
        row=DailyProgress.objects.create(user=user,study_date=day,assigned=assigned,completed=completed,deleted_r96=deleted,revision_r96=seq.sequence,managed_r96=managed)
    else:
        row.deleted_r96,row.assigned,row.completed=target
        row.revision_r96=seq.sequence
        row.managed_r96=row.managed_r96 or managed
        row.save(update_fields=['deleted_r96','assigned','completed','revision_r96','managed_r96','updated_at'])
    seq.save(update_fields=['sequence'])
    return row


def v3(request,today):
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    first=today-timedelta(days=35)
    if request.method=='GET':
        cursor=request.query_params.get('cursor')
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if not user.is_active or not user.email_verified:return private({'detail':'Verified active account required.'},403)
            from .views import _is_subscribed
            if not _is_subscribed(user) or fresh_content_state(user,'pulse') is None:return private({'detail':'Active subscription required.'},403)
            # No database writes for a first GET; existing legacy rows have revision 0.
            seq=ProgressSequenceR96.objects.filter(user=user).values_list('sequence',flat=True).first() or 0
            q=DailyProgress.objects.filter(user=user,study_date__gte=first,study_date__lte=today)
            reset=True
            if cursor:
                try:
                    if len(cursor)>1024:raise ValueError()
                    owner,old,day=signing.loads(cursor,salt=SALT,max_age=86400)
                    if owner!=str(user.pk) or type(old) is not int or not 0<=old<=seq or day!=today.isoformat():raise ValueError()
                    q=q.filter(revision_r96__gt=old);reset=False
                except (signing.BadSignature,ValueError,TypeError):pass
            rows=[record(row) for row in q.order_by('study_date')]
            if fresh_content_state(user,'pulse') is None:return private({'detail':'Academic access changed.'},403)
            return private({'version':3,'reset':reset,'cursor':signing.dumps([str(user.pk),seq,today.isoformat()],salt=SALT),'window_start':first.isoformat(),'window_end':today.isoformat(),'days':rows})
    incoming=request.data.get('days') if hasattr(request.data,'get') else None
    if not isinstance(incoming,list) or len(incoming)>30:return private({'detail':'Invalid batch.'},400)
    validated=[];seen=set()
    try:
        for item in incoming:
            target,base=desired(item)
            day=date.fromisoformat(item['date'])
            if not first<=day<=today or day in seen:raise ValueError()
            seen.add(day);validated.append((day,target,base))
    except (ValueError,TypeError,KeyError):return private({'detail':'Invalid aggregate operation.'},400)
    results=[]
    with transaction.atomic():
        user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if not user.is_active or not user.email_verified:return private({'detail':'Verified active account required.'},403)
        from .views import _is_subscribed
        if not _is_subscribed(user) or fresh_content_state(user,'pulse') is None:return private({'detail':'Active subscription required.'},403)
        seq=lock_sequence(user)
        for day,target,base in sorted(validated):
            row=DailyProgress.objects.select_for_update().filter(user=user,study_date=day).first()
            operation=action(state(row),token(row),target,base)
            if operation=='write' or (operation=='unchanged' and row is not None and not row.managed_r96 and token(row)==base):
                row=write(user,day,row,target,seq,managed=True)
            results.append({'date':day.isoformat(),'state':'conflict' if operation=='conflict' else 'accepted','current':record(row) if row is not None else None})
        if fresh_content_state(user,'pulse') is None:
            transaction.set_rollback(True);return private({'detail':'Academic access changed.'},403)
    return private({'version':3,'days':results})
