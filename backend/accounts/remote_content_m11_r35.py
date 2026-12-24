"""Owner-reviewed text overlays; cannot remove the original safety notice."""
from django.db import transaction
from django.utils.crypto import salted_hmac
from cwic.models import DomainEvent, PolicyDocument, FeatureSwitch
from cwic.notices import NOTICES
from cwic.services import record_event
from .remote_m11_r12 import locked, current
from .business_m09 import owner
from .remote_rules_r35 import content_text

KIND='business.contextual_content_r35'

def content():
    row=DomainEvent.objects.filter(kind=KIND).order_by('-pk').first()
    return (row.pk,dict(row.payload['notices'])) if row else (0,{})

@transaction.atomic
def publish(actor,expected,notices,reason):
    owner(actor);locked();revision,_=content()
    if type(expected) is not int or expected!=revision or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:
        raise ValueError('Stale content revision or missing reason')
    return record_event(key=f'r35-content:{revision}',kind=KIND,payload={'notices':content_text(notices,NOTICES),'actor':str(actor.pk),'reason':reason.strip()})

def notices():
    revision,overlays=content()
    values={k:v+('\n\n'+overlays[k] if k in overlays else '') for k,v in NOTICES.items()}
    return {'version':revision,'status':'contextual notices; not contractual terms','notices':values,'results':[{'title':k.replace('_',' ').title(),'body':v} for k,v in values.items()]}

def revision():
    from django.utils import timezone
    from django.conf import settings
    from .policy_runtime_m09 import digest
    from .business_m09 import current as business
    row,_=business()
    state={'remote':current()[0], 'content':content()[0], 'business':row.pk if row else None,
        'legal':list(PolicyDocument.objects.filter(published_at__lte=timezone.now()).order_by('pk').values_list('pk','version')),
        'switches':[(pk,feature,uni,enabled,stamp.isoformat()) for pk,feature,uni,enabled,stamp in FeatureSwitch.objects.order_by('pk').values_list('pk','feature','university_id','enabled','updated_at')],
        'accepted_update_build':getattr(settings,'CW_M19_VERIFIED_UPDATE_BUILD',0)}
    return salted_hmac('campuswalk.remote.r35',digest(state),algorithm='sha256').hexdigest()
