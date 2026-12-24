"""Early per-request cap, before CSRF parses multipart form data."""
from django.http import HttpResponse
from django.core.files.uploadhandler import FileUploadHandler, StopUpload

MAX_BODY=18*1024*1024
class ListingUploadCap(FileUploadHandler):
    def __init__(self,request):super().__init__(request);self.received=0
    def receive_data_chunk(self,raw_data,start):
        self.received+=len(raw_data)
        if self.received>MAX_BODY:
            self.request.cw_listing_upload_rejected=True;raise StopUpload(connection_reset=True)
        return raw_data
    def file_complete(self,file_size):return None

class ListingUploadMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        if request.method=='POST' and request.path in ('/commercial/','/control/commercial/'):
            try:length=int(request.META.get('CONTENT_LENGTH') or 0)
            except (ValueError,TypeError):return HttpResponse('Invalid request size.',status=400)
            if length<0 or length>MAX_BODY:return HttpResponse('Creative upload exceeds request capacity.',status=413)
            request.upload_handlers.insert(0,ListingUploadCap(request))
        return self.get_response(request)
