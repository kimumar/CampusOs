"""One versioned policy stream over existing commercial writer and audit records."""
from django.db import transaction
from cwic.models import DomainEvent
from . import campaigns_r64 as svc
from .university_ad_config_rules_r176 import DEFAULT,validate
from .business_m09 import owner
from .campaign_rules_r64 import text
KIND='university_ad_policy_r176'
IDENTITY='global'

def current():
    row=svc.latest(KIND,IDENTITY)
    return (row.pk,validate(row.payload['policy'])) if row else (0,dict(DEFAULT))

def at_revision(revision):
    if type(revision) is not int or revision<0:raise ValueError('Invalid university ad revision')
    if revision==0:return dict(DEFAULT)
    row=DomainEvent.objects.filter(pk=revision,kind=svc.PREFIX+KIND,payload__identity=IDENTITY).first()
    if not row:raise ValueError('Unknown university ad policy revision')
    return validate(row.payload['policy'])

@transaction.atomic
def publish(actor,expected,config,reason):
    from .models import StudentUser
    svc.lock();actor=StudentUser.objects.get(pk=actor.pk);owner(actor)
    row=svc.latest(KIND,IDENTITY);svc.require_revision(row,expected)
    return svc.append(KIND,IDENTITY,{'policy':validate(config),'previous_revision':expected,'previous_policy':current()[1],'reason':text(reason,240)},actor)
