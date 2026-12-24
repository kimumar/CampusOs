"""Owner-only management of dormant staff grants and existing class/registry models."""
from django.utils import timezone
from django.db import transaction
from cwic.models import University,AcademicUnit,AcademicMembership,PublishingGrant,RepresentativeGrant,RepresentativeInvite055n
from . import campaigns_r64 as svc
from .business_m09 import owner
from .executive_action_rules_r176 import digest,timestamp
from .models import StudentUser

@transaction.atomic
def configure_staff(actor,args,reason):
    from .staff_rules_r176 import validate_grant
    owner(actor);svc.lock();p=validate_grant(args)
    user=StudentUser.objects.select_for_update().get(pk=p['user_id'])
    if user.pk==actor.pk or user.is_staff or user.is_superuser or not user.is_active or not user.email_verified:raise PermissionError('Ordinary active account required; no owner role change')
    if University.objects.filter(pk__in=p['institution_ids']).count()!=len(p['institution_ids']):raise ValueError('Unknown institution scope')
    old=svc.latest('staff_configuration_r176',str(user.pk))
    operation=p['operation'];state={'invite':'invited','assign':'configured','modify':'configured','suspend':'suspended','revoke':'revoked'}[operation]
    if operation=='assign' and (not old or old.payload['state']!='accepted' or timestamp(old.payload['expires_at'])<=timezone.now()):raise ValueError('Invitation acceptance required')
    if operation=='modify' and (not old or old.payload['state']!='configured'):raise ValueError('Configured invitation required')
    if operation in ('assign','modify','suspend','revoke') and not old:raise ValueError('Invite or existing configuration required')
    if operation in ('invite','assign','modify') and timestamp(p['expires_at'])<=timezone.now():raise ValueError('Future expiry required')
    if old and old.payload['state']=='revoked' and operation!='invite':raise ValueError('New invitation required after revocation')
    if operation in ('suspend','revoke'):p={**p,'bundles':[],'capabilities':[],'institution_ids':[]}
    return svc.append('staff_configuration_r176',str(user.pk),{**p,'state':state,'access_enabled':False,'previous_revision':old.pk if old else 0,'reason':reason},actor)

def rep_snapshot(args):
    grants=list(PublishingGrant.objects.filter(user_id=args['user_id'],unit_id=args['unit_id'],kind='class',level=args['level']).order_by('pk').values('pk','active','expires_at'))
    for row in grants:row['expires_at']=row['expires_at'].isoformat()
    legacy=list(RepresentativeGrant.objects.filter(user_id=args['user_id'],unit_id=args['unit_id'],level=args['level']).order_by('pk').values('pk','active','expires_at'))
    for row in legacy:row['expires_at']=row['expires_at'].isoformat()
    old=svc.latest('representative_r176',f"{args['unit_id']}:{args['level']}:{args['user_id']}")
    group=list(PublishingGrant.objects.filter(unit_id=args['unit_id'],kind='class',level=args['level'],active=True).order_by('pk').values_list('pk',flat=True))
    from cwic.rep_authority_r178 import reviewed_roles
    from cwic.class_delegate_r351 import live_slots
    before={'grants':grants,'legacy':legacy,'group_grant_ids':group,'reviewed_roles':[(pk,str(uid),role) for pk,uid,role in reviewed_roles(args['unit_id'],args['level'])],'configuration_revision':old.pk if old else 0,'pending_class_slots':[s.pk for s in live_slots(args['unit_id'],args['level']) if not s.accepted_at]}
    return digest(before),before

