from django.conf import settings
from datetime import datetime
from django.db import transaction
from django.core import signing
from django.db.models import Max
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import AcademicRecord,StudentUser
from .remote_enforcement_m11_r36 import fresh_content_state
from .recovery_rules056 import legacy_record,legacy_conflict_free,page_rows,MAX_PAGE_ROWS,contains_file_payload as _contains_file_payload


def _private(data, status=200):
    response=Response(data,status=status)
    response['Cache-Control']='private, no-store'
    return response


def _recovery_page(request):
    from .recovery_rules056 import page_rows, MAX_PAGE_ROWS
    data=request.data
    # Separate opt-in download contract; never permit writes in a recovery request.
    if data.get('records') != [] or type(data.get('recovery_version')) is not int or data.get('recovery_version') != 1:
        return _private({'detail':'Read-only recovery requires an empty record list.'},400)
    token=data.get('cursor')
    q=AcademicRecord.objects.filter(user=request.user).exclude(kind__in=("task", "brain_state"))
    salt='cw056.legacy-recovery.v1'
    if token is None:
        after=0; upper=q.aggregate(n=Max('pk'))['n'] or 0
    else:
        try:
            if not isinstance(token,str) or len(token)>1024:raise ValueError()
            owner,after,upper=signing.loads(token,salt=salt,max_age=3600)
            if owner!=str(request.user.pk) or type(after) is not int or type(upper) is not int or not 0<=after<=upper<2**63:raise ValueError()
        except (signing.BadSignature,ValueError,TypeError):
            return _private({'detail':'Recovery cursor invalid or expired; restart recovery.'},400)
    def candidates():
        for row in q.filter(pk__gt=after,pk__lte=upper).order_by('pk')[:MAX_PAGE_ROWS+1].iterator(chunk_size=1):
            yield row.pk,legacy_record(row.kind,row.record_id,row.payload,row.is_deleted,row.modified_at)
    try:rows,next_pk=page_rows(candidates())
    except ValueError as exc:return _private({'detail':str(exc)},413)
    if any(_contains_file_payload(row['payload']) for row in rows):
        return _private({'detail':'Legacy file data requires assisted recovery; no original file is downloaded.'},413)
    cursor=signing.dumps([str(request.user.pk),next_pk,upper],salt=salt) if next_pk is not None else None
    if fresh_content_state(request.user, 'account', rights=True) is None:return _private({'detail':'Verified account required.'},403)
    return _private({'recovery_version':1,'records':rows,'next_cursor':cursor})


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def academic_records(request):
    # Existing account-owned records remain accessible to verified Free users.
    # Manual-backup-only, payload and ownership checks remain unchanged.
    from cwic.access056 import allowed
    if fresh_content_state(request.user, 'account', rights=True) is None:
        return Response({"detail": "Verified account required."}, status=403)
    if request.method == "POST":
        if not hasattr(request.data,"get"):
            return _private({"detail":"Invalid record request."},400)
        if "recovery_version" in request.data:
            return _recovery_page(request)
        records = request.data.get("records")
        if not isinstance(records, list) or len(records) > 100:
            return Response({"detail": "Supply up to 100 records."}, status=400)
        if records and getattr(settings,"CW_MANUAL_BACKUP_ONLY",False):
            return Response({"detail":"Automatic academic upload is disabled; update Campus Walk and use manual backup."},status=409)
        validated = []
        seen=set()
        for item in records:
            if not isinstance(item, dict):
                return Response({"detail": "Invalid record."}, status=400)
            kind = item.get("kind")
            rid = item.get("id")
            payload = item.get("payload")
            # Text-only notes and resumable recall sessions are account-owned,
            # bounded JSON records. Original images and PDFs never sync here.
            max_payload = 65000 if kind in ("lesson_note", "recall_session") else 16000
            if kind not in ("course", "lecture", "lesson_note", "recall_session") or not isinstance(rid, str) or not 1 <= len(rid) <= 100 or not isinstance(payload, dict) or len(str(payload)) > max_payload:
                return Response({"detail": "Invalid academic record."}, status=400)
            if _contains_file_payload(payload):
                return Response({"detail": "Original documents and images stay on your device."}, status=400)
            if payload.get("id") != rid:
                return Response({"detail": "Record ID mismatch."}, status=400)
            timestamp = parse_datetime(str(payload.get("updated_at", "")))
            if timestamp is None or timezone.is_naive(timestamp):
                return Response({"detail": "Invalid record timestamp."}, status=400)
            if timestamp > timezone.now() + __import__("datetime").timedelta(minutes=5):
                return Response({"detail": "Future record timestamp."}, status=400)
            if (kind,rid) in seen:
                return _private({"detail":"Duplicate academic record identity."},400)
            seen.add((kind,rid))
            validated.append((kind, rid, payload, timestamp))
        with transaction.atomic():
            owner=StudentUser.objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True).first()
            if owner is None:return _private({"detail":"Verified account required."},403)
            from .academic_sync_r98 import lock_clock,next_revision
            # Serialize even on SQLite before examining identities; a legacy
            # client has no expected revision and cannot authorize replacement.
            clock=lock_clock(owner) if validated else None
            pending=[]
            for kind,rid,payload,timestamp in validated:
                deleted=payload.get("is_deleted") is True or payload.get("deleted") is True
                obj=AcademicRecord.objects.select_for_update().filter(user=owner,kind=kind,record_id=rid).first()
                if obj is None:
                    pending.append((kind,rid,payload,timestamp,deleted));continue
                if not legacy_conflict_free(obj.is_deleted,obj.payload,deleted,payload):
                    # No records from this batch are created before all pass.
                    return _private({'detail':'Academic record differs; update Campus Walk and review recovery. No records were changed.','conflict':True,'kind':kind,'id':rid},409)
            for kind,rid,payload,timestamp,deleted in pending:
                AcademicRecord.objects.create(user=owner,kind=kind,record_id=rid,payload=payload,modified_at=timestamp,is_deleted=deleted,server_revision=next_revision(clock))
    # Legacy full-snapshot reads have an explicit byte/row ceiling. Clients with
    # larger histories must use the signed, bounded recovery protocol.
    q=AcademicRecord.objects.filter(user=request.user).exclude(kind__in=('task','brain_state')).order_by('pk')
    try:
        result,next_pk=page_rows((r.pk,legacy_record(r.kind,r.record_id,r.payload,r.is_deleted,r.modified_at)) for r in q[:MAX_PAGE_ROWS+1].iterator(chunk_size=1))
    except ValueError:return _private({"detail":"Legacy record requires assisted recovery."},413)
    if next_pk is not None:return _private({"detail":"Use paginated recovery for this history."},409)
    if any(_contains_file_payload(row['payload']) for row in result):return _private({"detail":"Legacy file data requires assisted recovery."},413)
    if fresh_content_state(request.user, 'account', rights=True) is None:return _private({'detail':'Verified account required.'},403)
    return _private({"records": result})
