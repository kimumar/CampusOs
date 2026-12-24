"""Owner proposal gateway. Existing services remain authoritative for writes.
Signed, session-bound previews are nonbinding. A unique durable event consumes
confirmation exactly once in the same transaction as supported database writes.
"""
import secrets,hashlib
from django.core import signing
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent
from . import campaigns_r64 as svc
from .executive_rules_r175 import owner_allowed
from .executive_action_rules_r176 import validate,digest,TTL
from .campaign_rules_r64 import text
SALT='campuswalk-executive-confirm-r176-v1'

# Only integrated services can be executed. Other requested actions can remain
# nonbinding drafts until their authoritative execution path is integrated.
EXECUTABLE=frozenset(('university_ad','listing_rate','listing_commission','placement','availability','business','payments','staff','representative','institution','campaign_review','campaign_draft','notification','support_draft','competition_draft','worker','discovery_retry','ai_transition','internal_promotion','capacity','announcement_moderate','service_notice','registry_refresh','outer_worker','campaign_package','campaign_category','listing_publish','campaign_plan','support_policy'))

def row_snapshot(row):
    return (row.pk,dict(row.payload)) if row else (0,{})

def snapshot(action,args):
    if action=='support_policy':
        from .supervision_r179 import current
        return current()
    if action=='outer_worker':
        from .outer_worker_r177 import snapshot as read
        return read(args)
    if action=='registry_refresh':
        from .registry_review_r177 import snapshot as read
        return read()
    if action=='service_notice':
        from .owner_notice_r177 import snapshot as read
        return read(args)
    if action=='ai_transition':
        from .ai_transition_r177 import current
        return current()
    if action=='internal_promotion':
        from .promotion_config_r177 import current
        return current()
    if action=='capacity':
        from cwic.capacity_m27b import current
        return current()
    if action=='discovery_retry':
        from campus_gigs.owner_retry_r177 import snapshot as read
        return read(args['source_id'])
    if action=='announcement_moderate':
        from cwic.models import Announcement
        r=Announcement.objects.get(pk=args['id'],unit__isnull=False,faculty='',course__isnull=True)
        if not r.level:raise ValueError('Class announcement required')
        data={'id':r.pk,'withdrawn':r.withdrawn,'unit':r.unit_id,'level':r.level,'content_hash':digest({'title':r.title,'body':r.body})}
        return digest(data),data
    if action=='worker':
        from cwic.autopilot052 import tasks
        from cwic.models import OperationRun
        from cwic.task_control_m07 import paused,CONTROL
        from campus_gigs.models import MaintenanceRun
        name=args['worker']
        if name not in tasks():raise ValueError('Unknown registered internal task')
        r=OperationRun.objects.filter(task=name).first()
        event=MaintenanceRun.objects.filter(task=CONTROL,details__handler=name).order_by('-pk').first()
        data={'name':name,'paused':paused(name),'control_revision':event.pk if event else 0,'lease':r.lease_id if r else '', 'next_due':r.next_due.isoformat() if r else None,'lease_until':r.lease_until.isoformat() if r and r.lease_until else None}
        return digest(data),data
    if action=='university_ad':
        from .university_ad_config_r176 import current
        return current()
    if action=='listing_rate':
        from .listing_service_r163 import current_rate
        return current_rate()
    if action=='listing_commission':
        from .models import ListingCommissionPolicyM26A
        r=ListingCommissionPolicyM26A.objects.order_by('-effective_at','-pk').first()
        return (r.pk,{k:getattr(r,k) for k in ('initial_kobo','renewal_kobo','renewal_limit')}) if r else (0,{'initial_kobo':200000,'renewal_kobo':100000,'renewal_limit':4})
    if action=='placement':
        from .placement_policy_m27b import current
        return current()
    if action=='availability':
        from .commercial_availability_m27c import current
        return current()
    if action=='business':
        from .models import BusinessPolicyM09
        from .business_m09 import current
        r=BusinessPolicyM09.objects.order_by('-pk').first()
        return (r.pk if r else 0,current()[1])
    if action=='payments':
        from .payment_control_r176 import current
        return current()
    if action=='staff':return row_snapshot(svc.latest('staff_configuration_r176',args['user_id']))
    if action=='representative':
        from .owner_registry_r176 import rep_snapshot
        return rep_snapshot(args)
    if action=='institution':
        from .owner_registry_r176 import institution_snapshot
        return institution_snapshot(args)
    if action=='campaign_package':
        return row_snapshot(svc.latest('package',args['id'])) if args['id'] else (0,{})
    if action=='campaign_category':return row_snapshot(svc.latest('switch',args['kind']))
    if action=='campaign_plan':
        from .campaign_plan_r178 import snapshot as read
        return read(args)
    if action=='listing_publish':
        r=svc.latest('campaign',args['id'])
        if not r:raise ValueError('Unknown listing')
        # Bound to creative, schedule, immutable funding terms and state; recheck funding at execution.
        return r.pk,{'state':r.payload['state'],'creative_hash':digest(r.payload['creative']),'terms':r.payload['terms'],'starts_at':r.payload['starts_at'],'ends_at':r.payload['ends_at'],'published_at':r.payload.get('published_at')}
    if action=='campaign_review':
        r=svc.latest('campaign',args['id'])
        if not r:raise ValueError('Unknown campaign')
        return r.pk,{'state':r.payload['state'],'terms':r.payload['terms'],'university':r.payload.get('university'),'starts_at':r.payload['starts_at'],'ends_at':r.payload['ends_at']}
    if action=='campaign_draft':
        r=svc.latest('listing_draft',args['id']) if args['id'] else None
        return row_snapshot(r)
    if action=='notification':
        from .remote_content_m11_r35 import content
        return content()
    if action=='support_draft':
        from .models import SupportTicket
        r=SupportTicket.objects.get(pk=args['ticket'])
        from .support_chat_r180 import review_snapshot
        data={'id':r.pk,'resolved':r.is_resolved,'message_hash':digest({'message':r.message,'category':r.category}),'thread_sha256':review_snapshot(r)}
        if r.is_resolved:raise ValueError('Current unresolved ticket required')
        return digest(data),data
    if action=='competition_draft':
        from cwic.models import University
        u=University.objects.get(pk=args['university_id'])
        if u.registry_metadata.get('merged_into_r177'):raise ValueError('Select current canonical institution')
        data={'id':u.pk,'name':u.name,'registry_key':u.registry_key,'metadata':u.registry_metadata}
        return digest(data),data
    raise ValueError('No executable service for this proposal')

