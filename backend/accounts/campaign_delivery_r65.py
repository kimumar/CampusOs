"""Group C campaign delivery contract for later D/E placements.
Served events are not claimed as viewed impressions. No personal analytics exported.
"""
from hashlib import sha256
import hmac
from uuid import uuid4
from zoneinfo import ZoneInfo
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction,DatabaseError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent,AcademicMembership
from .models import GrowthFocusM03
from cwic.access056 import decisions
from cwic.services import record_event
from . import campaigns_r64 as svc
from .campaign_rules_r64 import PLACEMENTS
from . import placement_rules_m27b as rules, placement_policy_m27b as policy
VIEWED='business.campaign_viewed_m27b'

SERVED='business.campaign_served_r65'
INTERNAL_SERVED='campuswalk.internal_plus_served_m27b'
CLICK='business.campaign_click_r65'
FEATURE={**rules.FEATURES,'gigs':'gigs'}


def identity(user, day):
    return hmac.new(settings.SECRET_KEY.encode(),f'campaign-r65:{day}:{user.pk}'.encode(),sha256).hexdigest()


def placement_context_allowed(user,placement,now=None):
    """Fail closed for paid tiers, stale/offline contexts, focus and timed assessments."""
    now=now or timezone.now()
    if not user or not user.is_active or not user.email_verified or user.is_staff or user.is_superuser:return False
    if placement not in FEATURE or placement=='pulse':return False
    try:
        if placement in ('student_deals','advertisement_directory'):
            from .commercial_availability_m27c import enabled
            if not enabled(placement):return False
        from .remote_enforcement_m11_r36 import fresh_content_state
        access=fresh_content_state(user,FEATURE[placement],paid=False)
        if access is None:return False
        if access['paid_access']:return False
        if not access['features'].get(FEATURE[placement]):return False
        from .group_f_r75 import privacy_ready
        if not privacy_ready(user):return False
        from .assessment_guard_r147 import active
        if active(user,now):return False
        today=now.astimezone(ZoneInfo('Africa/Lagos')).date()
        if GrowthFocusM03.objects.filter(user=user,state='open',study_day=today,started_at__gte=now-timedelta(hours=2)).exists():return False
        return True
    except (DatabaseError,ValueError,KeyError,TypeError,ObjectDoesNotExist,AttributeError):
        # Paid placement is optional; uncertain entitlement or context never serves.
        return False


def permitted(user,data,placement,now,*,context_checked=False,config=None):
    if placement not in FEATURE:return False
    if placement=='gigs':
        if data['terms']['placement']!='gigs':return False
    if not context_checked and not placement_context_allowed(user,placement,now):return False
    try:
        from .commercial_availability_m27c import paid_allowed
        if not paid_allowed(data):return False
        if placement!='gigs' and not rules.compatible(data,placement,config if config is not None else policy.current()[1]):return False
        if data.get('university_ad_quote') is not None:
            from .university_preference_m27a import student_match
            if not student_match(user,data):return False
        elif data.get('university'):
            if placement!='gigs':
                from .models import StudentProfile
                from cwic.canonical_registry_r177 import equivalence
                if not StudentProfile.objects.filter(user_id=user.pk,selected_university_id__in=equivalence(data['university'])).exists():return False
            elif not AcademicMembership.objects.filter(user=user,verified=True,unit__university_id=data['university']).exists():return False
        return svc.delivery_ready(data,now)
    except (ValueError, KeyError, TypeError, ObjectDoesNotExist,DatabaseError):return False


def _budget():
    from .optional_cost_r98 import require_optional_budget
    from cwic.resource_limits_r98 import optional_resource_check
    require_optional_budget();optional_resource_check()


def _result(row,token,placement):
    data=row.payload;business=svc.latest('partner',data['partner'])
    result={'token':token,'title':data['title'],'copy':data['copy'],'label':'Sponsored','placement':placement,
            'advertiser':(business.payload.get('name') if business else None) or 'Reviewed advertiser',
            'ends_at':data['ends_at']}
    if data.get('creative'):
        from .listing_rules_r163 import MEDIA_FIELDS,TEXT_LIMITS
        from django.urls import reverse
        result['creative']={k:v for k,v in data['creative'].items() if k in TEXT_LIMITS and k not in ('website','cta_url')}
        for field in ('website','cta_url'):
            if data['creative'].get(field):result['creative'][field]=True
        for field in MEDIA_FIELDS:
            if field in data['creative']:result['creative'][field]=reverse('cw_listing_served_media_r163',kwargs={'token':token,'field':field})
    return result


