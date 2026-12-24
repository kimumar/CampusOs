from rest_framework.decorators import api_view,permission_classes,throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import UserRateThrottle
from rest_framework.response import Response
from .staff_lifecycle_r177 import invitation,respond

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([UserRateThrottle])
def api(request):
    def result(value,status=200):
        r=Response(value,status=status);r['Cache-Control']='private, no-store';return r
    if request.method=='POST':
        data=request.data
        if not isinstance(data,dict) or set(data)!= {'revision','accept'} or type(data['revision']) is not int or type(data['accept']) is not bool:return result({'detail':'Explicit invitation response required'},400)
        try:respond(request.user,data['revision'],data['accept'])
        except (ValueError,TypeError):return result({'detail':'Invitation unavailable or changed'},409)
        return result({'recorded':True,'access_enabled':False})
    row=invitation(request.user)
    return result({'invitation':{'revision':row.pk,'bundles':row.payload['bundles'],'expires_at':row.payload['expires_at']} if row else None,'access_enabled':False})
