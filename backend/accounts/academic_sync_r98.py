"""Account-serialized delta synchronization for explicitly selected metadata.
Original documents, note bodies and private recall remain outside this protocol.
"""
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import F,Max,Count,Q
from django.db.models.functions import Greatest
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from .models import AcademicRecord,AcademicSyncClockR98,StudentUser
from .academic_sync_rules_r98 import KINDS,LEGACY_KINDS,metadata,validate_batch,decision,payload_digest,MAX_ROWS,MAX_BYTES,timestamp,cursor_witness,witness_matches,validate_witnesses
from .recovery_rules056 import legacy_record,page_rows
from .cloud_views import _private

SALT='cw.academic-metadata.delta.r98'

def lock_clock(owner):
    if transaction.get_autocommit():raise RuntimeError('Academic clock requires a transaction')
    # Caller already locked and revalidated the owner. Real UPDATE serializes SQLite.
    maximum=AcademicRecord.objects.filter(user=owner).aggregate(n=Max('server_revision'))['n'] or 0
    row,_=AcademicSyncClockR98.objects.get_or_create(user=owner,defaults={'revision':maximum})
    # A restored clock may be older than its rows. Never issue a duplicate revision.
    AcademicSyncClockR98.objects.filter(pk=row.pk).update(revision=Greatest(F('revision'),maximum)+1)
    row.refresh_from_db(fields=['revision']);return row

def next_revision(clock):
    clock.revision+=1
    clock.save(update_fields=['revision']);return clock.revision

def snapshot(row):
    # Old payloads can contain additional private fields. Only approved metadata
    # fields are ever returned by the new endpoint. Invalid rows need review.
    from .academic_sync_rules_r98 import FIELDS
    try:
        raw=legacy_record(row.kind,row.record_id,row.payload,row.is_deleted,row.modified_at)
        payload={k:v for k,v in raw['payload'].items() if k in FIELDS[row.kind]}
        payload=metadata(row.kind,row.record_id,payload,raw['deleted'])
    except (ValueError,TypeError,OverflowError,KeyError):
        return {'kind':row.kind,'id':row.record_id,'revision':row.server_revision,'review_required':True}
    return {'kind':row.kind,'id':row.record_id,'revision':row.server_revision,'deleted':raw['deleted'],'payload':payload,'digest':payload_digest(payload)}

def cursor(owner,after,upper,version=1,witness=None):
    if version==3:return signing.dumps([str(owner.pk),after,upper,witness],salt=SALT+'.v3',compress=True)
    return signing.dumps([str(owner.pk),after,upper],salt=SALT if version==1 else SALT+'.v2')

def parse_cursor(owner,value,maximum,version=1):
    if value is None:return 0,maximum,None
    if version==3:
        if not isinstance(value,str) or len(value)>4096:raise ValueError('Invalid sync cursor')
        try:uid,after,upper,witness=signing.loads(value,salt=SALT+'.v3')
        except (signing.BadSignature,TypeError,ValueError):raise ValueError('Invalid sync cursor') from None
        if uid!=str(owner.pk) or type(after) is not int or type(upper) is not int or not 0<=after<=upper<=maximum:raise ValueError('Cursor mismatch; review and restart sync')
        if after and witness is None:raise ValueError('Missing revision witness')
        return after,maximum if after==upper else upper,witness
    if not isinstance(value,str) or len(value)>1024:raise ValueError('Invalid sync cursor')
    try:uid,after,upper=signing.loads(value,salt=SALT if version==1 else SALT+'.v2')
    except (signing.BadSignature,TypeError,ValueError):raise ValueError('Invalid sync cursor') from None
    if uid!=str(owner.pk) or type(after) is not int or type(upper) is not int or not 0<=after<=upper<=maximum:raise ValueError('Cursor mismatch; review and restart sync')
    return after,maximum if after==upper else upper,None

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def metadata_sync(request):
    return metadata_sync_service(request)

