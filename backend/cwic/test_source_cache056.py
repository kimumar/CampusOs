from django.test import TestCase
from unittest.mock import patch
from contextlib import nullcontext
from .shared_source055n import retrieve
from .source_cache_rules056 import scope_key
from .models import PublicSourceCache056

class PublicSourceCacheTests(TestCase):
    @patch('cwic.shared_source055n.resolve_public',return_value=['8.8.8.8'])
    @patch('cwic.shared_source055n.PinnedConnection')
    def test_revalidation_and_partition(self,conn,dns):
        guard=patch('cwic.source_admission_r97.source_admission',side_effect=lambda host:nullcontext(lambda:None));guard.start();self.addCleanup(guard.stop)
        http=conn.return_value;response=http.getresponse.return_value
        headers={'Content-Type':'application/json','ETag':'"one"'}
        response.getheader.side_effect=lambda name,default=None:headers.get(name,default)
        response.status=200;response.read1.side_effect=[b'{"jobs":[]}',b'']
        args=('https://example.test/feed',{'example.test'},'json')
        scope=scope_key('opportunities','1',['approved'])
        body=retrieve(*args,scope=scope);self.assertEqual(PublicSourceCache056.objects.count(),1)
        response.status=304
        self.assertEqual(retrieve(*args,scope=scope),body)
        self.assertEqual(http.request.call_args.kwargs['headers']['If-None-Match'],'"one"')
        with self.assertRaises(ValueError):retrieve(*args,scope=scope_key('institution','1',['approved']))
        response.status=503
        with self.assertRaises(ValueError):retrieve(*args,scope=scope)
        self.assertEqual(dns.call_count,4)