def preview(actor,session_key,action,args,reason,*,local_console=False):
    if not owner_allowed(actor) or not session_key:raise PermissionError('Owner session required')
    args=validate(action,args);reason=text(reason,240)
    if action=='outer_worker' and local_console is not True:raise PermissionError('Local console required')
    if action not in EXECUTABLE:return {'action':action,'proposed':args,'reason':reason,'executable':False,'token':None}
    revision,before=snapshot(action,args)
    payload={'actor':str(actor.pk),'session':hashlib.sha256(session_key.encode()).hexdigest(),'action':action,'args':args,'reason':reason,'revision':revision,'before_hash':digest(before),'nonce':secrets.token_hex(24)}
    token=signing.dumps(payload,salt=SALT,compress=True)
    return {'action':action,'before':before,'proposed':args,'reason':reason,'revision':revision,'executable':True,'token':token}

def _execute(actor,action,args,revision,reason):
    if action=='support_policy':
        from .supervision_r179 import publish
        return publish(actor,revision,args,reason).pk
    if action=='registry_refresh':
        from .registry_review_r177 import refresh
        return refresh(actor,args,revision,reason).pk
    if action=='service_notice':
        from .owner_notice_r177 import publish
        return publish(actor,args,revision,reason).pk
    if action=='ai_transition':
        from .ai_transition_r177 import publish
        return publish(actor,revision,args,reason).pk
    if action=='internal_promotion':
        from .promotion_config_r177 import publish
        return publish(actor,revision,args,reason).pk
    if action=='capacity':
        from cwic.capacity_m27b import publish
        return publish(actor,revision,args,reason).pk
    if action=='discovery_retry':
        from campus_gigs.owner_retry_r177 import request
        return request(actor,args['source_id'],reason).pk
    if action=='announcement_moderate':
        from cwic.models import Announcement
        r=Announcement.objects.select_for_update().get(pk=args['id'],unit__isnull=False,faculty='',course__isnull=True)
        if not r.level or r.withdrawn:raise ValueError('Current class announcement required')
        r.withdrawn=True;r.save(update_fields=['withdrawn'])
        return svc.append('announcement_moderation_r177',str(r.pk),{'unit':r.unit_id,'level':r.level,'reason':reason,'withdrawn':True},actor).pk
    if action=='worker':
        from cwic.autopilot052 import tasks
        from cwic.task_control_m07 import control,CONTROL
        from campus_gigs.models import MaintenanceRun
        control(actor,args['worker'],args['operation'],tasks())
        return MaintenanceRun.objects.filter(task=CONTROL,details__handler=args['worker']).order_by('-pk').values_list('pk',flat=True).first()
    if action=='university_ad':
        from .university_ad_config_r176 import publish
        return publish(actor,revision,args,reason).pk
    if action=='listing_rate':
        from .listing_service_r163 import publish_rate
        return publish_rate(actor,revision,args['amount_kobo'],args['days'],reason).pk
    if action=='listing_commission':
        from .business_acquisition_m26a import publish_listing_policy
        return publish_listing_policy(actor,revision,args['initial_kobo'],args['renewal_kobo'],args['renewal_limit'],reason).pk
    if action=='placement':
        from .placement_policy_m27b import publish
        return publish(actor,revision,args,reason).pk
    if action=='availability':
        from .commercial_availability_m27c import publish
        return publish(actor,revision,args,reason).pk
    if action=='business':
        from .business_m09 import publish_owner_configuration
        return publish_owner_configuration(actor,args,reason,revision).pk
    if action=='payments':
        from .payment_control_r176 import publish
        return publish(actor,revision,args,reason).pk
    if action=='staff':
        from .owner_registry_r176 import configure_staff
        return configure_staff(actor,args,reason).pk
    if action=='representative':
        from .owner_registry_r176 import configure_rep
        return configure_rep(actor,args,reason).pk
    if action=='institution':
        from .owner_registry_r176 import correct_institution
        return correct_institution(actor,args,reason).pk
    if action=='campaign_package':return svc.publish_package(actor,args['id'],revision,args['title'],args['kind'],args['placement'],args['amount_kobo'],args['days'],args['frequency'],args['enabled']).pk
    if action=='campaign_category':return svc.set_category(actor,args['kind'],revision,args['enabled']).pk
    if action=='campaign_plan':
        from .campaign_plan_r178 import prepare
        return prepare(actor,args,revision,reason).pk
    if action=='listing_publish':
        from .listing_service_r163 import publish_listing
        return publish_listing(actor,args['id'],revision,reason).pk
    if action=='campaign_review':return svc.review_campaign(actor,args['id'],revision,args['decision'],args['agreement_id'] or None,reason,args['contract_digest']).pk
    if action=='campaign_draft':
        from .listing_service_r163 import save_draft
        return save_draft(actor,args['partner'],args['id'],revision,args['creative'],{},as_owner=True).pk
    if action=='notification':
        from .remote_content_m11_r35 import publish
        result=publish(actor,revision,args['notices'],reason)
        return getattr(result,'pk',None)
    if action in ('support_draft','competition_draft'):
        # Owner-only private preparation records; no message sent, public competition,
        # funding commitment, entitlement or cash obligation is created.
        _,target=snapshot(action,args)
        return svc.append('executive_private_draft_r176',secrets.token_hex(16),{'type':action,'draft':args,'reason':reason,'target_hash':digest(target)},actor).pk
    raise ValueError('Action unavailable')

