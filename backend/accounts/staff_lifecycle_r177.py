"""Invitation acknowledgement only; never grants staff or Django permissions."""
from django.db import transaction
from django.utils import timezone
from . import campaigns_r64 as svc
from .executive_action_rules_r176 import timestamp
from .models import StudentUser

def invitation(user):
    if not user.is_authenticated or not user.is_active or not user.email_verified or user.is_staff or user.is_superuser:return None
    r=svc.latest('staff_configuration_r176',str(user.pk))
    if not r or r.payload['state']!='invited' or timestamp(r.payload['expires_at'])<=timezone.now():return None
    return r

@transaction.atomic
def respond(user,revision,accept):
    svc.lock();u=StudentUser.objects.select_for_update().get(pk=user.pk);r=invitation(u)
    if not r or type(revision) is not int or r.pk!=revision or type(accept) is not bool:raise ValueError('Invitation expired or changed')
    return svc.append('staff_configuration_r176',str(u.pk),{**r.payload,'state':'accepted' if accept else 'declined','access_enabled':False,'previous_revision':r.pk,'response_at':timezone.now().isoformat()},u)

def owner_rows(actor):
    from .business_m09 import owner
    from cwic.models import DomainEvent
    from django.db.models import OuterRef,Subquery
    owner(actor);q=DomainEvent.objects.filter(kind=svc.PREFIX+'staff_configuration_r176')
    latest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    return [{'revision':r.pk,'account':r.payload['identity'],'state':r.payload['state'],'expires_at':r.payload['expires_at'],'bundles':r.payload['bundles'],'capabilities':r.payload['capabilities'],'institution_ids':r.payload['institution_ids'],'access_enabled':False,'activity':'Delegated operations disabled until STAFF03; no performance measurements available'} for r in q.filter(pk=Subquery(latest)).order_by('-pk')[:100]]
