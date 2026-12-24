import unittest,json
from types import SimpleNamespace
from datetime import datetime,timedelta,timezone
from .autonomous_source_rules056 import grants
from .source_fence056 import same_recruitment_probe
from .recovery_rules056 import heartbeat_state

class ResidualRules056(unittest.TestCase):
    def test_recruitment_probe_fence(self):
        source=SimpleNamespace(pk=1,base_url='https://example.test/feed',access_method='json',enabled=True,distribution_permitted=True,terms_checked_at=1)
        evidence=SimpleNamespace(pk=2,source_id=1,details={'publisher_digest':'a'},status='connected',permission_url='https://example.test/terms',permission_note='fixture',permission_expires=2,last_probe=1)
        self.assertTrue(same_recruitment_probe(source,evidence,source,evidence))
        for obj,other in ((source,evidence),(evidence,source)):
            for key in vars(obj):
                changed=SimpleNamespace(**(vars(obj)|{key:None}))
                args=(changed,other) if obj is source else (other,changed)
                self.assertFalse(same_recruitment_probe(source,evidence,*args),key)
    def test_ambiguous_seed_format_rejected(self):
        now=datetime(2026,12,4,tzinfo=timezone.utc)
        seed={'url':'https://example.test/feed','format':'json'}
        grant=dict(domain='recruitment',publisher='Synthetic Employer',host='example.test',path_prefix='/',permission_url='https://example.test/terms',basis='Synthetic permission evidence for this fixture only.',expires_at=(now+timedelta(days=30)).isoformat(),seeds=[seed])
        self.assertEqual(len(grants(json.dumps([grant]),now)),1)
        for invalid in [grant|{'seeds':[seed,seed|{'format':'rss'}]},grant|{'domain':[]},grant|{'seeds':[seed|{'format':[]}]},grant|{'seeds':[seed|{'url':None}]}]:
            with self.assertRaises(ValueError):grants(json.dumps([invalid]),now)
    def test_invalid_finish_is_not_a_healthy_heartbeat(self):
        now=datetime(2026,12,4,tzinfo=timezone.utc);start=now-timedelta(minutes=1)
        self.assertEqual(heartbeat_state(now,start,now+timedelta(seconds=1)),'not measured')
        self.assertEqual(heartbeat_state(now,start,start-timedelta(seconds=1)),'not measured')
        self.assertEqual(heartbeat_state(now,start,None),'cycle in progress')
    def test_recruitment_cadence(self):
        from .recovery_rules056 import recruitment_cycle_state as state
        n=datetime(2026,12,4,tzinfo=timezone.utc);s=n-timedelta(hours=2);f=n-timedelta(hours=1)
        self.assertEqual(state(n,s,f,'success','cycle_finished',None,24),'recent successful discovery')
        self.assertEqual(state(n,s,f,'success','not_due',None,24),'no completed successful discovery')
        self.assertEqual(state(n,s,f,'partial','cycle_finished',None,24),'no completed successful discovery')
        self.assertEqual(state(n,s,None,'running',None,'heartbeat_recent',24),'running')
        self.assertEqual(state(n,s,None,'running',None,'not_measured',24),'stalled or unavailable')
        self.assertEqual(state(n,n-timedelta(hours=30),n-timedelta(hours=25),'success','cycle_finished',None,24),'stale successful discovery')