def _same_visit(user,viewer,visit,host,now):
    token=rules.token(settings.SECRET_KEY,viewer,visit)
    event=DomainEvent.objects.filter(key='campaign-served:'+token,kind=SERVED).first()
    if event is None:
        house=DomainEvent.objects.filter(key='internal-plus-served:'+token,kind=INTERNAL_SERVED).first()
        if house is None:return False,None
        if house.payload['placement']!=host or now-house.created_at>timedelta(minutes=10):return True,None
        from .commercial_availability_m27c import enabled
        if not enabled('internal_plus'):return True,None
        result=rules.internal_promotion(host,policy.current()[1],paid_available=False,eligible=True)
        from .promotion_config_r177 import decorate
        result=decorate(result)
        if result and result['promotion_id']==house.payload['promotion_id'] and result['creative_revision']==house.payload.get('creative_revision',0):return True,{**result,'token':token}
        return True,None
    if event.payload['placement']!=host or now-event.created_at>timedelta(minutes=10):return True,None
    c=svc.latest('campaign',event.payload['campaign'])
    if c and c.pk==event.payload['revision'] and permitted(user,c.payload,host,now,context_checked=True):return True,_result(c,token,host)
    # Revocation or preference changes remove the creative; never replace it mid-visit.
    return True,None


def _candidate_pages(host):
    """Rotate bounded keyset pages; exhaust eligible paid candidates before house fallback."""
    from django.db.models import OuterRef,Subquery
    from cwic.resource_admission_r119 import lock
    cursor=lock('m27b-ad-cursor:'+host)
    allrows=DomainEvent.objects.filter(kind=svc.PREFIX+'campaign')
    newest=allrows.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    q=allrows.filter(pk=Subquery(newest),payload__state='approved').order_by('pk')
    pivot=cursor.window
    for section in (q.filter(pk__gt=pivot),q.filter(pk__lte=pivot)):
        last=0
        while True:
            page=list(section.filter(pk__gt=last)[:200])
            if not page:break
            last=page[-1].pk
            cursor.window=last;cursor.save(update_fields=['window'])
            yield page
            if len(page)<200:break


def serve(user,placement,visit=None):
    """One shared writer gate for all device visits, caps and campaign revisions."""
    if placement not in rules.HOSTS:return None
    from .group_d_r70 import placements_enabled
    from .models import StudentUser
    from cwic.resource_admission_r119 import lock as resource_lock
    if not placements_enabled():return None
    try:_budget()
    except (ValueError,OSError,RuntimeError,DatabaseError):return None
    try:return _serve_locked(user,placement,visit)
    except (ValueError,TypeError,KeyError,ObjectDoesNotExist,DatabaseError,OSError,RuntimeError):return None


