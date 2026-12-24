from django.db import transaction
from django.core.exceptions import ValidationError
from .models import AcademicMembership,CourseEnrollment,PublishingGrant,RepresentativeGrant,CircleInvitation,MembershipTransition
from .services import record_event

@transaction.atomic
def transition(*,actor,member_id,unit,level,verified,reason):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    if not isinstance(level,str) or not 1<=len(level.strip())<=40 or type(verified) is not bool or not isinstance(reason,str) or not 1<=len(reason.strip())<=500:raise ValidationError('Academic level and review reason required')
    from accounts.models import CampusBusinessSettings,StudentUser
    from accounts.ambassador_lifecycle_m12 import suspend_ineligible_locked
    from accounts.community_ambassador_m48a import close_changed_binding_locked
    # Match the appointment and referral-binding lock order.
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    user_id=AcademicMembership.objects.values_list('user_id',flat=True).get(pk=member_id)
    user=StudentUser.objects.select_for_update().get(pk=user_id)
    row=AcademicMembership.objects.select_for_update().get(pk=member_id,user=user)
    previous=dict(unit_id=row.unit_id,level=row.level,verified=row.verified);new=dict(unit_id=unit.pk,level=level.strip(),verified=verified)
    if previous==new:return row
    # Conservative revocation: grants and enrollments must be explicitly reverified, even for same-university progression.
    CourseEnrollment.objects.filter(member=row,active=True).update(active=False)
    PublishingGrant.objects.filter(user_id=row.user_id,active=True).update(active=False)
    RepresentativeGrant.objects.filter(user_id=row.user_id,active=True).update(active=False)
    # Pending old invitations are no longer valid; accepted memberships still require live compatible-scope checks.
    from django.utils import timezone
    CircleInvitation.objects.filter(invited_id=row.user_id,used_at__isnull=True,expires_at__gt=timezone.now()).update(expires_at=timezone.now())
    from .models import RepresentativeInvite055n
    RepresentativeInvite055n.objects.filter(grant__user_id=row.user_id,used_at__isnull=True,expires_at__gt=timezone.now()).update(expires_at=timezone.now())
    row.unit=unit;row.level=new['level'];row.verified=verified;row.save(update_fields=['unit','level','verified','updated_at'])
    suspend_ineligible_locked(user,'Official membership transition: '+reason.strip()[:200])
    close_changed_binding_locked(user,row,'Official membership transition: '+reason.strip()[:200])
    history=MembershipTransition.objects.create(membership=row,actor=actor,previous_scope=previous,new_scope=new,reason=reason.strip())
    record_event(key=f'academic.membership:{history.pk}',kind='academic.membership.changed',payload={'transition_id':history.pk})
    return row
