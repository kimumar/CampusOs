from django.db import transaction
from . import campaigns_r64 as svc
from .business_m09 import owner
from .promotion_config_rules_r177 import DEFAULT,validate
KIND='internal_promotion_r177'
def current():
    row=svc.latest(KIND,'global')
    return (row.pk,validate(row.payload['config'])) if row else (0,validate(DEFAULT))
@transaction.atomic
def publish(actor,expected,config,reason):
    owner(actor);svc.lock();svc.require_revision(svc.latest(KIND,'global'),expected)
    return svc.append(KIND,'global',{'config':validate(config),'reason':reason,'previous_revision':expected},actor)
def decorate(creative):
    if not creative:return None
    from cwic.internal_promotions_m25b import PROMOTIONS
    key=next((p['placement'] for p in PROMOTIONS if p['id']==creative['promotion_id']),None)
    if key is None:return None
    revision,config=current(); item=config[key]
    if not item['enabled']:return None
    return {**creative,'title':item['headline'],'copy':item['body'],'creative_revision':revision}
