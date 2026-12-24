import logging,re
_CALLBACK=re.compile(r'/api/v1/auth/trust/browser/(?:google|apple)/callback/?',re.I)
class CallbackRedaction(logging.Filter):
    def filter(self,record):
        request=getattr(record,'request',None)
        path=getattr(request,'path','')
        try:message=record.getMessage()
        except Exception:message=''
        if _CALLBACK.search(str(path)) or _CALLBACK.search(message):
            record.msg='Campus Walk identity callback (details redacted)';record.args=();record.exc_info=None;record.exc_text=None;record.stack_info=None
            # Django server formatter may use this attribute, not msg.
            if hasattr(record,'request_uri'):record.request_uri='[redacted identity callback]'
        return True


class TrustNoStoreMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        response=self.get_response(request)
        if request.path.startswith('/api/v1/') or request.path.startswith('/control/') or request.path.startswith('/partners/') or request.path.startswith('/admin/') or request.path.startswith('/subscription/unsubscribe/') or request.path == '/reset-password/' or request.path.startswith('/cv/') or request.path.startswith('/app/') or request.path.startswith('/billing/') or request.path.startswith('/join/') or request.path in ('/welcome/','/ambassadors/'):
            response['Cache-Control']='private, no-store, max-age=0'
            response['Pragma']='no-cache'
            from django.utils.cache import patch_vary_headers
            patch_vary_headers(response,['Authorization','Cookie'])
        return response
