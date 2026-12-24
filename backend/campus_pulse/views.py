"""Authenticated anonymous aggregate progress: no student counts in response."""
from datetime import date, timedelta
from importlib import import_module

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from .models import DailyProgress
from .delta_rules_r95 import counts, action


def _is_subscribed(user):
    # The host project MUST explicitly configure a checked, server-authoritative
    # subscription eligibility function. Never trust a client-provided flag.
    dotted = getattr(settings, "CAMPUSOS_PULSE_SUBSCRIPTION_CHECK", "")
    if not dotted or "." not in dotted:
        return False
    module, name = dotted.rsplit(".", 1)
    return bool(getattr(import_module(module), name)(user))


def _eligible_users():
    # Host must supply a Django queryset of active subscribed user accounts.
    dotted = getattr(settings, "CAMPUSOS_PULSE_SUBSCRIBERS_QUERYSET", "")
    if not dotted or "." not in dotted:
        return None
    module, name = dotted.rsplit(".", 1)
    return getattr(import_module(module), name)()


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def upload_progress(request):
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    if not _is_subscribed(request.user) or fresh_content_state(request.user,'pulse') is None:
        return JsonResponse({"detail": "Active subscription required."}, status=403)
    today = timezone.localdate()
    if (request.method=='GET' and request.query_params.get('version')=='3') or (request.method=='POST' and hasattr(request.data,'get') and type(request.data.get('version')) is int and request.data.get('version')==3):
        from .delta_views_r96 import v3
        return v3(request,today)
    if request.method == 'GET':
        rows = DailyProgress.objects.filter(user=request.user, deleted_r96=False, study_date__gte=today-timedelta(days=35), study_date__lte=today).order_by('study_date').values('study_date','assigned','completed')
        if fresh_content_state(request.user,'pulse') is None:return JsonResponse({'detail':'Academic access changed.'},status=403)
        response = JsonResponse({'version':2, 'days':[{'date':r['study_date'].isoformat(),'assigned':r['assigned'],'completed':r['completed']} for r in rows]})
        response['Cache-Control'] = 'private, no-store'
        return response
    incoming = request.data.get("days") if hasattr(request.data, "get") else None
    version = request.data.get('version', 1) if hasattr(request.data, 'get') else None
    if type(version) is not int or version not in (1,2):
        return JsonResponse({'detail':'Unknown progress sync version.'},status=400)
    if not isinstance(incoming, list) or len(incoming) > 30:
        return JsonResponse({"detail": "Invalid progress batch."}, status=400)
    validated = []
    seen = set()
    for item in incoming:
        if not isinstance(item, dict):
            return JsonResponse({"detail": "Invalid progress item."}, status=400)
        try:
            date_value = date.fromisoformat(item["date"])
            assigned, completed = item["assigned"], item["completed"]
        except (KeyError, TypeError, ValueError):
            return JsonResponse({"detail": "Invalid progress fields."}, status=400)
        if type(assigned) is not int or type(completed) is not int or not (0 <= completed <= assigned <= 3):
            return JsonResponse({"detail": "Invalid completion counts."}, status=400)
        if date_value > today or date_value < today - timedelta(days=35):
            return JsonResponse({"detail": "Date outside sync window."}, status=400)
        if date_value in seen:
            return JsonResponse({"detail": "Duplicate progress date."}, status=400)
        seen.add(date_value)
        base = None
        if version == 2:
            if 'base' not in item:
                return JsonResponse({'detail':'Progress base required.'},status=400)
            try: base = counts(item['base']) if item['base'] is not None else None
            except ValueError: return JsonResponse({'detail':'Invalid progress base.'},status=400)
        validated.append((date_value, assigned, completed, base))
    results = []
    with transaction.atomic():
        # A per-account lock serializes first inserts and existing rows, even
        # across devices. SQLite write contention fails/retries, never grants.
        from django.contrib.auth import get_user_model
        user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if fresh_content_state(user,'pulse') is None:return JsonResponse({'detail':'Academic access changed.'},status=403)
        from .delta_views_r96 import lock_sequence,write
        seq=lock_sequence(request.user)
        for study_date, assigned, completed, base in sorted(validated):
            row = DailyProgress.objects.select_for_update().filter(user=request.user, study_date=study_date).first()
            current = (row.assigned, row.completed) if row and not row.deleted_r96 else None
            desired = (assigned, completed)
            operation = 'conflict' if row and (row.deleted_r96 or (row.managed_r96 and current != desired)) else (action(current, base, desired) if version == 2 else ('unchanged' if current == desired else 'write'))
            if operation == 'write':
                write(request.user,study_date,row,(False,assigned,completed),seq)
                current = desired
            results.append({'date':study_date.isoformat(), 'state':'conflict' if operation=='conflict' else 'accepted',
                            'current':{'assigned':current[0],'completed':current[1]} if current is not None else None})
        if fresh_content_state(user,'pulse') is None:
            transaction.set_rollback(True);return JsonResponse({'detail':'Academic access changed.'},status=403)
    response = JsonResponse({'accepted':sum(r['state']=='accepted' for r in results), **({'version':2,'days':results} if version==2 else {})})
    response['Cache-Control'] = 'private, no-store'
    return response


@never_cache
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def community_pulse(request, period):
    """Retired aggregate endpoint: old clients must not revive Campus Pulse.

    Keep personal academic-progress sync and historical data untouched.
    """
    response=JsonResponse({'detail':'Campus Pulse has been retired.','code':'feature_retired'},status=410)
    response['Cache-Control']='private, no-store'
    return response
