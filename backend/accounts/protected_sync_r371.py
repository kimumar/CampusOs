"""Consent-gated metadata handshake for React protected storage.

The queue carries identities and revisions only. Private payloads never enter
this endpoint. Conflicts stay reviewable and are never applied automatically.
"""
import json
import re
from django.db import transaction
from django.http import JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST
from .models import StudentUser
from .protected_sync_models_r371 import ProtectedDeviceSyncR371
from .student_web_r133 import student_route, _form_marker, _headers
from .academic_workspace_rules_r141 import parse_object

OP = re.compile(r'^[A-Za-z0-9:._-]{1,240}$')
RID = re.compile(r'^[A-Za-z0-9:._-]{1,240}$')


def _private(data, status=200):
    response = JsonResponse(data, status=status)
    response['Cache-Control'] = 'private, no-store'
    return _headers(response)


def _namespace(user):
    return json.dumps(['campus-walk', str(user.pk), str(user.browser_security_epoch)], separators=(',', ':'))


@student_route
@csrf_protect
@require_POST
def protected_sync(request):
    if not request.headers.get('X-CW-Access-Witness') or not constant_time_compare(
            request.headers.get('X-CW-Account-Marker', ''), _form_marker(request)):
        return _private({'detail': 'Account or access changed.'}, 403)
    if request.content_type != 'application/json' or len(request.body) > 20000:
        return _private({'detail': 'Invalid metadata sync request.'}, 400)
    try:
        data = parse_object(request.body.decode('utf-8'))
    except (ValueError, TypeError, UnicodeDecodeError):
        return _private({'detail': 'Invalid metadata sync request.'}, 400)
    if set(data) != {'consent', 'namespace', 'operations'}:
        return _private({'detail': 'Invalid metadata sync request.'}, 400)
    if data.get('consent') is not True:
        return _private({'detail': 'Explicit metadata sync confirmation required'}, 400)
    if data.get('namespace') != _namespace(request.user):
        return _private({'detail': 'Backup belongs to another account or is unsupported'}, 403)
    operations = data.get('operations')
    if not isinstance(operations, list) or not 1 <= len(operations) <= 40:
        return _private({'detail': 'Invalid metadata changes'}, 400)
    allowed = {'operationId', 'recordId', 'action', 'revision'}
    cleaned = []
    seen = set()
    for item in operations:
        if not isinstance(item, dict) or set(item) != allowed:
            return _private({'detail': 'Invalid metadata changes'}, 400)
        op, rid, action, revision = item['operationId'], item['recordId'], item['action'], item['revision']
        if not isinstance(op, str) or not OP.fullmatch(op) or not isinstance(rid, str) or not RID.fullmatch(rid):
            return _private({'detail': 'Invalid metadata changes'}, 400)
        if action not in ('upsert', 'delete') or type(revision) is not int or not 1 <= revision < 2**63:
            return _private({'detail': 'Invalid metadata changes'}, 400)
        if op in seen:
            return _private({'detail': 'Invalid metadata changes'}, 400)
        seen.add(op)
        cleaned.append((op, rid, action, revision))
    accepted, conflicts = [], []
    with transaction.atomic():
        owner = StudentUser.objects.select_for_update().filter(pk=request.user.pk, is_active=True, email_verified=True).first()
        if owner is None or owner.is_staff or owner.is_superuser or _namespace(owner) != data['namespace']:
            return _private({'detail': 'Verified account required'}, 403)
        for op, rid, action, revision in cleaned:
            prior = ProtectedDeviceSyncR371.objects.select_for_update().filter(user=owner, operation_id=op).first()
            if prior:
                if prior.state == 'accepted' and prior.record_id == rid and prior.action == action and prior.revision == revision:
                    accepted.append(op)
                else:
                    conflicts.append(op)
                continue
            current = ProtectedDeviceSyncR371.objects.select_for_update().filter(user=owner, record_id=rid, state='accepted').order_by('-revision', '-id').first()
            if current and (revision < current.revision or (revision == current.revision and (current.action != action or current.operation_id != op)) or (current.action == 'delete' and action != 'delete')):
                conflicts.append(op)
                ProtectedDeviceSyncR371.objects.create(user=owner, operation_id=op, record_id=rid, action=action, revision=revision, state='conflict')
                continue
            ProtectedDeviceSyncR371.objects.create(user=owner, operation_id=op, record_id=rid, action=action, revision=revision, state='accepted')
            accepted.append(op)
    return _private({'accepted': accepted, 'conflicts': conflicts})
