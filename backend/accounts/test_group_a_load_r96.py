"""Opt-in isolated ORM workload fixture; never a production DAU or cost certificate."""
import json, os, time
from unittest import skipUnless
from unittest.mock import patch
from django.db import connection
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate
from accounts.models import StudentUser
from accounts.views import profile
from campus_pulse.views import upload_progress

@skipUnless(os.getenv('CW_GROUP_A_LOAD_FIXTURE_R96') == '1', 'Opt-in isolated benchmark')
class GroupALoadFixtureR96(TransactionTestCase):
    def test_synthetic_active_accounts(self):
        factory = APIRequestFactory()
        for size in (10, 50, 100, 500, 1000):
            users = [StudentUser.objects.create_user(email=f'r96-{size}-{i}@example.test',password=None,email_verified=True) for i in range(size)]
            day = timezone.localdate().isoformat()
            queries = total_bytes = max_queries = calls = 0
            start = time.perf_counter(); cpu = time.process_time()
            with patch('campus_pulse.views._is_subscribed',return_value=True):
                for user in users:
                    requests = [(profile, factory.get('/',{'sync_version':'3'})),
                        (upload_progress,factory.post('/',{'version':3,'days':[{'date':day,'operation':'upsert','base_revision':None,'assigned':3,'completed':1}]},format='json')),
                        (upload_progress,factory.get('/',{'version':'3'}))]
                    for view,req in requests:
                        force_authenticate(req,user=user)
                        with CaptureQueriesContext(connection) as ctx:
                            result=view(req)
                            if hasattr(result,'render'):result.render()
                            self.assertEqual(result.status_code,200)
                            total_bytes+=len(result.content)
                        n=len(ctx);queries+=n;max_queries=max(max_queries,n);calls+=1
            print('R96_FIXTURE '+json.dumps({'synthetic_active_accounts':size,'calls':calls,'wall_seconds':time.perf_counter()-start,'process_cpu_seconds':time.process_time()-cpu,'queries':queries,'max_queries_per_call':max_queries,'response_bytes':total_bytes,'fixture_subscription_bypass':True,'live_cost_accepted':False}),flush=True)
