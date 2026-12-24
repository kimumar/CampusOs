from .career_visibility056 import visible
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import NotificationPreference,Opportunity,OpportunityCriteria,CircleObjective,CirclePersonalProgress
from .notification_rules055 import DEFAULT,validate_preferences
from .eligibility_rules055 import match, reviewed_match
from .views import access,member
from .collaboration import get_circle
from django.db.models import Q

def preference_dict(row):
    if row is None:return dict(DEFAULT)
    return {k:getattr(row,k) for k in DEFAULT}

@api_view(['GET','PUT'])
@permission_classes([IsAuthenticated])
def notification_preferences(request):
    return notification_preferences_data(request)

def notification_preferences_data(request):
    if not access(request,'account'):return Response(status=403)
    if request.method=='PUT':
        try:data=validate_preferences(request.data)
        except ValueError:return Response({'detail':'Invalid notification settings'},status=400)
        row,_=NotificationPreference.objects.update_or_create(user=request.user,defaults=data)
    else:row=NotificationPreference.objects.filter(user=request.user).first()
    response=Response(preference_dict(row));response['Cache-Control']='private, no-store';return response

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def opportunity_match(request,pk):
    return opportunity_match_data(request,pk)


def opportunity_match_data(request,pk):
    from .views import opportunity_access, opportunity_private
    if not opportunity_access(request):return opportunity_private(status=403)
    item=visible(user=request.user).filter(pk=pk).first()
    if not item:return opportunity_private(status=404)
    criteria=OpportunityCriteria.objects.filter(opportunity=item).prefetch_related('departments').first()
    result=reviewed_match(item,criteria,member(request.user))
    if not opportunity_access(request):return opportunity_private(status=403)
    return opportunity_private(result)



@api_view(['POST'])
@permission_classes([IsAuthenticated])
def personal_progress(request,pk):
    return personal_progress_data(request,pk)


def personal_progress_data(request,pk):
    if not hasattr(request.data,'get'):return Response(status=400)
    objective=request.data.get('id');completed=request.data.get('completed')
    if type(objective) is not int or not 0<objective<2**63 or type(completed) is not bool:return Response(status=400)
    with transaction.atomic():
        circle=get_circle(request,pk,lock=True)
        if not circle:return Response(status=404)
        item=CircleObjective.objects.filter(pk=objective,circle=circle).first()
        if not item:return Response(status=404)
        CirclePersonalProgress.objects.update_or_create(objective=item,user=request.user,defaults={'completed':completed})
        if not get_circle(request,pk,lock=True):
            transaction.set_rollback(True);return Response(status=403)
    return Response({'id':objective,'my_completed':completed})
