"""Principal-managed class appointments; no legacy token or owner/staff authority."""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from .models import AcademicUnit,AcademicMembership,PublishingGrant,ClassDelegateR351
from .class_delegate_rules_r351 import permissions,reserve
from .class_invite_r182 import actor
from .academic_scope052 import institution_connect_enabled
from .rep_authority_r178 import owner_reviewed_roles
from .services import record_event

def live_slots(unit_id,level,now=None):
    """Active or reserved exact-scope slots; historical and invalid rows cannot revive."""
    now=now or timezone.now()
    reviewed=owner_reviewed_roles(unit_id,level,now)
    principal=[r for r in reviewed if r[2]=='principal']
    if len(principal)!=1:return []
    principal_id=principal[0][0]
    q=ClassDelegateR351.objects.filter(principal_grant_id=principal_id,revoked_at__isnull=True,
        grant__unit_id=unit_id,grant__level=level,grant__expires_at__gt=now,
        grant__kind='class',grant__faculty='',grant__course__isnull=True,
        grant__user__is_active=True,grant__user__email_verified=True,grant__user__is_staff=False,grant__user__is_superuser=False,
        target_membership__unit_id=unit_id,target_membership__level=level,target_membership__verified=True)
    from django.db.models import F,Q
    return list(q.filter(grant__university_id=F('grant__unit__university_id'),
        target_membership__user_id=F('grant__user_id'),target_membership__updated_at=F('membership_revision'))
        .filter(Q(accepted_at__isnull=True,invite_expires_at__gt=now,grant__active=False)|Q(accepted_at__isnull=False,grant__active=True))
        .select_related('grant__user','grant__unit__university','grant__unit__department').order_by('pk')[:3])

def _scope(u,*,lock=False):
    m=AcademicMembership.objects.filter(user=u,verified=True).first()
    if not m or not m.level.strip() or not institution_connect_enabled(m.unit.university_id):
        raise PermissionError('Verified class membership required')
    if lock:
        AcademicUnit.objects.select_for_update().get(pk=m.unit_id)
        # account lock precedes the unit fence, consistent with invitation writes.
        if not AcademicMembership.objects.filter(pk=m.pk,verified=True,unit_id=m.unit_id,level=m.level,updated_at=m.updated_at).exists():
            raise PermissionError('Class changed')
    return m

def _principal(u,m):
    rows=owner_reviewed_roles(m.unit_id,m.level)
    from .rep_rules_r178 import eligible_grants
    if not eligible_grants(rows):raise PermissionError('Class authority unavailable')
    p=[r for r in rows if r[2]=='principal' and r[1]==u.pk]
    if len(p)!=1:raise PermissionError('Verified principal required')
    return PublishingGrant.objects.get(pk=p[0][0]),rows

def _serialize(slot):
    return {'id':slot.pk,'status':'active' if slot.accepted_at else 'pending',
        'permissions':[p for p in ('announcements','invitations') if getattr(slot,p)],
        'invite_expires_at':slot.invite_expires_at.isoformat(),'expires_at':slot.grant.expires_at.isoformat()}

def state(user):
    u=actor(user)
    m=AcademicMembership.objects.filter(user=u,verified=True).first()
    result={'principal':False,'appointments':[],'invitations':[],'permissions':[]}
    if not m or not m.level.strip() or not institution_connect_enabled(m.unit.university_id):return result
    slots=live_slots(m.unit_id,m.level)
    reviewed=owner_reviewed_roles(m.unit_id,m.level)
    from .class_delegate_rules_r351 import available_roles
    accepted=[(s.grant_id,s.grant.user_id,'delegate', frozenset(p for p in ('announcements','invitations') if getattr(s,p))) for s in slots if s.accepted_at]
    for p in ('announcements','invitations'):
        allowed=available_roles(reviewed,accepted,permission=p)
        if any(g in allowed and uid==u.pk for g,uid,*_ in reviewed+accepted):result['permissions'].append(p)
    result['principal']=any(uid==u.pk and role=='principal' for _,uid,role in reviewed)
    if result['principal']:
        result['appointments']=[_serialize(s)|{'email':s.grant.user.email} for s in slots]
    result['invitations']=[_serialize(s) for s in slots if s.grant.user_id==u.pk and not s.accepted_at]
    actor(u)
    if not AcademicMembership.objects.filter(pk=m.pk,updated_at=m.updated_at,verified=True).exists() or not institution_connect_enabled(m.unit.university_id):
        raise PermissionError('Class changed')
    return result

