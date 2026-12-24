import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from accounts.throttle_rules_r95 import bucket, rolling_key, rolling
from campus_pulse.delta_rules_r95 import action, counts

class GroupAR95(unittest.TestCase):
    def test_password_fixed_window(self):
        a,expiry,remaining=bucket('test-secret','email@example.invalid',3599.2,3600)
        self.assertEqual(remaining,1);self.assertEqual(expiry.timestamp(),3600)
        self.assertNotIn('email',a)
        self.assertNotEqual(a,bucket('test-secret','email@example.invalid',3600,3600)[0])
        self.assertNotEqual(a,bucket('other-secret','email@example.invalid',3599.2,3600)[0])
    def test_rolling_strict_boundary(self):
        allow,h,_=rolling([],59,60,2);self.assertTrue(allow)
        allow,h,_=rolling(h,59.9,60,2);self.assertTrue(allow)
        allow,rejected,wait=rolling(h,60,60,2);self.assertFalse(allow);self.assertEqual(rejected,h);self.assertEqual(wait,59)
        allow,h,_=rolling(h,119,60,2);self.assertTrue(allow);self.assertEqual(h,[59.9,119])
    def test_rolling_corrupt_and_isolated(self):
        for history in ([float('nan')],[-1],['1'],[True]):
            with self.assertRaises(ValueError):rolling(history,100,60,2)
        self.assertNotEqual(rolling_key('secret','login',60),rolling_key('secret','refresh',60))
        self.assertNotEqual(rolling_key('secret','login',60),bucket('secret','login',100,60)[0])
    def test_aggregate_replay_and_conflict(self):
        self.assertEqual(action(None,None,(3,1)),'write')
        self.assertEqual(action((3,1),None,(3,1)),'unchanged')
        self.assertEqual(action((3,2),(3,1),(3,3)),'conflict')
        self.assertEqual(action((3,1),(3,1),(3,2)),'write')
        self.assertEqual(action((3,2),None,(3,1)),'conflict')
    def test_counts_reject_invalid_values(self):
        for value in ({'assigned':3,'completed':4},{'assigned':True,'completed':0},{'assigned':3,'completed':1,'private':'x'},None):
            with self.assertRaises(ValueError):counts(value)
        self.assertEqual(counts({'assigned':3,'completed':2}),(3,2))
    def test_integration(self):
        read=lambda p:(ROOT/p).read_text()
        self.assertIn('reserve_sliding(key, self.timer()',read('backend/accounts/auth_throttles.py'))
        self.assertIn('count__lt=limit',read('backend/accounts/throttle_store_r95.py'))
        self.assertIn('select_for_update().get(pk=request.user.pk)',read('backend/campus_pulse/views.py'))
        self.assertIn('await AuthApi.progressDeltaR96(',read('mobile/lib/services/progress_delta_r96.dart'))
        self.assertIn('ProgressDeltaR96.sync(owner,generation)',read('mobile/lib/services/cloud_sync.dart'))
        self.assertIn('AcademicRefreshQueueR95(_current, _refresh)',read('mobile/lib/services/academic_change056.dart'))
        self.assertIn('progressConflict',read('mobile/lib/screens/home_screen.dart'))