@transaction.atomic
def _serve_locked(user,placement,visit):
    from .models import StudentUser
    from cwic.resource_admission_r119 import lock as resource_lock
    from .group_d_r70 import placements_enabled
    if not placements_enabled():return None
    # Real UPDATE lock also serializes SQLite writers. Financial mutations keep their existing lock.
    resource_lock('m27b-ad-delivery');svc.lock()
    now=timezone.now();user=StudentUser.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not placement_context_allowed(user,placement,now):return None
    day=now.astimezone(ZoneInfo('Africa/Lagos')).date().isoformat();viewer=identity(user,day)
    visit=rules.visit_id(visit) if visit is not None else str(uuid4())
    # Use an account-scoped visit token independent of the calendar day so replay at midnight cannot serve twice.
    visit_viewer=identity(user,'visit-m27b')
    found,result=_same_visit(user,visit_viewer,visit,placement,now)
    if found:return result if placement_context_allowed(user,placement) else None
    token=rules.token(settings.SECRET_KEY,visit_viewer,visit)
    config=policy.current()[1]
    events=list(DomainEvent.objects.filter(kind=SERVED,payload__viewer=viewer,payload__day=day,created_at__gte=now-timedelta(days=2)).order_by('pk').values_list('payload',flat=True)[:101])
    internal_count=DomainEvent.objects.filter(kind=INTERNAL_SERVED,payload__viewer=viewer,payload__day=day,created_at__gte=now-timedelta(days=2)).count()
    if len(events)+internal_count>=config['daily_limit']:return None
    for event in events:
        if 'advertiser' not in event:
            old=svc.latest('campaign',event['campaign'])
            if not old:return None # missing historical attribution must not evade cap
            event['advertiser']=old.payload['partner']
    from .models import BusinessAcquisitionAccountM26A
    def advertiser_key(account):
        acquisition=BusinessAcquisitionAccountM26A.objects.filter(advertiser_id=account).values_list('acquisition_id',flat=True).first()
        return ('business',acquisition) if acquisition is not None else ('account',account)
    seen_advertisers=[advertiser_key(e['advertiser']) for e in events]
    candidates={}
    for page in _candidate_pages(placement):
        _budget() # fail closed if a long scan encounters resource/cost pressure
        for row in page:
            data=row.payload;cid=data['identity'];partner=data['partner']
            if seen_advertisers.count(advertiser_key(partner))>=config['advertiser_limit']:continue
            if sum(e['campaign']==cid for e in events)>=data['terms']['frequency']:continue
            if permitted(user,data,placement,now,context_checked=True,config=config):candidates[cid]=row
        if candidates:break
    if not candidates:
        user.refresh_from_db();now=timezone.now()
        if day!=now.astimezone(ZoneInfo('Africa/Lagos')).date().isoformat():return None
        from .commercial_availability_m27c import enabled
        if not enabled('internal_plus'):return None
        house=rules.internal_promotion(placement,config,paid_available=False,eligible=placement_context_allowed(user,placement,now))
        from .promotion_config_r177 import decorate
        house=decorate(house)
        if house is None:return None
        # Separate nonbillable serve event for shared visit/day caps only. No paid impression or commission.
        record_event(key='internal-plus-served:'+token,kind=INTERNAL_SERVED,payload={'viewer':viewer,'day':day,'placement':placement,'promotion_id':house['promotion_id'],'creative_revision':house['creative_revision'],'analytics_account':identity(user,'house-m27c')})
        if not placement_context_allowed(user,placement):
            transaction.set_rollback(True);return None
        return {**house,'token':token}
    selected=rules.rank(settings.SECRET_KEY,visit,candidates,[e['campaign'] for e in events])[0];row=candidates[selected]
    # Student preference/entitlement checked again before the actual event commit.
    user.refresh_from_db()
    now=timezone.now()
    if day!=now.astimezone(ZoneInfo('Africa/Lagos')).date().isoformat():return None
    if not permitted(user,row.payload,placement,now):return None
    from .models import StudentProfile
    institution=StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()
    record_event(key='campaign-served:'+token,kind=SERVED,payload={'campaign':selected,'advertiser':row.payload['partner'],'viewer':viewer,'day':day,'revision':row.pk,'placement':placement,'reach_key':identity(user,'campaign-reach:'+selected),'selected_institution':institution})
    result=_result(row,token,placement)
    if not permitted(user,row.payload,placement,timezone.now()):
        transaction.set_rollback(True);return None
    return result


@transaction.atomic
def _interaction(user,token,placement=None,*,viewed=False):
    if not isinstance(token,str) or len(token)!=32:raise ValueError('Invalid interaction token')
    svc.lock();now=timezone.now();row=DomainEvent.objects.filter(kind=SERVED,key='campaign-served:'+token).first()
    from .models import StudentUser
    user=StudentUser.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if user is None:raise PermissionError('Unknown campaign interaction')
    if not row or (placement is not None and row.payload['placement']!=placement) or now-row.created_at>timedelta(hours=24) or row.payload['viewer']!=identity(user,row.payload['day']):raise PermissionError('Unknown campaign interaction')
    c=svc.latest('campaign',row.payload['campaign'])
    if row.payload['placement']!='gigs':
        from .group_d_r70 import placements_enabled
        if not placements_enabled():raise ValueError('Promotion delivery disabled')
    if not c or c.pk!=row.payload['revision'] or not permitted(user,c.payload,row.payload['placement'],now):raise ValueError('Campaign is no longer available')
    result=record_event(key=('campaign-viewed:' if viewed else 'campaign-click:')+token,kind=VIEWED if viewed else CLICK,payload={'campaign':row.payload['campaign'],'served':row.pk})
    if not permitted(user,c.payload,row.payload['placement'],timezone.now()):raise ValueError('Campaign is no longer available')
    return result

