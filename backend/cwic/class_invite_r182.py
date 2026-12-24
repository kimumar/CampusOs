"""Bounded direct class membership, independent from verified academic records."""
from datetime import timedelta
from secrets import token_urlsafe
from hashlib import sha256
from django.db import transaction
from django.utils import timezone
from .class_rules_r182 import token_digest,join_allowed,MAX_USES,MAX_DAYS,issue_review,verify_review
from .models import ClassInviteR182,ClassMembershipR182,AcademicMembership,AcademicUnit,PublishingGrant,DomainEvent
from .rep_authority_r178 import authorized_ids


def actor(user,lock=False,write=False):
    from accounts.remote_enforcement_m11_r36 import permits_feature_content
    from accounts.remote_m11_r12 import current
    q=user.__class__.objects
    if lock:q=q.select_for_update()
    fresh=q.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not fresh or not permits_feature_content(fresh,'connect'):raise PermissionError('Class access unavailable')
    if write and not current()[1]['community_writes_enabled']:raise PermissionError('Community changes paused')
    return fresh


def eligible(inv,now):
    if inv.revoked_at or inv.expires_at<=now or inv.grant.unit_id!=inv.unit_id or inv.grant.level!=inv.level or inv.grant_id not in authorized_ids(inv.unit_id,inv.level,"invitations"):raise PermissionError('Invitation unavailable')
    from .models import FeatureSwitch
    if FeatureSwitch.objects.filter(university_id=inv.unit.university_id,feature='connect',enabled=False).exists():raise PermissionError('Class access unavailable')
    return inv


def description(inv):
    return {'institution':inv.unit.university.name,'department':inv.unit.department.name,'level':inv.level,'expires_at':inv.expires_at.isoformat(),'requires_confirmation':True}


@transaction.atomic
def issue(user,grant_id):
    if type(grant_id) is not int or not 0<grant_id<2**63:raise ValueError('Invalid publishing grant')
    u=actor(user,True,True);now=timezone.now()
    g=PublishingGrant.objects.filter(pk=grant_id,user=u,kind='class').first()
    if not g or not g.unit_id:raise PermissionError('Publishing grant unavailable')
    AcademicUnit.objects.select_for_update().get(pk=g.unit_id)
    g=PublishingGrant.objects.filter(pk=g.pk,user=u).first()
    if not g or g.pk not in authorized_ids(g.unit_id,g.level,"invitations"):raise PermissionError('Publishing grant unavailable')
    from .academic_scope052 import institution_connect_enabled,grants
    m=AcademicMembership.objects.filter(user=u,verified=True).select_related('unit').first()
    if not m or not institution_connect_enabled(g.university_id) or not grants(u,m,permission="invitations").filter(pk=g.pk).exists():raise PermissionError('Publishing grant unavailable')
    if ClassInviteR182.objects.filter(grant=g,created_at__gte=now-timedelta(days=1)).count()>=5:raise ValueError('Daily invitation creation limit reached')
    token=token_urlsafe(32)
    inv=ClassInviteR182.objects.create(token_sha256=token_digest(token),grant=g,unit_id=g.unit_id,level=g.level,expires_at=min(g.expires_at,now+timedelta(days=MAX_DAYS)))
    eligible(inv,timezone.now());actor(u,write=True)
    return {**description(inv),'id':inv.pk,'token':token}


def find(token):
    inv=ClassInviteR182.objects.select_related('unit__university','unit__department','grant').filter(token_sha256=token_digest(token)).first()
    if not inv:raise PermissionError('Invitation unavailable')
    return inv


def review_revision(user,inv,old):
    return {'account':str(user.pk),'epoch':str(user.browser_security_epoch),
            'invitation':inv.pk,'token_digest':inv.token_sha256,'grant':inv.grant_id,
            'grant_expiry':inv.grant.expires_at.isoformat(),'unit':inv.unit_id,
            'institution_id':inv.unit.university_id,'department_id':inv.unit.department_id,
            'description':description(inv),
            'membership':[old.pk,old.unit_id,old.level,old.joined_at.isoformat()] if old else None}


def preview(user,token):
    from django.conf import settings
    u=actor(user);now=timezone.now();inv=eligible(find(token),now)
    old=ClassMembershipR182.objects.filter(user=u).first()
    if inv.uses>=MAX_USES and not (old and (old.unit_id,old.level)==(inv.unit_id,inv.level)):raise PermissionError('Invitation unavailable')
    payload={**description(inv),'review':issue_review(settings.SECRET_KEY,review_revision(u,inv,old),int(now.timestamp()))}
    actor(u);eligible(inv,timezone.now())
    return payload


@transaction.atomic
def join(user,token,confirmed,review=None):
    from django.conf import settings
    u=actor(user,True,True);inv=find(token)
    AcademicUnit.objects.select_for_update().get(pk=inv.unit_id)
    inv=ClassInviteR182.objects.select_for_update().get(pk=inv.pk)
    now=timezone.now();eligible(inv,now)
    old=ClassMembershipR182.objects.filter(user=u).first()
    verify_review(settings.SECRET_KEY,review_revision(u,inv,old),int(now.timestamp()),review)
    target=(inv.unit_id,inv.level)
    if join_allowed((old.unit_id,old.level) if old else None,target,confirmed):
        if inv.uses>=MAX_USES:raise PermissionError('Invitation unavailable')
        # Record successful first-use atomically; a used review cannot rejoin after leaving.
        _, created = DomainEvent.objects.get_or_create(key='class.review.r185:'+sha256(review.encode('ascii')).hexdigest(),defaults={'kind':'class.review.consumed','payload':{}})
        if not created:raise ValueError('Invitation review already used; review again')
        ClassMembershipR182.objects.create(user=u,unit_id=inv.unit_id,level=inv.level)
        inv.uses+=1;inv.save(update_fields=['uses'])
    eligible(inv,timezone.now());actor(u,write=True)
    return {**description(inv),'joined':True}


@transaction.atomic
def leave(user):
    u=actor(user,True)
    ClassMembershipR182.objects.filter(user=u).delete()
    return {'left':True}


@transaction.atomic
def revoke(user,pk):
    if type(pk) is not int or not 0<pk<2**63:raise ValueError('Invalid invitation')
    u=actor(user,True);inv=ClassInviteR182.objects.filter(pk=pk,grant__user=u).first()
    if not inv:raise PermissionError('Invitation unavailable')
    AcademicUnit.objects.select_for_update().get(pk=inv.unit_id)
    inv=ClassInviteR182.objects.select_for_update().get(pk=pk)
    if inv.revoked_at is None:inv.revoked_at=timezone.now();inv.save(update_fields=['revoked_at'])
    return {'revoked':True}


def current(user):
    u=actor(user)
    m=ClassMembershipR182.objects.filter(user=u).select_related('unit__university','unit__department').first()
    verified=False
    if m is None:
        m=AcademicMembership.objects.filter(user=u,verified=True).exclude(level='').select_related('unit__university','unit__department').first();verified=bool(m)
    from .academic_scope052 import institution_connect_enabled
    if m is not None and not institution_connect_enabled(m.unit.university_id):
        # Keep the owning user's ability to leave even if campus content is paused.
        return {'group':None,'explicit_membership':not verified,'audience_unavailable':True}
    payload={'group':{'institution':m.unit.university.name,'department':m.unit.department.name,'level':m.level,'verified_academic_membership':verified} if m else None,'explicit_membership':bool(m and not verified)}
    actor(u)
    return payload
