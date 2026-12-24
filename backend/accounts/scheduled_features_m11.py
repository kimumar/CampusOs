"""Scheduled changes to the existing restrictive switches only; never grant access."""
from django.db import transaction
from django.utils import timezone
from cwic.models import FeatureSwitch,University
from cwic.feature_catalogue056 import SWITCHABLE
from .models import CampusBusinessSettings,ScheduledFeatureChangeM11,StudentUser
from .business_m09 import owner,audit


def lock():
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)


def marker(feature,university_id):
    row=FeatureSwitch.objects.filter(feature=feature,university_id=university_id).first()
    return '' if row is None else f'{row.pk}:{row.updated_at.isoformat()}:{int(row.enabled)}'


@transaction.atomic
def schedule(actor,feature,university_id,enabled,effective_at,reason):
    owner(actor);lock()
    if feature not in SWITCHABLE or type(enabled) is not bool or (university_id is not None and not University.objects.filter(pk=university_id).exists()):raise ValueError('Invalid feature scope')
    if effective_at is None or timezone.is_naive(effective_at) or effective_at<=timezone.now() or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Future timestamp and reason required')
    row=ScheduledFeatureChangeM11.objects.create(feature=feature,university_id=university_id,enabled=enabled,effective_at=effective_at,expected_marker=marker(feature,university_id),actor=actor,reason=reason.strip())
    audit('feature_change_scheduled',{'id':row.pk,'actor':str(actor.pk),'feature':feature,'university':university_id,'effective_at':effective_at.isoformat()});return row


def resolve(row,state,actor):
    row.state=state;row.resolved_at=timezone.now();row.save(update_fields=['state','resolved_at'])
    audit('feature_schedule_'+state,{'id':row.pk,'actor':str(actor.pk),'feature':row.feature,'university':row.university_id})


@transaction.atomic
def cancel(actor,pk):
    owner(actor);lock();row=ScheduledFeatureChangeM11.objects.select_for_update().get(pk=pk,state='pending');resolve(row,'cancelled',actor);return row


@transaction.atomic
def apply_one(pk):
    lock();row=ScheduledFeatureChangeM11.objects.select_for_update().get(pk=pk)
    if row.state!='pending' or row.effective_at>timezone.now():return False
    actor=StudentUser.objects.select_for_update().get(pk=row.actor_id)
    if not (actor.is_active and actor.is_staff and actor.is_superuser) or row.feature not in SWITCHABLE or row.expected_marker!=marker(row.feature,row.university_id):
        resolve(row,'stale',actor);return False
    from cwic.governance054 import set_feature
    set_feature(actor,row.feature,row.university_id,row.enabled)
    resolve(row,'applied',actor);return True


def apply_due(limit=100):
    if type(limit) is not int or not 1<=limit<=500:raise ValueError('Invalid batch size')
    ids=list(ScheduledFeatureChangeM11.objects.filter(state='pending',effective_at__lte=timezone.now()).order_by('effective_at','pk').values_list('pk',flat=True)[:limit]);applied=0
    for pk in ids:
        from .worker_run056y import checkpoint
        checkpoint();applied+=int(apply_one(pk))
    return {'processed':len(ids),'applied':applied,'grants_access':False}
