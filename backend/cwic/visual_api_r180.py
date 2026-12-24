"""Authenticated typed visual validation foundation; never executes user code.
The endpoint does not generate art or claim the model is ready. Later rendering
and editing use the same validated schema, not raw SVG from a model.
"""
from rest_framework.decorators import api_view,permission_classes,parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.parsers import JSONParser
from rest_framework.exceptions import ParseError
from .visual_rules_r180 import validate
from .chat_api_r161 import authenticated
from .feature_gateway_r158 import generation_owner
from .academic_assistant_views_r90 import private
import json

class VisualParser(JSONParser):
    def parse(self,stream,media_type=None,parser_context=None):
        try:
            raw=bytearray()
            while len(raw)<65537:
                part=stream.read(65537-len(raw))
                if not part:break
                raw.extend(part)
            if len(raw)>65536:raise ValueError('Drawing input too large')
            def unique(pairs):
                out={}
                for k,v in pairs:
                    if k in out:raise ValueError('Duplicate field')
                    out[k]=v
                return out
            def invalid_constant(_):raise ValueError("Invalid number")
            return json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant)
        except (ValueError,TypeError,RecursionError,UnicodeError):raise ParseError('Invalid drawing input')

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@parser_classes([VisualParser])
def visual(request):
    def current():
        return authenticated(request) and generation_owner(request.user,'chat') is not None
    if not current():return private({'detail':'Verified Plus and current academic access required'},403)
    if request.method=='GET':
        from .model_policy_r99 import configured_policy
        from .academic_assistant_views_r90 import readiness
        from .vision_generation_r187 import accepted_vision
        policy=configured_policy()
        _,ready=readiness(current)
        if not current():return private({'detail':'Academic access changed'},403)
        return private({'schema':1,'eligible':True,'generation_enabled':bool(ready and policy and policy.get('visual_drawings_enabled') is True),'image_understanding':bool(ready and accepted_vision(policy)),'scope':'Educational vector drawings across all disciplines; generated output requires accepted local model and current permissions.'})
    try:
        data=request.data
        if isinstance(data,dict) and data.get("operation")=="plot":
            from .geometry_r187 import plot
            spec=plot(data)
        else:spec=validate(data)
    except (ValueError,TypeError,OverflowError,RecursionError):return private({'detail':'Invalid bounded drawing specification'},400)
    if not current():return private({'detail':'Academic access changed'},403)
    return private({'drawing':spec,'generated':False,'notice':'Educational concept only; not certified design or clinical guidance.'})