def metadata_sync_service(request):
    """Shared validated service; callers must authenticate and enforce CSRF where applicable."""
    from .remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(request.user,'account',rights=True) is None:return _private({'detail':'Verified account required'},403)
    if not hasattr(request.data,'get') or request.data.get('consent') is not True:
        return _private({'detail':'Explicit metadata sync confirmation required'},400)
    version=request.data.get('metadata_version',1)
    if type(version) is not int or version not in (1,2,3):return _private({'detail':'Unsupported metadata version'},400)
    kinds=LEGACY_KINDS if version==1 else KINDS
    action=request.data.get('action')
    if action not in ('pull','push','verify') or (action=='verify' and version!=3):return _private({'detail':'Invalid sync action'},400)
    if action=='push' and getattr(settings,'CW_MANUAL_BACKUP_ONLY',False):
        return _private({'detail':'This installation permits manual backup only'},409)
    try:changes=validate_batch(request.data.get('changes'),timezone.now(),kinds) if action=='push' else []
    except (ValueError,TypeError,OverflowError):return _private({'detail':'Invalid metadata changes'},400)
    try:witnesses=validate_witnesses(request.data.get('witnesses')) if action=='verify' else []
    except ValueError:return _private({'detail':'Invalid revision witnesses'},400)
    with transaction.atomic():
        owner=StudentUser.objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True).first()
        if owner is None:return _private({'detail':'Verified account required'},403)
        q=AcademicRecord.objects.filter(user=owner,kind__in=kinds)
        if action=='verify':
            identities=Q()
            for kind,rid,*_ in witnesses:identities |= Q(kind=kind,record_id=rid)
            existing={(r.kind,r.record_id):snapshot(r) for r in q.filter(identities)}
            if not all(witness_matches(w,existing.get(tuple(w[:2]))) for w in witnesses):
                return _private({'detail':'Account history changed; assisted review required','resync_required':True},409)
            if fresh_content_state(owner,'account',rights=True) is None:
                transaction.set_rollback(True);return _private({'detail':'Verified account required'},403)
            return _private({'version':3,'verified':len(witnesses)})
        if action=='pull':
            maximum=q.aggregate(n=Max('server_revision'))['n'] or 0
            try:after,upper,witness=parse_cursor(owner,request.data.get('cursor'),maximum,version)
            except ValueError as exc:return _private({'detail':str(exc),'resync_required':True},409)
            if witness is not None:
                if not isinstance(witness,list) or len(witness)!=5 or not isinstance(witness[0],str) or not isinstance(witness[1],str):
                    return _private({'detail':'Invalid revision witness','resync_required':True},409)
                anchor=q.filter(kind=witness[0],record_id=witness[1]).first()
                if not witness_matches(witness,snapshot(anchor) if anchor else None):
                    return _private({'detail':'Account history changed; review and restart sync','resync_required':True},409)
            # Refuse damaged revision history instead of skipping equal revisions
            # at a page boundary. No automatic rewrite of historical evidence.
            if q.filter(server_revision=0).exists() or q.filter(server_revision__gt=after,server_revision__lte=upper).values('server_revision').annotate(n=Count('pk')).filter(n__gt=1).exists():
                return _private({'detail':'Conflicting metadata revision history requires review','resync_required':True},409)
            try:rows,last=page_rows(((row.server_revision,snapshot(row)) for row in q.filter(server_revision__gt=after,server_revision__lte=upper).order_by('server_revision')[:MAX_ROWS+1]),max_bytes=MAX_BYTES,max_rows=MAX_ROWS)
            except ValueError:return _private({'detail':'Oversized metadata requires review'},413)
            if version==3 and rows:
                try:witness=cursor_witness(rows[-1])
                except ValueError:return _private({'detail':'Metadata history requires assisted review','resync_required':True},409)
            if fresh_content_state(owner,'account',rights=True) is None:
                transaction.set_rollback(True);return _private({'detail':'Verified account required'},403)
            return _private({'version':version,'records':rows,'cursor':cursor(owner,last if last is not None else upper,upper,version,witness),'more':last is not None})
        clock=lock_clock(owner) if changes else None
        results=[]
        # Unique identities validated before entering the transaction; lock only
        # matching rows in one bounded query. The account clock serializes writes.
        identities=Q()
        for kind,rid,*_ in changes:identities |= Q(kind=kind,record_id=rid)
        existing={(r.kind,r.record_id):r for r in q.filter(identities).select_for_update()} if changes else {}
        for kind,rid,expected,expected_digest,deleted,payload in changes:
            row=existing.get((kind,rid))
            current=snapshot(row) if row else None
            if current and current.get('review_required'):
                results.append({**current,'state':'conflict'});continue
            state=decision(row.server_revision if row else 0,current['deleted'] if current else False,current['payload'] if current else None,expected,expected_digest,deleted,payload)
            if state=='conflict':results.append({**(current or {'kind':kind,'id':rid,'revision':0}),'state':'conflict'});continue
            if state=='write':
                revision=next_revision(clock)
                if row is None:row=q.create(kind=kind,record_id=rid,payload=payload,modified_at=timestamp(payload['updated_at']),is_deleted=deleted,server_revision=revision,sync_managed=True,user=owner)
                else:
                    row.payload=payload;row.modified_at=timestamp(payload['updated_at']);row.is_deleted=deleted;row.server_revision=revision;row.sync_managed=True
                    row.save(update_fields=['payload','modified_at','is_deleted','server_revision','sync_managed'])
            elif row is not None and not row.sync_managed:
                # Accept identical first push, but fence future legacy writers.
                row.sync_managed=True;row.save(update_fields=['sync_managed'])
            results.append({**snapshot(row),'state':'accepted'})
        if fresh_content_state(owner,'account',rights=True) is None:
            transaction.set_rollback(True);return _private({'detail':'Verified account required'},403)
        return _private({'version':version,'results':results})
