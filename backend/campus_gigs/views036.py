from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view,permission_classes
from rest_framework.response import Response
from .models import StudentJobPreference
from .models036 import SavedJob036
from .policy import HasGigsPremium,eligible_jobs,premium_eligible
from django.db import transaction
from accounts.remote_enforcement_m11_r36 import fresh_content_state

@api_view(['GET','POST','DELETE'])
@permission_classes([HasGigsPremium])
@transaction.atomic
def saved(request,pk):
    if fresh_content_state(request.user,"account",rights=True) is None:return Response(status=403)
    if request.method=='DELETE':
        SavedJob036.objects.filter(user=request.user,job_id=pk).delete()
        return Response({'saved':False})
    if not premium_eligible(request.user):return Response(status=403)
    state=StudentJobPreference.objects.filter(user=request.user).values_list('residence_state',flat=True).first() or ''
    job=get_object_or_404(eligible_jobs(state,include_experience=True,user=request.user).filter(reported_closed=False),pk=pk)
    if request.method=='POST':SavedJob036.objects.get_or_create(user=request.user,job=job)
    payload={'saved':SavedJob036.objects.filter(user=request.user,job=job).exists()}
    if not premium_eligible(request.user):
        transaction.set_rollback(True);return Response(status=403)
    response=Response(payload);response['Cache-Control']='private, no-store';return response