@transaction.atomic
def _commit(actor,session_key,token,*,confirmed,fresh_mfa,local_console=False):
    if not session_key or not owner_allowed(actor) or confirmed is not True or not callable(fresh_mfa) or not fresh_mfa():raise PermissionError('Explicit confirmation and fresh owner MFA required')
    if not isinstance(token,str) or len(token)>50000:raise ValueError('Invalid confirmation')
    try:p=signing.loads(token,salt=SALT,max_age=TTL)
    except signing.BadSignature as exc:raise ValueError('Invalid or expired confirmation') from exc
    if p['actor']!=str(actor.pk) or p['session']!=hashlib.sha256(session_key.encode()).hexdigest():raise PermissionError('Confirmation belongs to another session')
    action=p['action'];args=validate(action,p['args'])
    if action not in EXECUTABLE:raise ValueError('Action unavailable')
    if action=='outer_worker' and local_console is not True:raise PermissionError('Local console required')
    svc.lock()
    from .models import StudentUser
    actor=StudentUser.objects.select_for_update().get(pk=actor.pk)
    if not owner_allowed(actor) or not fresh_mfa():raise PermissionError('Owner authorization changed')
    if action=='worker':
        from cwic.models import OperationRun
        from cwic.autopilot052 import tasks
        if args['worker'] not in tasks():raise ValueError('Unconfigured task')
        list(OperationRun.objects.select_for_update().filter(task=args['worker']))
    if action=='discovery_retry':
        from campus_gigs.models import JobSource,SourceEvidence037
        JobSource.objects.select_for_update().get(pk=args['source_id'])
        list(SourceEvidence037.objects.select_for_update().filter(source_id=args['source_id']))
    if action=='support_draft':
        from .models import SupportTicket
        SupportTicket.objects.select_for_update().get(pk=args['ticket'])
    if action=='announcement_moderate':
        from cwic.models import Announcement
        Announcement.objects.select_for_update().get(pk=args['id'])
    revision,before=snapshot(action,args)
    if revision!=p['revision'] or digest(before)!=p['before_hash']:raise ValueError('Target changed; review another proposal')
    key='executive-confirm-r176:'+p['nonce']
    if DomainEvent.objects.filter(key=key).exists():raise ValueError('Confirmation already used')
    # Unique key protects concurrent replay even if both requests observed absence.
    receipt=DomainEvent.objects.create(key=key,kind='business.executive_action_r176',payload={'actor':str(actor.pk),'action':action,'target_revision':revision,'before_hash':digest(before),'arguments_hash':digest(args),'reason':p['reason'],'confirmed':True,'mfa':True,'state':'committing'})
    if action=='outer_worker':
        # External side effects must not execute inside a rollbackable transaction.
        receipt.payload.update(state='dispatching',before=before)
        receipt.save(update_fields=['payload'])
        return {'receipt':receipt.pk,'state':'dispatching','outer_args':args,'before':before}
    result=_execute(actor,action,args,revision,p['reason'])
    if action in ('campaign_draft','campaign_package') and not args['id']:
        actual=DomainEvent.objects.get(pk=result);args={**args,'id':actual.payload['identity']}
    after_revision,after=snapshot(action,args)
    # Avoid recording raw support or private draft contents; retain digests and source event IDs.
    receipt.payload.update(state='committed',result_id=result,after_revision=after_revision,after_hash=digest(after))
    if action in ('university_ad','listing_rate','listing_commission','placement','availability','business','payments','ai_transition','internal_promotion','capacity'):
        receipt.payload.update(before=before,after=after)
    receipt.save(update_fields=['payload'])
    return {'receipt':receipt.pk,'result_id':result,'state':'committed'}


