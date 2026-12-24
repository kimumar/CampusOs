"""Explicit class publishing authority. Historical grants remain readable but cannot publish without review."""
from django.utils import timezone
from .models import PublishingGrant,AcademicMembership

def owner_reviewed_roles(unit_id,level,now=None):
    from accounts.campaigns_r64 import latest
    now=now or timezone.now()
    rows=PublishingGrant.objects.filter(unit_id=unit_id,kind='class',level=level,active=True,expires_at__gt=now,faculty='',course__isnull=True,university_id__isnull=False).select_related('unit').order_by('pk')
    result=[]
    for g in rows.iterator(chunk_size=100):
        if g.university_id!=g.unit.university_id:continue
        e=latest('representative_r176',f'{unit_id}:{level}:{g.user_id}')
        if not e or e.payload.get('operation')!='authorize' or e.payload.get('grant_id')!=g.pk or e.payload.get('role') not in ('principal','delegate'):continue
        if not AcademicMembership.objects.filter(user_id=g.user_id,unit_id=unit_id,level=level,verified=True,user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False).exists():continue
        result.append((g.pk,g.user_id,e.payload['role']))
        if len(result)>3:break
    return result

def reviewed_roles(unit_id,level,now=None):
    from .class_delegate_r351 import live_slots
    return owner_reviewed_roles(unit_id,level,now)+[(s.grant_id,s.grant.user_id,'delegate') for s in live_slots(unit_id,level,now) if s.accepted_at]

def authorized_ids(unit_id,level,permission=None):
    from .class_delegate_r351 import live_slots
    from .class_delegate_rules_r351 import available_roles
    rows=owner_reviewed_roles(unit_id,level)
    slots=[(s.grant_id,s.grant.user_id,'delegate',frozenset(p for p in ('announcements','invitations') if getattr(s,p))) for s in live_slots(unit_id,level) if s.accepted_at]
    return available_roles(rows,slots,permission=permission)
