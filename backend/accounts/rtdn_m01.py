"""Authenticated Google Pub/Sub push; re-fetch provider truth. Unknown tokens are not assigned from notifications."""
from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from .rtdn_rules_m01 import parse_push
from .models import CommerceReceiptM01
from .rtdn_queue_m01 import enqueue,configured


def authenticate(header):
    audience=getattr(settings,'CW_GOOGLE_RTDN_AUDIENCE','')
    email=getattr(settings,'CW_GOOGLE_RTDN_SERVICE_EMAIL','')
    if not audience.startswith('https://') or not email.endswith('.gserviceaccount.com') or not isinstance(header,str) or not header.startswith('Bearer ') or len(header)>8192:raise PermissionError('Push identity not configured')
    from google.oauth2 import id_token
    from google.auth.transport.requests import Request
    try:claims=id_token.verify_oauth2_token(header[7:],Request(),audience=audience)
    except Exception:raise PermissionError('Invalid push identity') from None
    if claims.get('email')!=email or claims.get('email_verified') is not True:raise PermissionError('Unexpected push identity')


@csrf_exempt
@require_POST
def push(request):
    if not configured():
        return HttpResponse(status=404)
    try:authenticate(request.headers.get('Authorization',''))
    except PermissionError:return HttpResponse(status=403)
    try:message=parse_push(request.body,getattr(settings,'CW_GOOGLE_RTDN_SUBSCRIPTION',''))
    except (ValueError,TypeError,UnicodeError):return HttpResponse(status=400)
    if message['kind']=='test':return HttpResponse(status=204)
    row=CommerceReceiptM01.objects.select_related('user').filter(provider='google',sandbox=settings.DEBUG,reference=message['digest']).first()
    if not row:
        # Persist authenticated evidence; never grant or bind an account from a push.
        from django.db import transaction
        from .commerce_recovery_cases_m01 import observe
        from .unmatched_google_m01 import retain
        try:
            with transaction.atomic():
                retain(message)
                observe('google','unmatched_notification',message['digest'])
        except (ValueError,KeyError,TypeError):return HttpResponse(status=409)
        return HttpResponse(status=204)
    if not configured():return HttpResponse(status=503)
    try:enqueue(message,row)
    except (ValueError,KeyError,TypeError):return HttpResponse(status=409)
    return HttpResponse(status=204)
