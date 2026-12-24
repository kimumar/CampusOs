from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from . import class_invite_r182 as service
from . import class_delegate_r351 as delegates

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def class_group(request):
    try:
        if request.method=='GET':result={**service.current(request.user),'administration':delegates.state(request.user)}
        else:
            data=request.data
            action=data.get('action') if hasattr(data,'get') else None
            keys={'preview':{'action','token'},'join':{'action','token','confirmed','review'},'issue':{'action','grant_id'},'revoke':{'action','id'},'leave':{'action'},'appoint':{'action','email','permissions'},'appointment_respond':{'action','id','accept','permissions'},'appointment_revoke':{'action','id'},'appointment_permissions':{'action','id','permissions'}}
            if action not in keys or set(data)!=keys[action]:raise ValueError('Invalid action')
            if action=='preview':result=service.preview(request.user,data['token'])
            elif action=='join':result=service.join(request.user,data['token'],data['confirmed'],data['review'])
            elif action=='issue':result=service.issue(request.user,data['grant_id'])
            elif action=='revoke':result=service.revoke(request.user,data['id'])
            elif action=='appoint':result=delegates.appoint(request.user,data['email'],data['permissions'])
            elif action=='appointment_respond':result=delegates.respond(request.user,data['id'],data['accept'],data['permissions'])
            elif action=='appointment_revoke':result=delegates.manage(request.user,data['id'])
            elif action=='appointment_permissions':result=delegates.manage(request.user,data['id'],data['permissions'])
            else:result=service.leave(request.user)
        response=Response(result)
    except PermissionError:response=Response({'detail':'Class or invitation unavailable'},status=403)
    except (ValueError,TypeError):response=Response({'detail':'Invalid class request or limit reached'},status=400)
    response['Cache-Control']='private, no-store';return response
