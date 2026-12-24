"""Owner-versioned launch visibility. Never alters existing financial records."""
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent
from . import campaigns_r64 as svc

DEFAULT={'student_deals':False,'advertisement_directory':False,'paid_delivery':False,'internal_plus':True}
KIND='commercial_availability_m27c'

def validate(config):
    if not isinstance(config,dict) or set(config)!=set(DEFAULT) or any(type(v) is not bool for v in config.values()):
        raise ValueError('Complete boolean commercial availability configuration required')
    return dict(config)

def current():
    row=svc.latest(KIND,'global')
    return (row.pk,validate(row.payload['config'])) if row else (0,dict(DEFAULT))

def enabled(key):
    if key not in DEFAULT:raise ValueError('Unknown commercial switch')
    return current()[1][key]

def funded_obligation(data,now=None):
    """Future approved periods are obligations too; never extinguish them by a visibility switch."""
    from .listing_rules_r163 import aware
    end=aware(data['ends_at'])
    return bool(data['state'] in ('approved','submitted') and (not data.get('published_at') or (end and end>(now or timezone.now()))) and svc.funding(data)[0])

def legacy_obligation(data):
    """Grandfather a pre-cutover funded, deliverable contract, never a new sale."""
    boundary=DomainEvent.objects.filter(key='commercial-availability-r173-boundary',kind='business.commercial_launch_boundary_r173').first()
    if not boundary:return False
    first=DomainEvent.objects.filter(kind=svc.PREFIX+'campaign',payload__identity=data['identity']).order_by('pk').first()
    return bool(first and first.created_at<boundary.created_at and funded_obligation(data))

def paid_allowed(data):
    return enabled('paid_delivery') or legacy_obligation(data)

def require_sale(kind):
    if kind in ('campus_business','event') and not enabled('paid_delivery'):
        raise ValueError('New commercial advertisement purchases are not yet available')

@transaction.atomic
def publish(actor,expected,config,reason):
    from .business_m09 import owner
    from .campaign_rules_r64 import text
    owner(actor);svc.lock()
    row=svc.latest(KIND,'global');svc.require_revision(row,expected)
    config=validate(config)
    if not config['paid_delivery'] and current()[1]['paid_delivery']:
        # Do not silently terminate funded current contractual obligations.
        from django.db.models import OuterRef,Subquery
        q=DomainEvent.objects.filter(kind=svc.PREFIX+'campaign')
        latest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
        for candidate in q.filter(pk=Subquery(latest),payload__state__in=['approved','submitted']).iterator(chunk_size=100):
            if funded_obligation(candidate.payload) and not legacy_obligation(candidate.payload):
                raise ValueError('Resolve funded active campaign obligations before disabling commercial delivery')
    return svc.append(KIND,'global',{'config':config,'reason':text(reason,240)},actor)
