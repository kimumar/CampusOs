import unittest
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from .recovery_rules056 import heartbeat_state,verified_task,replay_supported,verified_replay,corrupt_cache

class RecoveryRules056(unittest.TestCase):
    def setUp(self): self.now=datetime(2026,12,4,tzinfo=timezone.utc)
    def test_cycle_freshness(self):
        n=self.now
        self.assertEqual(heartbeat_state(n,None,None),'not measured')
        self.assertEqual(heartbeat_state(n,n-timedelta(minutes=31),None),'stalled or unavailable')
        self.assertEqual(heartbeat_state(n,n-timedelta(minutes=2),None),'cycle in progress')
        self.assertEqual(heartbeat_state(n,n-timedelta(minutes=10),n-timedelta(minutes=6)),'stale completed cycle')
        self.assertEqual(heartbeat_state(n,n-timedelta(minutes=2),n-timedelta(minutes=1)),'recent completed cycle')
        self.assertEqual(heartbeat_state(n,n+timedelta(seconds=1),None),'not measured')
    def test_later_success_only(self):
        n=self.now; observed=n-timedelta(minutes=5)
        self.assertTrue(verified_task(n,observed,n,0,None))
        for success,failures,lease in [(observed,0,None),(n,1,None),(n,0,n),(n+timedelta(seconds=1),0,None),(None,0,None)]:
            self.assertFalse(verified_task(n,observed,success,failures,lease))
    def test_replay_is_restricted(self):
        valid=('operations_daily_counts_v1','finance.payment_verified',1,'dead')
        self.assertTrue(replay_supported(*valid))
        for i,value in [(0,'financial_posting'),(1,'other'),(2,2),(2,True),(3,'done')]:
            row=list(valid);row[i]=value;self.assertFalse(replay_supported(*row))
    def test_replay_verification(self):
        n=self.now;a=n-timedelta(minutes=1)
        self.assertTrue(verified_replay(n,a,n,'done'))
        self.assertFalse(verified_replay(n,a,a-timedelta(seconds=1),'done'))
        self.assertFalse(verified_replay(n,a,n,'dead'))
        self.assertFalse(verified_replay(n,a,n+timedelta(seconds=1),'done'))
    def test_cache_digest_and_size(self):
        b=b'public';d=sha256(b).hexdigest()
        self.assertFalse(corrupt_cache(b,d,6))
        self.assertTrue(corrupt_cache(b,d,5));self.assertTrue(corrupt_cache(b,'bad',6));self.assertTrue(corrupt_cache(b'',sha256(b'').hexdigest(),6))
