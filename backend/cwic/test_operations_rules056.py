import unittest
from datetime import datetime, timedelta, timezone
from .operations_rules056 import task_state, retry_seconds, proportion, OBSERVED_KINDS

class OperationsRules056(unittest.TestCase):
    def setUp(self): self.now=datetime(2026,12,4,tzinfo=timezone.utc)
    def test_lease_and_disabled_precedence(self):
        n=self.now; past=n-timedelta(minutes=20); future=n+timedelta(minutes=5)
        self.assertEqual(task_state(n,past,future,2,past),'running')
        self.assertEqual(task_state(n,past,past,2,past),'abandoned lease')
        self.assertEqual(task_state(n,past,past,2,past,False),'disabled')
    def test_retry_and_freshness(self):
        n=self.now; past=n-timedelta(minutes=20); future=n+timedelta(minutes=5)
        self.assertEqual(task_state(n,past,None,2,past),'retry due')
        self.assertEqual(task_state(n,future,None,2,past),'retry waiting')
        self.assertEqual(task_state(n,past,None,0,past),'overdue')
        self.assertEqual(task_state(n,future,None,0,None),'not yet successful')
        self.assertEqual(task_state(n,future,None,0,past),'scheduled')
    def test_bounded_retry(self):
        self.assertEqual(retry_seconds(1),120)
        self.assertTrue(all(retry_seconds(x)<=86400 for x in range(1,31)))
        with self.assertRaises(ValueError): retry_seconds(0)
    def test_observed_percentage_and_allowlist(self):
        self.assertIsNone(proportion(0,0));self.assertEqual(proportion(2,3),66.7)
        with self.assertRaises(ValueError): proportion(4,3)
        self.assertEqual(len(set(OBSERVED_KINDS)),len(OBSERVED_KINDS))