def execute(actor,session_key,token,*,confirmed,fresh_mfa,local_console=False):
    """Record rejected owner attempts only after the failed transaction rolls back.
    No token, raw private content, credentials, or exception string in the receipt.
    """
    from django.core.exceptions import ObjectDoesNotExist,ValidationError
    from django.db import IntegrityError
    try:
        if transaction.get_connection().in_atomic_block:
            raise ValueError("Executive execution requires an outermost transaction")
        result=_commit(actor,session_key,token,confirmed=confirmed,fresh_mfa=fresh_mfa,local_console=local_console)
    except (ValueError,KeyError,TypeError,PermissionError,ObjectDoesNotExist,ValidationError,IntegrityError) as exc:
        if owner_allowed(actor):
            mark=hashlib.sha256(token[:50000].encode()).hexdigest() if isinstance(token,str) else 'invalid'
            key='executive-rejected-r177:'+hashlib.sha256(f'{actor.pk}:{mark}:{type(exc).__name__}'.encode()).hexdigest()
            DomainEvent.objects.get_or_create(key=key,defaults={'kind':'business.executive_rejected_r177','payload':{'actor':str(actor.pk),'token_hash':mark,'state':'rejected','failure_type':type(exc).__name__}})
        raise

    if result['state']!='dispatching':return result
    from .outer_worker_r177 import dispatch
    from .models import StudentUser
    receipt=DomainEvent.objects.get(pk=result['receipt'])
    try:
        # A replay is already consumed. Refresh authority and MFA before dispatch.
        actor=StudentUser.objects.get(pk=actor.pk)
        if not owner_allowed(actor) or not fresh_mfa() or not local_console:raise PermissionError('Owner authority changed')
        outcome=dispatch(actor,result['outer_args'],result['before'])
        receipt.payload.update(state=outcome)
    except Exception:
        receipt.payload.update(state='outcome_unknown')
    receipt.save(update_fields=['payload'])
    return {'receipt':receipt.pk,'state':receipt.payload['state']}
