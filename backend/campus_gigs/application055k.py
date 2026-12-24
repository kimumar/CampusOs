"""Private student-entered application status. Never applies to an employer automatically."""
from rest_framework.decorators import api_view,permission_classes
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.db import transaction
from .policy import HasGigsPremium,eligible_jobs,premium_eligible
from .models import JobApplication055k,StudentJobPreference

@api_view(['GET','POST','DELETE'])
@permission_classes([HasGigsPremium])
def application(request,pk):
    with transaction.atomic():
        user=request.user.__class__.objects.select_for_update().get(pk=request.user.pk)
        if request.method!='DELETE' and not premium_eligible(user):return Response(status=403)
        from accounts.remote_enforcement_m11_r36 import fresh_content_state
        if fresh_content_state(user,'account',rights=True) is None:return Response(status=403)
        response=_application(request,pk)
        if request.method!='DELETE' and not premium_eligible(user):
            transaction.set_rollback(True);return Response(status=403)
        response['Cache-Control']='private, no-store';return response

def _application(request,pk):
    q=JobApplication055k.objects.filter(user=request.user,job_id=pk)
    if request.method=='DELETE':q.delete();return Response({'status':None})
    existing=q.first()
    if request.method=='GET':return Response({'status':existing.status if existing else None})
    stage=request.data.get('status')
    if not isinstance(stage,str) or stage not in {'preparing','applied','interview','offer','closed'}:return Response({'detail':'Invalid application status'},status=400)
    if not existing:
        state=StudentJobPreference.objects.filter(user=request.user).values_list('residence_state',flat=True).first() or ''
        get_object_or_404(eligible_jobs(state,include_experience=True,user=request.user),pk=pk)
    q.update_or_create(user=request.user,job_id=pk,defaults={'status':stage})
    return Response({'status':stage})


@api_view(['GET'])
@permission_classes([HasGigsPremium])
def applications(request):
    if not premium_eligible(request.user):return Response(status=403)
    try:
        before=int(request.query_params.get('before','0'))
        if before<0:raise ValueError()
    except (TypeError,ValueError):return Response({'detail':'Invalid cursor'},status=400)
    q=JobApplication055k.objects.filter(user=request.user).select_related('job').order_by('-pk')
    if before:q=q.filter(pk__lt=before)
    rows=list(q[:51]);page=rows[:50]
    # Do not expose a closed listing's cached description or application link.
    result=Response({'results':[{'id':r.job_id,'title':r.job.title,'employer':r.job.employer,'status':r.status,'updated_at':r.updated_at.isoformat()} for r in page],'next_before':page[-1].pk if len(rows)>50 else None})
    if not premium_eligible(request.user):return Response(status=403)
    result['Cache-Control']='private, no-store';return result
