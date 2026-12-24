"""Shared revision objectives; no student grades, private notes or per-member tracking."""
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .collaboration import get_circle,valid_text
from .models import CircleObjective,CirclePersonalProgress

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def objectives(request,pk):
    return objectives_data(request,pk)


def objectives_data(request,pk):
    if request.method=='GET':
        circle=get_circle(request,pk)
        if not circle:return Response(status=404)
        rows=list(CircleObjective.objects.filter(circle=circle).order_by('id').values('id','title','completed')[:100])
        own=dict(CirclePersonalProgress.objects.filter(user=request.user,objective_id__in=[r['id'] for r in rows]).values_list('objective_id','completed'))
        if not get_circle(request,pk):return Response(status=404)
        from .views import opportunity_private
        return opportunity_private({'results':[r|{'my_completed':own.get(r['id'],False)} for r in rows],'can_edit':circle.creator_id==request.user.pk})
    if not hasattr(request.data,'get'):return Response(status=400)
    with transaction.atomic():
        circle=get_circle(request,pk,lock=True)
        if not circle or circle.creator_id!=request.user.pk:return Response(status=404)
        if 'id' in request.data:
            ident=request.data.get('id');completed=request.data.get('completed')
            if type(ident) is not int or not 0<ident<2**63 or type(completed) is not bool:return Response(status=400)
            item=CircleObjective.objects.select_for_update().filter(pk=ident,circle=circle).first()
            if not item:return Response(status=404)
            item.completed=completed;item.save(update_fields=['completed'])
            if not get_circle(request,pk,lock=True):
                transaction.set_rollback(True);return Response(status=403)
            return Response({'id':item.pk,'completed':item.completed})
        from accounts.remote_m11_r12 import current
        if not current()[1]['community_writes_enabled']:return Response({'detail':'New community content is temporarily paused.'},status=503)
        title=request.data.get('title')
        if not valid_text(title,160):return Response(status=400)
        title=title.strip()
        if CircleObjective.objects.filter(circle=circle,title=title).exists():return Response(status=409)
        if CircleObjective.objects.filter(circle=circle).count()>=100:return Response(status=409)
        item=CircleObjective.objects.create(circle=circle,title=title)
        if not get_circle(request,pk,lock=True):
            transaction.set_rollback(True);return Response(status=403)
        return Response({'id':item.pk},status=201)
