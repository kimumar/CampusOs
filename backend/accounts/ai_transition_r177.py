from django.db import transaction
from .ai_transition_rules_r177 import DEFAULT,validate
from . import campaigns_r64 as svc
from .business_m09 import owner
KIND='ai_transition_r177'
def current():
    row=svc.latest(KIND,'global')
    return (row.pk,validate(row.payload['config'],stored=True)) if row else (0,dict(DEFAULT))
@transaction.atomic
def publish(actor,expected,config,reason):
    owner(actor);svc.lock();svc.require_revision(svc.latest(KIND,'global'),expected)
    return svc.append(KIND,'global',{'config':validate(config),'reason':reason,'previous_revision':expected},actor)
