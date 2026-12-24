from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from cwic.access056 import decisions
from .models import DashboardLayoutR86, StudentUser
from .dashboard_layout_rules_r86 import DEFAULT, validate_layout, validate_write
from .remote_enforcement_m11_r36 import pending_required, fresh_content_state

def private(data=None,status=200):
    response=Response(data,status=status);response['Cache-Control']='private, no-store';return response

def snapshot(row):
    return {'revision':row.revision if row else 0,'layout':validate_layout(row.layout if row else DEFAULT)}

@api_view(['GET','PUT'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def dashboard_layout(request):
    user=StudentUser.objects.select_for_update().filter(pk=request.user.pk).first()
    if user is None or fresh_content_state(user,'academics',paid=True) is None:return private({'detail':'Dashboard personalization unavailable.'},403)
    state=decisions(user,timezone.now())
    if not user.is_active or not user.email_verified or not state['features'].get('academics') or not state['paid_access'] or pending_required(user,{'terms','privacy'}):return private({'detail':'Dashboard personalization unavailable.'},403)
    def publish(data,status=200):
        if fresh_content_state(user,'academics',paid=True) is None:
            transaction.set_rollback(True);return private({'detail':'Dashboard personalization unavailable.'},403)
        return private(data,status)
    row=DashboardLayoutR86.objects.filter(user=user).first()
    if request.method=='GET':return publish(snapshot(row))
    try:expected,layout=validate_write(request.data)
    except (ValueError,TypeError):return private({'detail':'Invalid dashboard layout.'},400)
    current=snapshot(row)
    if expected>current['revision']:return publish({'detail':'Dashboard history requires review.','current':current},409)
    if current['revision']!=expected:
        # Lost-response replay is safe if exactly the saved layout matches.
        if current['layout']==layout:return publish(current)
        return publish({'detail':'Layout changed on another device. Refresh and retry.','current':current},409)
    if row:
        if row.layout!=layout:
            row.layout=layout;row.revision+=1;row.save(update_fields=['layout','revision','updated_at'])
    else:row=DashboardLayoutR86.objects.create(user=user,layout=layout)
    return publish(snapshot(row))
