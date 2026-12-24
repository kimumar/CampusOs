"""Explicit same-origin metadata sync; no separate data store or worker."""
import json
from types import SimpleNamespace
from django.http import JsonResponse
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from django.conf import settings
from .student_web_r133 import student_route, _render, _form_marker
from .academic_sync_r98 import metadata_sync_service
from .academic_sync_rules_r98 import MAX_BYTES
from .remote_enforcement_m11_r36 import pending_required
from cwic.access056 import allowed


def _authorized(request):
    return allowed(request.user, 'account') and not pending_required(request.user, {'terms', 'privacy'})


@student_route
@require_GET
def recovery(request):
    if not _authorized(request):
        return _render(request, screen='recovery_denied')
    return _render(request, screen='recovery', recovery_owner=str(request.user.pk),
                   recovery_scope=salted_hmac('cw.browser.recovery.r138', str(request.user.pk), algorithm='sha256').hexdigest(),
                   manual_only=getattr(settings, 'CW_MANUAL_BACKUP_ONLY', False))


@student_route
@csrf_protect
@require_POST
def sync(request):
    if not _authorized(request):
        return JsonResponse({'detail': 'Account or policy access unavailable.'}, status=403)
    marker = request.headers.get('X-CW-Account', '')
    if len(marker) != 64 or not constant_time_compare(marker, _form_marker(request)):
        return JsonResponse({'detail': 'Account changed. Reload.'}, status=403)
    if request.content_type != 'application/json':
        return JsonResponse({'detail': 'JSON required.'}, status=415)
    try:
        if int(request.META.get('CONTENT_LENGTH') or 0) > MAX_BYTES + 8192 or len(request.body) > MAX_BYTES + 8192:
            return JsonResponse({'detail': 'Batch too large.'}, status=413)
        data = json.loads(request.body)
    except (ValueError, UnicodeError, RecursionError):
        return JsonResponse({'detail': 'Invalid JSON.'}, status=400)
    if (not isinstance(data, dict) or type(data.get('metadata_version')) is not int or data.get('metadata_version') != 3 or
            data.get('consent') is not True or data.get('action') not in ('pull','push','verify','status')):
        return JsonResponse({'detail': 'Explicit v3 metadata synchronization required.'}, status=400)
    allowed_keys = {'action','metadata_version','consent'} | {'pull':{'cursor'},'push':{'changes'},'verify':{'witnesses'},'status':set()}[data['action']]
    if set(data) - allowed_keys:
        return JsonResponse({'detail': 'Unexpected metadata fields.'}, status=400)
    if data['action'] == 'status':
        return JsonResponse({'version': 3, 'authorized': True})
    result = metadata_sync_service(SimpleNamespace(user=request.user, data=data))
    if not _authorized(request):return JsonResponse({'detail': 'Account or policy access changed.'},status=403)
    return JsonResponse(result.data, status=result.status_code)


@student_route
@csrf_protect
@require_POST
def private_deletion_sync(request):
    """Browser session adapter for the existing Brain deletion-only service."""
    from .brain_sync_r105 import brain_sync_service
    marker=request.headers.get('X-CW-Account-Marker','')
    if not _authorized(request) or len(marker)!=64 or not constant_time_compare(marker,_form_marker(request)):
        return JsonResponse({'detail':'Account or policy access changed.'},status=403)
    if request.content_type!='application/json':return JsonResponse({'detail':'JSON required.'},status=415)
    try:
        if int(request.META.get('CONTENT_LENGTH') or 0)>65536 or len(request.body)>65536:return JsonResponse({'detail':'Batch too large.'},status=413)
        data=json.loads(request.body)
    except (ValueError,UnicodeError,RecursionError):return JsonResponse({'detail':'Invalid JSON.'},status=400)
    if not isinstance(data,dict) or data.get('slot')!='private_deletion_r273' or data.get('consent') is not True or data.get('action') not in ('pull','push') or data.get('expected_owner')!=str(request.user.pk):
        return JsonResponse({'detail':'Explicit account deletion metadata exchange required.'},status=400)
    expected={'slot','action','consent','expected_owner'}|({'value','expected_revision','expected_digest'} if data['action']=='push' else set())
    if set(data)!=expected:return JsonResponse({'detail':'Unexpected metadata fields.'},status=400)
    from .browser_entitlement_r200 import current_student, snapshot, unchanged
    def authorized():
        try:
            user=current_student(request)
            return str(user.pk)==data['expected_owner'] and unchanged(request.cw_browser_access,snapshot(request,user)) and _authorized(request)
        except PermissionError:return False
    result=brain_sync_service(request.user,data,authorize=authorized)
    if not authorized():return JsonResponse({'detail':'Account or policy access changed.'},status=403)
    return JsonResponse(result.data,status=result.status_code)
