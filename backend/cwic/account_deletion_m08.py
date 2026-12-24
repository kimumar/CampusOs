"""Narrow owner-reviewed account erasure; fail closed on retained/shared/unknown data.
Does not claim complete legal erasure (backup retention and unlinked audit data remain).
No provider cancellation, refund, entitlement reassignment or financial record deletion.
"""
from django.contrib.auth import get_user_model
from django.conf import settings
from django.db import transaction
from django.db.models.deletion import Collector, ProtectedError, RestrictedError
from django.utils import timezone
from .models import GovernanceRequest
from .services import record_event

# Only private records with no shared ownership or financial/legal retention role.
PRIVATE_MODELS=frozenset({'accounts.studentuser','accounts.studentprofile','accounts.emailverificationcode',
    'accounts.academicrecord','accounts.academicofflinegrantr99','accounts.academicsyncclockr98','accounts.dashboardlayoutr86','accounts.subscriptionemailpreference','cwic.trusteddevice',
    'cwic.trustedsession','cwic.trustaccountstate','cwic.notificationpreference',
    'accounts.studentuser_groups','accounts.studentuser_user_permissions',
    'cwic.devicerecovery','cwic.pushendpoint','cwic.androidrestorecredentialr109'})

@transaction.atomic
def erase_reviewed_private_account(actor,request_id,expected_user,*,ownership_verified,retention_reviewed):
    if not getattr(settings,'CW_PRIVATE_ERASURE_REVIEWED',False):raise PermissionError('Private erasure requires reviewed retention and staging acceptance')
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')
    if ownership_verified is not True or retention_reviewed is not True:raise ValueError('Ownership and retention review required')
    row=GovernanceRequest.objects.filter(pk=request_id,kind='account_deletion',status='pending').first()
    if not row or str(row.user_id)!=expected_user:raise ValueError('Pending account identity changed')
    user=get_user_model().objects.select_for_update().get(pk=row.user_id)
    row=GovernanceRequest.objects.select_for_update().filter(pk=request_id,user=user,kind='account_deletion',status='pending').first()
    if not row or user.is_staff or user.is_superuser or not user.email_verified or user.pk==actor.pk:raise ValueError('Account not eligible for this workflow')
    if user.complimentary_lifetime or any(getattr(user,f,None) is not None for f in ('paid_until','google_paid_until','sponsored_until','complimentary_until','ambassador_until')):raise ValueError('Commercial or retained rights require assisted review')
    if GovernanceRequest.objects.filter(user=user).exclude(pk=row.pk).exists() or row.appeal_of_id or row.linked_appeals.exists():raise ValueError('Related rights requests require assisted review')
    # Prevent all SET_NULL/PROTECT/CASCADE relationships outside the allowlist,
    # including records which Collector would otherwise silently unlink.
    for rel in user._meta.related_objects:
        field=rel.field
        if rel.related_model is GovernanceRequest and field.name=='user':continue
        if rel.related_model._meta.label_lower not in PRIVATE_MODELS and rel.related_model._base_manager.filter(**{field.attname:user.pk}).exists():raise ValueError('Retained or shared records require assisted review')
    # Inspect hidden reverse relations too (including auto-created through tables).
    # Only the exact pending governance request may be removed as part of erasure.
    from .retention_inventory_m08 import inventory
    review=inventory(user)
    if review['direct_file_references']:raise ValueError('Stored file references require reviewed media lifecycle before erasure')
    for related in review['relations']:
        if related['model']=='cwic.governancerequest' and related['field']=='user' and related['count']==1:continue
        if related['classification']!='private_candidate':raise ValueError('Unreviewed retained or shared records require assisted review')
    # The request itself PROTECTs the user. Removing it inside this same atomic
    # transaction cannot lose the request if any subsequent step fails.
    row.delete()
    collector=Collector(using=user._state.db)
    try:collector.collect([user])
    except (ProtectedError,RestrictedError) as exc:raise ValueError('Protected data requires assisted review') from exc
    labels={m._meta.label_lower for m in collector.data}|{q.model._meta.label_lower for q in collector.fast_deletes if q.exists()}
    labels|={field.model._meta.label_lower for (field,_),batches in collector.field_updates.items() if any(batch.exists() if hasattr(batch,'exists') else bool(batch) for batch in batches)}
    if not labels<=PRIVATE_MODELS:raise ValueError('Unreviewed related records require assisted review')
    account_uuid=str(user.pk)
    deleted,_=collector.delete()
    record_event(key=f'governance:private-erasure:{request_id}',kind='governance.account.private_erased',payload={'request_id':request_id,'account_uuid':account_uuid,'records_removed':deleted,'scope':'allowlisted relational records; separate backup and audit retention review required'})
    return deleted


def restrict_locked_account(user):
    """Revoke local access on a locked account; preserve all retained records.

    Used by both reviewed deletion and offline restore replay. The caller must
    hold the row lock inside a transaction. External OAuth grants are not revoked
    by this operation; no payment or shared record is mutated.
    """
    if not transaction.get_connection(using=user._state.db).in_atomic_block:
        raise ValueError('Account restriction requires an atomic row lock')
    if user.is_staff or user.is_superuser:
        raise ValueError('Privileged account cannot be restricted by deletion replay')
    from .models import TrustedDevice, TrustedSession, PushEndpoint, DeviceRecovery
    from .account_trust055e import bump_entitlement
    changed = user.is_active or user.has_usable_password()
    if changed:
        user.is_active=False
        user.set_unusable_password()
        user.save(update_fields=['is_active','password'])
    now=timezone.now()
    sessions=TrustedSession.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=now)
    devices=TrustedDevice.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=now)
    push=PushEndpoint.objects.filter(session__user=user,active=True).update(active=False)
    recovery,_=DeviceRecovery.objects.filter(user=user).delete()
    from .restore_r109 import revoke_restore
    revoke_restore(user)
    if (changed or sessions or devices or push or recovery) and not (changed and getattr(settings,'CW_TRUST_ENABLED',False)):
        bump_entitlement(user)
    return bool(changed or sessions or devices or push or recovery)


@transaction.atomic
def restrict_pending_deletion(actor,request_id,expected_user,*,ownership_verified):
    """Disable access immediately after reviewed ownership, preserve retained rights.
    Not an erasure, refund or cancellation; the deletion request stays pending.
    """
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')
    if ownership_verified is not True:raise ValueError('Ownership review required')
    row=GovernanceRequest.objects.filter(pk=request_id,kind='account_deletion',status='pending').first()
    if not row or str(row.user_id)!=expected_user:raise ValueError('Pending account identity changed')
    user=get_user_model().objects.select_for_update().get(pk=row.user_id)
    row=GovernanceRequest.objects.select_for_update().filter(pk=request_id,user=user,kind='account_deletion',status='pending').first()
    if not row or user.is_staff or user.is_superuser or not user.email_verified or user.pk==actor.pk:raise ValueError('Account not eligible')
    from .models import DomainEvent
    key=f'governance:deletion-restricted:{request_id}'
    restrict_locked_account(user)
    if not DomainEvent.objects.filter(key=key).exists():
        record_event(key=key,kind='governance.account.deletion_restricted',payload={'request_id':request_id,'account_uuid':str(user.pk),'scope':'access revoked; pending retention/provider review; no financial deletion'})
    return True
