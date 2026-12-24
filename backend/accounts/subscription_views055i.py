from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import CampusBusinessSettings,SubscriptionPayment
from .subscription055i import status
from django.db import transaction

@api_view(['GET'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def subscription(request):
    from .models import StudentUser
    user=StudentUser.objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True).first()
    if user is None:return Response(status=403)
    data=status(user,CampusBusinessSettings.current())
    from cwic.collaboration import session_quota
    data['session_quota']=session_quota(user,data['server_time'])
    data['payments']=list(SubscriptionPayment.objects.filter(user=request.user).order_by('-pk').values('plan','amount_ngn','verified','verified_at','service_starts_at','service_ends_at','created_at','checkout_resolution')[:20])
    from .remote_enforcement_m11_r36 import fresh_content_state
    fresh=fresh_content_state(user,'account',rights=True)
    if fresh is None:return Response(status=403)
    if any(fresh[k]!=data[k] for k in ('paid_access','academic_access','state','features','expires_at','paid_expires_at')):return Response({'detail':'Access changed; retry.'},status=409)
    response=Response(data);response['Cache-Control']='private, no-store';return response
