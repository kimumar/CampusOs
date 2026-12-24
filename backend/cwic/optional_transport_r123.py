"""Conservative application-layer envelope admission for optional HTTP.
Body reservations remain separate. TLS framing and OS buffering are not metered.
"""
import http.client
import urllib.request
from time import monotonic

HEADER_CAP=65536
REQUEST_HEADER_CAP=16384
REQUEST_BODY_CAP=65536
ENVELOPE_RESERVATION=HEADER_CAP+REQUEST_HEADER_CAP+REQUEST_BODY_CAP+4096


def reserve_exchange(check,target,headers,body=None):
    if not isinstance(target,str):raise ValueError('Invalid request target')
    if body is not None and (not isinstance(body,bytes) or len(body)>REQUEST_BODY_CAP):raise ValueError('Optional request body too large')
    size=len(target.encode('utf-8'))+sum(len(str(k).encode('utf-8'))+len(str(v).encode('utf-8'))+4 for k,v in headers.items())
    if size>REQUEST_HEADER_CAP:raise ValueError('Optional request headers too large')
    check()
    reserve=getattr(check,'reserve_response',None)
    if callable(reserve):reserve(ENVELOPE_RESERVATION)


def reserve_request(check,req):
    reserve_exchange(check,req.full_url,dict(req.header_items()),req.data)


class _HeaderReader:
    def __init__(self,fp,remaining=HEADER_CAP):self.fp=fp;self.remaining=remaining;self.end=monotonic()+25
    def readline(self,size=-1):
        if monotonic()>=self.end:raise TimeoutError('HTTP header deadline exceeded')
        n=self.remaining+1 if size<0 else min(size,self.remaining+1)
        # A buffered readline can keep receiving one byte per socket timeout
        # forever. Real HTTPResponse sockets use BufferedReader.peek (one raw
        # receive) and consume only buffered bytes, preserving the body.
        sock=getattr(getattr(self.fp,'raw',None),'_sock',None)
        if sock is None or not callable(getattr(self.fp,'peek',None)):
            line=self.fp.readline(n)
        else:
            previous=sock.gettimeout();parts=bytearray()
            try:
                while len(parts)<n:
                    left=self.end-monotonic()
                    if left<=0:raise TimeoutError('HTTP header deadline exceeded')
                    sock.settimeout(left if previous is None else min(left,previous))
                    available=self.fp.peek(min(n-len(parts),8192))
                    if not available:break
                    available=available[:n-len(parts)]
                    newline=available.find(b'\n')
                    count=newline+1 if newline>=0 else len(available)
                    parts.extend(self.fp.read(count))
                    if newline>=0:break
                line=bytes(parts)
            finally:
                try:sock.settimeout(previous)
                except OSError:pass
        self.remaining-=len(line)
        if self.remaining<0:raise ValueError('HTTP headers too large')
        if monotonic()>=self.end:raise TimeoutError('HTTP header deadline exceeded')
        return line
    def __getattr__(self,name):return getattr(self.fp,name)


class BoundedResponse(http.client.HTTPResponse):
    def _bounded_framing(self,call,overhead=0):
        fp=self.fp;remaining=getattr(self,'_envelope_remaining',HEADER_CAP)-overhead
        if remaining<0:raise ValueError('HTTP framing too large')
        reader=_HeaderReader(fp,remaining);self.fp=reader
        try:return call()
        finally:
            self._envelope_remaining=reader.remaining
            if self.fp is not None:self.fp=fp

    def begin(self):
        if self.headers is not None:return
        return self._bounded_framing(super().begin)

    def _read_next_chunk_size(self):
        # Conservatively include the preceding chunk CRLF even for the first.
        return self._bounded_framing(super()._read_next_chunk_size,2)

    def _read_and_discard_trailer(self):
        return self._bounded_framing(super()._read_and_discard_trailer)


class BoundedHTTPSConnection(http.client.HTTPSConnection):
    response_class=BoundedResponse


class BoundedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self,req):
        return self.do_open(BoundedHTTPSConnection,req,context=self._context)
