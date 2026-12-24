"""Bounded process-local counters and a privacy-first log filter. No external calls."""
import logging, threading, time, shutil, os
from .reliability_rules_m19 import BUCKETS_MS, metric_values

_lock=threading.Lock()
_started=time.monotonic()
_count=0
_status=[0]*6
_buckets=[0]*len(BUCKETS_MS)

class SafeOperationalLog(logging.Filter):
    def filter(self, record):
        # Framework/access log messages may contain URLs, credentials and exception
        # locals. Do not attempt to guess which arbitrary text is safe.
        status = getattr(record,'status_code',None)
        record.msg='Campus Walk framework event' + (f' HTTP {status}' if type(status) is int and 100<=status<=599 else '')
        record.args=();record.exc_info=None;record.exc_text=None;record.stack_info=None
        record.message=record.msg
        for attr in ('request','request_uri','url','headers','body','user','remote_addr','payload','prompt','response','answer','excerpt','request_data','document','token','context','exception'):
            if hasattr(record,attr):setattr(record,attr,None)
        return True

class MetricsMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        global _count
        t=time.monotonic();status=500
        try:
            response=self.get_response(request);status=response.status_code;return response
        finally:
            buckets,group=metric_values(0,(time.monotonic()-t)*1000,status)
            with _lock:
                _count+=1;_status[group]+=1
                for i,n in enumerate(buckets):_buckets[i]+=n

def snapshot():
    with _lock:
        result={'scope':'current Django process only','uptime_seconds':int(time.monotonic()-_started),'requests':_count,
                'http_2xx':_status[2],'http_3xx':_status[3],'http_4xx':_status[4],'http_5xx':_status[5],
                'latency_buckets_ms':dict(zip(BUCKETS_MS,_buckets))}
    from django.conf import settings
    try:result['disk_free_bytes']=shutil.disk_usage(settings.BASE_DIR).free
    except OSError:result['disk_free_bytes']=None
    try:
        import resource
        result['process_peak_rss_kib']=int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) if os.name=='posix' and __import__('sys').platform.startswith('linux') else None
    except ImportError:result['process_peak_rss_kib']=None
    from cwic.resource_rules056 import cgroup_metrics
    result.update(cgroup_metrics())
    return result