def _audit(slot,action,user):
    from uuid import uuid4
    record_event(key='class.delegate.r351:'+uuid4().hex,kind='class.delegate.'+action,payload={'appointment':slot.pk,'grant_id':slot.grant_id,'principal_grant_id':slot.principal_grant_id,'actor':str(user.pk)})

@transaction.atomic
def appoint(user,email,requested):
    permitted=permissions(requested)
    if type(email) is not str or not 3<=len(email.strip())<=254:raise ValueError('Invalid account address')
    u=actor(user,True,True);m=_scope(u,lock=True);p,reviewed=_principal(u,m)
    now=timezone.now()
    target=AcademicMembership.objects.filter(user__email__iexact=email.strip(),unit_id=m.unit_id,level=m.level,verified=True,
        user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False).first()
    if target is None:raise PermissionError('Eligible class account unavailable')
    current=live_slots(m.unit_id,m.level,now)
    reserve(reviewed,[(s.pk,s.grant.user_id,'delegate') for s in current],target.user_id)
    grant=PublishingGrant.objects.create(user_id=target.user_id,university_id=m.unit.university_id,unit_id=m.unit_id,kind='class',level=m.level,
        expires_at=p.expires_at,active=False)
    slot=ClassDelegateR351.objects.create(grant=grant,principal_grant=p,target_membership=target,membership_revision=target.updated_at,
        invite_expires_at=min(now+timedelta(days=7),p.expires_at),announcements='announcements' in permitted,invitations='invitations' in permitted)
    _audit(slot,'invited',u);actor(u,write=True);_principal(u,m)
    return _serialize(slot)

def _id(value):
    if type(value) is not int or not 0<value<2**63:raise ValueError('Invalid appointment')
    return value

@transaction.atomic
def respond(user,pk,accept,review_permissions):
    pk=_id(pk)
    if type(accept) is not bool:raise ValueError('Explicit appointment decision required')
    reviewed_permissions=permissions(review_permissions)
    u=actor(user,True,accept);m=_scope(u,lock=True)
    slot=next((s for s in live_slots(m.unit_id,m.level) if s.pk==pk and s.grant.user_id==u.pk),None)
    if not slot:raise PermissionError('Appointment unavailable')
    if slot.accepted_at:raise ValueError('Appointment already accepted')
    if reviewed_permissions!=frozenset(p for p in ('announcements','invitations') if getattr(slot,p)):raise ValueError('Appointment permissions changed; review again')
    if accept:
        reviewed=owner_reviewed_roles(m.unit_id,m.level)
        current=[s for s in live_slots(m.unit_id,m.level) if s.pk!=pk]
        reserve(reviewed,[(s.pk,s.grant.user_id,'delegate') for s in current],u.pk)
        slot.accepted_at=timezone.now();slot.save(update_fields=['accepted_at'])
        slot.grant.active=True;slot.grant.save(update_fields=['active'])
        actor(u,write=True)
        from .rep_authority_r178 import authorized_ids
        if slot.grant_id not in authorized_ids(m.unit_id,m.level):raise PermissionError('Class authority changed')
        _audit(slot,'accepted',u)
        return _serialize(slot)
    slot.revoked_at=timezone.now();slot.save(update_fields=['revoked_at']);_audit(slot,'declined',u)
    return {'id':slot.pk,'status':'declined'}

@transaction.atomic
def manage(user,pk,requested=None):
    pk=_id(pk)
    permitted=permissions(requested) if requested is not None else None
    u=actor(user,True,permitted is not None);m=_scope(u,lock=True);p,_=_principal(u,m)
    slot=next((s for s in live_slots(m.unit_id,m.level) if s.pk==pk and s.principal_grant_id==p.pk),None)
    if slot is None:raise PermissionError('Appointment unavailable')
    if permitted is None:
        slot.revoked_at=timezone.now();slot.grant.active=False;slot.grant.save(update_fields=['active']);slot.save(update_fields=['revoked_at'])
        _audit(slot,'revoked',u)
        return {'id':slot.pk,'status':'revoked'}
    slot.announcements='announcements' in permitted;slot.invitations='invitations' in permitted
    slot.save(update_fields=['announcements','invitations']);_audit(slot,'permissions',u)
    actor(u,write=True);_principal(u,m)
    return _serialize(slot)
