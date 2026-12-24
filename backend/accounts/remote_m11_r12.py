"""Versioned remote controls; no authorization grants and no provider callbacks blocked."""
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
from cwic.models import DomainEvent,PolicyDocument
from cwic.services import record_event
from cwic.notification_rules055 import CATEGORIES as COMMUNITY_CATEGORIES
from .remote_rules_r35 import EXTRA_CATEGORIES
CATEGORIES=COMMUNITY_CATEGORIES|EXTRA_CATEGORIES
from .models import CampusBusinessSettings
from .business_m09 import owner
from .r12_rules import release_config,update_state

KIND='business.remote_controls_r12'
DEFAULT={'minimum_build':0,'recommended_build':0,'update_url':'','disabled_notifications':[], 'retention_push_enabled':True,'community_writes_enabled':True}
LEGAL_KEYS=('terms','privacy','subscription-refund','campus-gigs-disclaimer','whatsapp-partner-agreement')

def locked():
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)

def current():
    row=DomainEvent.objects.filter(kind=KIND).order_by('-pk').first()
    return (row.pk,release_config(row.payload['configuration'],CATEGORIES)) if row else (0,dict(DEFAULT))

@transaction.atomic
def publish(actor,data,expected,reason):
    owner(actor);locked();old,_=current()
    if type(expected) is not int or expected!=old or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Stale revision or missing reason')
    config=release_config(data,CATEGORIES)
    from django.conf import settings
    from .reliability_rules_m19 import effective_minimum
    if config['minimum_build'] and not effective_minimum(config,getattr(settings,'CW_M19_VERIFIED_UPDATE_BUILD',0)):
        raise ValueError('Mandatory updates require independently accepted client build')
    return record_event(key=f'r12-remote-controls:{old}',kind=KIND,payload={'configuration':config,'previous':old,'reason':reason.strip(),'actor':str(actor.pk)})

@transaction.atomic
def publish_legal(actor,key,title,body,expected):
    owner(actor);locked()
    if key not in LEGAL_KEYS or not isinstance(title,str) or not 1<=len(title.strip())<=180 or not isinstance(body,str) or not 1<=len(body.strip())<=40000:raise ValueError('Invalid legal document')
    old=PolicyDocument.objects.filter(key=key).order_by('-version').first()
    if type(expected) is not int or expected!=(old.version if old else 0):raise ValueError('Legal document changed')
    doc=PolicyDocument.objects.create(key=key,version=expected+1,title=title.strip(),body=body.strip(),published_at=timezone.now())
    record_event(key=f'r12-legal:{key}:{doc.version}',kind='business.legal_published_r12',payload={'document':doc.pk,'actor':str(actor.pk)})
    return doc

def published_document(key):
    return PolicyDocument.objects.filter(key=key,published_at__lte=timezone.now()).order_by('-version').first()

def permits_notification(category):
    return category in CATEGORIES and category not in current()[1]['disabled_notifications']

@require_GET
def release_status(request):
    from django.conf import settings
    from .reliability_rules_m19 import effective_minimum
    from .remote_content_m11_r35 import revision as sync_revision
    revision,config=current();config={**config,'minimum_build':effective_minimum(config,getattr(settings,'CW_M19_VERIFIED_UPDATE_BUILD',0))};response=JsonResponse({'revision':revision,'sync_revision':sync_revision(),**config,'update_state':update_state(config,request.headers.get('X-Campus-Build',''))})
    response['Cache-Control']='no-store';return response

# Only explicitly named, nonessential progress telemetry writes can be blocked. Identity,
# recovery, account data reads, support, checkout, deletion and provider routes
# never consult the version policy. Keep enforcement off until native acceptance.
class RemoteControlsMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        from django.conf import settings
        from .reliability_rules_m19 import UPDATE_WRITES,blocks_update
        if request.path in UPDATE_WRITES and request.method in ('POST','PUT','PATCH') and getattr(settings,'CW_M19_VERIFIED_UPDATE_BUILD',0)>0:
            revision,config=current()
            if blocks_update(request.path,request.method,config,request.headers.get('X-Campus-Build',''),settings.CW_M19_VERIFIED_UPDATE_BUILD):
                response=JsonResponse({'detail':'Update Campus Walk to continue editing. Your local data is not deleted.','code':'app_update_required','revision':revision,'minimum_build':config['minimum_build'],'update_url':config['update_url']},status=426)
                response['Cache-Control']='no-store';return response
        return self.get_response(request)