@transaction.atomic
def configure_rep(actor,args,reason):
    owner(actor);svc.lock();now=timezone.now()
    unit=AcademicUnit.objects.select_for_update().get(pk=args['unit_id']);user=StudentUser.objects.get(pk=args['user_id']);level=args['level']
    key=f'{unit.pk}:{level}:{user.pk}'
    if args['operation']=='authorize':
        if user.is_staff or user.is_superuser or not user.is_active or not user.email_verified or not AcademicMembership.objects.filter(user=user,unit=unit,level=level,verified=True).exists():raise PermissionError('Verified class membership required')
        expires=timestamp(args['expires_at'])
        if expires<=now:raise ValueError('Future grant expiry required')
        from cwic.rep_authority_r178 import reviewed_roles
        from cwic.class_delegate_r351 import live_slots
        slots=live_slots(unit.pk,level,now)
        if any(s.grant.user_id==user.pk for s in slots):
            raise ValueError('Resolve principal-appointed role or reservation before owner authorization')
        roles=[role for _,uid,role in reviewed_roles(unit.pk,level,now) if uid!=user.pk]
        roles+=['delegate' for s in slots if not s.accepted_at]
        if len(roles)>=3:raise ValueError('Class representative limit reached')
        if args['role']=='principal' and any(r in ('principal','unknown') for r in roles):raise ValueError('Resolve current principal designation first')
        if args['role']=='delegate' and (roles.count('delegate')>=2 or 'unknown' in roles or 'principal' not in roles):raise ValueError('One designated principal and at most two delegates required')
        PublishingGrant.objects.filter(user=user,unit=unit,kind='class',level=level,active=True).update(active=False)
        RepresentativeGrant.objects.filter(user=user,unit=unit,level=level,active=True).update(active=False)
        grant=PublishingGrant.objects.create(user=user,university=unit.university,kind='class',unit=unit,level=level,expires_at=expires,active=True)
        gid=grant.pk
    else:
        q=PublishingGrant.objects.filter(user=user,unit=unit,kind='class',level=level)
        RepresentativeInvite055n.objects.filter(grant__in=q,used_at__isnull=True).update(expires_at=now)
        from cwic.models import ClassDelegateR351
        ClassDelegateR351.objects.filter(grant__in=q,revoked_at__isnull=True).update(revoked_at=now)
        q.update(active=False);RepresentativeGrant.objects.filter(user=user,unit=unit,level=level).update(active=False);gid=None
    return svc.append('representative_r176',key,{**args,'grant_id':gid,'reason':reason},actor)

def institution_snapshot(args):
    u=University.objects.get(pk=args['id']);before={'id':u.pk,'name':u.name,'code':u.code,'registry_key':u.registry_key,'metadata':u.registry_metadata}
    if args['merge_into']:
        target=University.objects.get(pk=args['merge_into']);before['merge_target']={'id':target.pk,'name':target.name,'metadata':target.registry_metadata}
    return digest(before),before

@transaction.atomic
def correct_institution(actor,args,reason):
    from cwic.institution_registry_rules_r174 import normalize
    owner(actor);svc.lock();u=University.objects.select_for_update().get(pk=args['id']);_,before=institution_snapshot(args)
    if args['merge_into']:
        from .registry_review_r177 import merge
        return merge(actor,u.pk,args['merge_into'],reason)
    if u.registry_metadata.get('merged_into_r177'):raise ValueError('Correct the active canonical institution instead')
    aliases=list(dict.fromkeys([*u.registry_metadata.get('aliases',[]),u.name,u.code,*args['aliases']]))
    keys={normalize(x) for x in (args['name'],args['abbreviation'],*aliases) if x}
    for other in University.objects.exclude(pk=u.pk).iterator(chunk_size=100):
        m=other.registry_metadata or {}
        if m.get('merged_into_r177')==u.pk:continue
        terms={normalize(x) for x in (other.name,other.code,other.registry_key or '',m.get('abbreviation',''),*m.get('aliases',[])) if x}
        if keys&terms:raise ValueError('Alias collides with another institution; review required')
    u.name=args['name'];u.registry_metadata={**u.registry_metadata,'abbreviation':args['abbreviation'],'aliases':aliases,'owner_review_source':args['source']};u.save(update_fields=['name','registry_metadata'])
    return svc.append('institution_review_r176',str(u.pk),{'before':before,'after':institution_snapshot(args)[1],'reason':reason},actor)
