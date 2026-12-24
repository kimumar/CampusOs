"""Possession-authorized, global retirement of an already revoked device key."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes,authentication_classes,throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from accounts.auth_throttles import DeviceSecurityThrottle
from .models import DeviceKeyLifecycle,TrustedDevice,DomainEvent
from .trust_finish_rules055h import can_retire_key

def lock_key(key):
    # All enrollment and retirement paths must take this same row lock.
    row,_=DeviceKeyLifecycle.objects.select_for_update().get_or_create(key_id=key)
    return row

@transaction.atomic
def retire(key):
    row=lock_key(key)
    if row.retired_at:return True
    qs=TrustedDevice.objects.filter(key_id=key)
    if not can_retire_key(qs.count(),qs.filter(revoked_at__isnull=True).count()):return False
    row.retired_at=timezone.now();row.save(update_fields=['retired_at'])
    DomainEvent.objects.create(key='trust:device-retired:'+key,kind='trust.device_key_retired',payload={'key_id':key})
    return True

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([DeviceSecurityThrottle])
def retire_device(request):
    if not getattr(settings,'CW_TRUST_ENABLED',False):return Response(status=404)
    from .trust052 import consume,invalid
    try:
        key,_=consume(request.data,'retire')
    except (ValueError,TypeError,AttributeError):return invalid()
    if not retire(key):return Response({'detail':'Key cannot be retired. An active or unverified device registration may still depend on it.'},status=409)
    return Response({'retired':True,'key_id':key})
