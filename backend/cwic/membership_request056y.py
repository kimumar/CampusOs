"""Self-service request only; canonical academic scope is never self-verified."""
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.contrib.auth import get_user_model
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import AcademicMembership, AcademicUnit
from .views import access

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def membership(request):
    if not access(request,'connect') and not access(request,'circles'):
        return Response({'detail':'Academic access is unavailable'},status=403)
    if request.method=='POST':
        if not hasattr(request.data,'get'):return Response({'detail':'Invalid request'},status=400)
        unit_id=request.data.get('unit_id'); level=request.data.get('level')
        if type(unit_id) is not int or not 0<unit_id<2**63 or not isinstance(level,str) or not 1<=len(level.strip())<=40:
            return Response({'detail':'Select your registered academic unit and level'},status=400)
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if not access(request,'connect') and not access(request,'circles'):return Response(status=403)
            existing=AcademicMembership.objects.filter(user=request.user).first()
            if existing:
                return Response({'status':'verified' if existing.verified else 'pending'},status=409)
            unit=AcademicUnit.objects.filter(pk=unit_id).first()
            if unit is None:return Response({'detail':'Academic unit not found'},status=400)
            AcademicMembership.objects.create(user=request.user,unit=unit,level=level.strip(),verified=False)
        return Response({'status':'pending'},status=201)
    row=AcademicMembership.objects.select_related('unit__university','unit__department').filter(user=request.user).first()
    q=request.query_params.get('q','').strip()[:100]
    units=AcademicUnit.objects.select_related('university','department').order_by('university__name','department__name','pk')
    for term in q.split()[:8]:units=units.filter(Q(university__name__icontains=term)|Q(department__name__icontains=term)|Q(faculty__icontains=term))
    data={'status':'verified' if row and row.verified else 'pending' if row else 'missing',
          'membership':{'university':row.unit.university.name,'department':row.unit.department.name,'level':row.level} if row else None,
          'units':[{'id':u.pk,'name':str(u)} for u in units[:50]] if not row else []}
    if not access(request,'connect') and not access(request,'circles'):return Response(status=403)
    response=Response(data); response['Cache-Control']='private, no-store';return response