def click(user,token,placement=None):return _interaction(user,token,placement)

def view(user,token,placement=None):return _interaction(user,token,placement,viewed=True)


@transaction.atomic
def cta(user,token,placement,field):
    """Resolve only a current reviewed HTTPS destination after shared permission check."""
    if field not in ('website','cta_url','whatsapp'):raise ValueError('Unknown destination')
    receipt=_interaction(user,token,placement)
    c=svc.latest('campaign',receipt.payload['campaign'])
    from .listing_rules_r163 import link
    value=c.payload['creative'][field]
    if field=='whatsapp':
        import re
        digits=re.sub(r'[^0-9]','',value)
        if digits.startswith('0') and len(digits)==11:digits='234'+digits[1:]
        if not 8<=len(digits)<=15 or digits.startswith('0'):raise ValueError('Invalid WhatsApp contact')
        destination=link('https://wa.me/'+digits)
    else:destination=link(value)
    record_event(key='campaign-cta:'+token+':'+field,kind='business.campaign_cta_r174',payload={'campaign':c.payload['identity'],'served':receipt.payload['served'],'field':field})
    if not permitted(user,c.payload,placement,timezone.now()):raise ValueError('Campaign is no longer available')
    return destination


def metrics(cid):
    from .commercial_metrics_m27c import campaign_metrics
    return campaign_metrics(cid)


@transaction.atomic
def internal_interaction(user,token,placement,*,viewed=False):
    from .models import StudentUser
    from .commercial_availability_m27c import enabled
    from .group_d_r70 import placements_enabled
    if not isinstance(token,str) or len(token)!=32:raise ValueError('Invalid promotion token')
    svc.lock();now=timezone.now()
    user=StudentUser.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    row=DomainEvent.objects.filter(kind=INTERNAL_SERVED,key='internal-plus-served:'+token).first()
    if not user or not row or row.payload['placement']!=placement or now-row.created_at>timedelta(hours=24) or row.payload['viewer']!=identity(user,row.payload['day']):raise PermissionError('Unknown promotion interaction')
    if not placements_enabled() or not enabled('internal_plus') or not placement_context_allowed(user,placement,now):raise PermissionError('Promotion unavailable')
    from .promotion_config_r177 import decorate
    creative=decorate(rules.internal_promotion(placement,policy.current()[1],paid_available=False,eligible=True))
    if not creative or creative['promotion_id']!=row.payload['promotion_id'] or creative['creative_revision']!=row.payload.get('creative_revision',0):raise PermissionError('Promotion revision unavailable')
    from .commercial_metrics_m27c import HOUSE_VIEW,HOUSE_CLICK
    result=record_event(key=('internal-plus-viewed:' if viewed else 'internal-plus-click:')+token,kind=HOUSE_VIEW if viewed else HOUSE_CLICK,payload={'served':row.pk,'placement':placement,'promotion_id':row.payload['promotion_id'],'analytics_account':identity(user,'house-m27c')})
    if not placements_enabled() or not enabled('internal_plus') or not placement_context_allowed(user,placement):raise PermissionError('Promotion unavailable')
    return result


