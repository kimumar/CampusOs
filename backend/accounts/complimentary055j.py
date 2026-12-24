"""Indefinite complimentary passes; preserve expired historical timed passes."""
import uuid
from django.db import transaction
from django.utils import timezone
from .models import StudentUser

def active_legacy(now=None):
    return StudentUser.objects.filter(complimentary_lifetime=False,complimentary_until__gt=now or timezone.now())

@transaction.atomic
def set_pass(actor, user_id, *, granted):
    if not actor.is_active or not actor.is_superuser or type(granted) is not bool:
        raise PermissionError('Owner authorization required')
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    if user.complimentary_lifetime==granted and user.complimentary_until is None:return user
    user.complimentary_lifetime=granted
    user.complimentary_until=None
    user.save(update_fields=['complimentary_lifetime','complimentary_until'])
    from cwic.services import record_event
    record_event(key='complimentary:'+uuid.uuid4().hex,kind='subscription.complimentary_changed',payload={'account':str(user.pk),'actor':str(actor.pk),'granted':granted})
    return user
