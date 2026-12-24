"""Account-locked, explicit, selected Academic Brain snapshot synchronization."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from cwic.access056 import allowed
from .models import AcademicRecord, StudentUser
from .academic_sync_r98 import lock_clock, next_revision
from .brain_sync_rules_r105 import SLOTS, validate, digest, decision, integer, MAX_REVISION, snapshot_parts, deletion_preserving_snapshot, validate_deletion_witnesses
from .cloud_views import _private
from .remote_enforcement_m11_r36 import fresh_content_state

KIND = 'brain_state'


def projection(row, slot, now):
    if row is None:
        return {'slot':slot,'revision':0,'digest':None,'value':None}
    if not row.sync_managed or row.is_deleted or row.server_revision <= 0:
        raise ValueError('Brain history requires review')
    value,witnesses=snapshot_parts(slot,row.payload,now)
    return {'slot':slot,'revision':row.server_revision,'digest':digest(row.payload),'value':value,**({'deletion_witnesses':witnesses} if witnesses else {})}


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def brain_sync(request):
    return brain_sync_service(request.user,request.data)


def brain_sync_service(user,p,authorize=None):
    if not isinstance(p,dict) or p.get('consent') is not True or p.get('slot') not in SLOTS:
        return _private({'detail':'Select a Brain metadata category and confirm consent.'},400)
    action=p.get('action'); slot=p['slot']
    if action not in ('pull','push'):
        return _private({'detail':'Invalid action'},400)
    if action=='push' and getattr(settings,'CW_MANUAL_BACKUP_ONLY',False):
        return _private({'detail':'This installation permits manual backup only'},409)
    now=timezone.now()
    try:
        if action=='push':
            value=validate(slot,p.get('value'),now)
            supplied=validate_deletion_witnesses(slot,p.get('deletion_witnesses',[]))
            expected=integer(p.get('expected_revision'),0,MAX_REVISION)
            base=p.get('expected_digest')
            if (expected==0 and base is not None) or (expected>0 and (not isinstance(base,str) or len(base)!=64 or any(c not in '0123456789abcdef' for c in base))):
                raise ValueError('Invalid digest')
    except (ValueError,TypeError,OverflowError):
        return _private({'detail':'Invalid Brain metadata'},400)
    with transaction.atomic():
        owner=StudentUser.objects.select_for_update().filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
        if not owner or (authorize is not None and not authorize()) or ('expected_owner' in p and p['expected_owner'] != str(owner.pk)) or not allowed(owner,'academic_coach'):
            return _private({'detail':'Academic access unavailable'},403)
        from .remote_enforcement_m11_r36 import pending_required
        if pending_required(owner,{'terms','privacy'}):
            return _private({'detail':'Current terms and privacy consent required'},403)
        # Real write serialization for SQLite and PostgreSQL, before inspecting
        # the current row. A read-only pull never changes the clock.
        clock=lock_clock(owner) if action=='push' else None
        row=AcademicRecord.objects.select_for_update().filter(user=owner,kind=KIND,record_id=slot).first()
        try:
            current=projection(row,slot,now)
        except (ValueError,TypeError,OverflowError):
            return _private({'detail':'Brain history requires assisted review'},409)
        if fresh_content_state(owner,'academic_coach') is None or (authorize is not None and not authorize()):return _private({'detail':'Academic access changed'},403)
        if action=='pull':return _private(current)
        try:
            value=deletion_preserving_snapshot(owner.pk,slot,row.payload if row else None,value,now,supplied)
        except (ValueError,TypeError,OverflowError):
            return _private({'detail':'Deleted preference or history requires assisted review'},409)
        state=decision(current['revision'],row.payload if row else None,expected,base,value)
        if state=='conflict':return _private({**current,'state':state})
        if state=='write':
            rev=next_revision(clock)
            if row is None:
                row=AcademicRecord.objects.create(user=owner,kind=KIND,record_id=slot,payload=value,modified_at=now,server_revision=rev,sync_managed=True)
            else:
                row.payload=value;row.modified_at=now;row.server_revision=rev
                row.save(update_fields=['payload','modified_at','server_revision'])
        result=projection(row,slot,now)
        if fresh_content_state(owner,'academic_coach') is None or (authorize is not None and not authorize()):
            transaction.set_rollback(True);return _private({'detail':'Academic access changed'},403)
        return _private({**result,'state':'accepted'})