def served_media(user,token,field):
    from .listing_rules_r163 import MEDIA_FIELDS
    from .listing_media_r163 import checked_file
    from .group_d_r70 import placements_enabled
    from .models import StudentUser
    from .assessment_guard_r147 import active
    if field not in MEDIA_FIELDS or not isinstance(token,str) or len(token)!=32 or not placements_enabled():raise PermissionError('Unavailable creative')
    now=timezone.now();user=StudentUser.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not user or active(user,now):raise PermissionError('Unavailable creative')
    row=DomainEvent.objects.filter(kind=SERVED,key='campaign-served:'+token).first()
    if not row or now-row.created_at>timedelta(minutes=10) or row.payload['viewer']!=identity(user,row.payload['day']):raise PermissionError('Unavailable creative')
    c=svc.latest('campaign',row.payload['campaign'])
    if not c or c.pk!=row.payload['revision'] or not permitted(user,c.payload,row.payload['placement'],now):raise PermissionError('Unavailable creative')
    try:_budget()
    except (ValueError,OSError,RuntimeError,DatabaseError) as exc:raise PermissionError('Optional media unavailable') from exc
    path=checked_file(c.payload['creative'][field])
    from cwic.resource_admission_r119 import lock
    from cwic.resource_admission_rules_r119 import next_reservation
    with transaction.atomic():
        row=lock('m27b-ad-media-egress');hour=int(now.timestamp())//3600
        cap=policy.current()[1]['media_hour_bytes']
        try:row.reserved_bytes=next_reservation(row.window,row.reserved_bytes,hour,path.stat().st_size,cap)
        except ValueError as exc:raise PermissionError('Optional media allowance exhausted') from exc
        row.window=hour;row.save(update_fields=['window','reserved_bytes'])
    user.refresh_from_db()
    # Revalidate just before opening the private file; in-flight response bytes cannot be recalled.
    event=DomainEvent.objects.filter(kind=SERVED,key='campaign-served:'+token).first()
    c=svc.latest('campaign',event.payload['campaign']) if event else None
    now=timezone.now()
    if not placements_enabled() or not event or now-event.created_at>timedelta(minutes=10) or event.payload['viewer']!=identity(user,event.payload['day']) or not c or c.pk!=event.payload['revision'] or not permitted(user,c.payload,event.payload['placement'],now):raise PermissionError('Unavailable creative')
    return path


def voluntary_listings(user,host,limit=20):
    try:return _voluntary_listings(user,host,limit)
    except (DatabaseError,ValueError,KeyError,TypeError,ObjectDoesNotExist,AttributeError):return []

def _voluntary_listings(user,host,limit=20):
    """Deliberate Student Deals / Events browse; no served placement or frequency charge."""
    if host not in ('student_deals','events','advertisement_directory') or type(limit) is not int or not 1<=limit<=20:return []
    from .commercial_availability_m27c import enabled,paid_allowed
    if host in ('student_deals','advertisement_directory') and not enabled(host):return []
    from .group_d_r70 import placements_enabled
    from .remote_enforcement_m11_r36 import permits_feature_content
    from .group_f_r75 import privacy_ready
    from .assessment_guard_r147 import active
    from .models import StudentUser,StudentProfile
    now=timezone.now()
    user=StudentUser.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not user or not placements_enabled() or not permits_feature_content(user,'connect',now) or not privacy_ready(user) or active(user,now):return []
    if GrowthFocusM03.objects.filter(user=user,state='open',study_day=now.astimezone(ZoneInfo('Africa/Lagos')).date(),started_at__gte=now-timedelta(hours=2)).exists():return []
    try:_budget()
    except (ValueError,OSError,RuntimeError,DatabaseError):return []
    from .university_preference_m27a import student_match
    selected=StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()
    kinds={'event'} if host=='events' else {'campus_business'} if host=='student_deals' else {'campus_business','event','corporate_sponsor','feature_sponsor'};items=[]
    for row in svc.rows('campaign',limit=200):
        data=row.payload
        try:
            if not paid_allowed(data):continue
            if data['terms']['kind'] not in kinds or not rules.compatible(data,host,rules.DEFAULT) or not svc.delivery_ready(data,now):continue
            if data.get('university_ad_quote') is not None:
                if not student_match(user,data):continue
            elif data.get('university'):
                from cwic.canonical_registry_r177 import same_selection
                if not same_selection(selected,[data['university']]):continue
            business=svc.latest('partner',data['partner'])
            items.append({'title':data['title'],'copy':data['copy'],'advertiser':business.payload['name'],'ends_at':data['ends_at'],'label':'Commercial listing'})
            if len(items)>=limit:break
        except (ValueError,KeyError,TypeError,ObjectDoesNotExist,DatabaseError):continue
    fresh=StudentUser.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    now=timezone.now()
    if not fresh or not placements_enabled() or not permits_feature_content(fresh,'connect',now) or not privacy_ready(fresh) or active(fresh,now):return []
    if host in ('student_deals','advertisement_directory') and not enabled(host):return []
    if GrowthFocusM03.objects.filter(user=fresh,state='open',study_day=now.astimezone(ZoneInfo('Africa/Lagos')).date(),started_at__gte=now-timedelta(hours=2)).exists():return []
    if StudentProfile.objects.filter(user_id=fresh.pk).values_list('selected_university_id',flat=True).first()!=selected:return []
    return items
