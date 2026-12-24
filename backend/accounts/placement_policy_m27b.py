"""Versioned restrictions using the same commercial writer serialization."""
from .placement_rules_m27b import DEFAULT,policy,HOSTS
from . import campaigns_r64 as svc
from django.db import transaction

def current():
    row=svc.latest('placement_policy_m27b','global')
    if not row:return (0,policy(DEFAULT))
    raw=dict(row.payload['policy']);raw['allowlists']={k:v for k,v in raw['allowlists'].items() if k in HOSTS}
    return row.pk,policy(raw)

@transaction.atomic
def publish(actor,expected,config,reason):
    from .models import StudentUser
    from .campaign_rules_r64 import text
    from .business_m09 import owner
    svc.lock();actor=StudentUser.objects.get(pk=actor.pk);owner(actor)
    row=svc.latest('placement_policy_m27b','global');svc.require_revision(row,expected)
    return svc.append('placement_policy_m27b','global',{'policy':policy(config),'reason':text(reason,240)},actor)
