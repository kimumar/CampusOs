import unittest
from scripts.benchmark_capacity_r343 import scenario
class CurrentCapacity(unittest.TestCase):
    def test_current_and_inactive_separated(self):
        a=scenario(5,2,1,200,paid_daily=20,free_daily=1,safe_seconds=86400,peak=20)
        b=scenario(5,2,1,200,paid_daily=20,free_daily=1,safe_seconds=86400,peak=20,profile='intended_inactive')
        self.assertEqual((a['paid_daily_requested'],a['paid_daily_quota_eligible_upper_bound'],a['plus_logical_daily_ceiling'],a['paid_monthly_30_day_upper_bound']),(160,80,1200,1600))
        self.assertEqual((b['paid_daily_quota_eligible_upper_bound'],b['plus_logical_daily_ceiling'],b['paid_monthly_30_day_upper_bound']),(40,4000,800))
        for x in (a,b):
            self.assertEqual((x['free_daily_requested'],x['free_daily_reserved'],x['free_daily_unserved']),(200,0,200));self.assertFalse(x['activation']);self.assertFalse(x['actual_host_measured']);self.assertEqual(x['peak_rejected_lower_bound'],15)
    def test_shared_capacity_and_zero_demand(self):
        a=scenario(150,25,25,0,paid_daily=10,free_daily=0,safe_seconds=86400,peak=1)
        self.assertEqual((a['paid_daily_reserved_upper_bound'],a['reserved_seconds']),(720,86400))
        z=scenario(0,0,0,0,paid_daily=0,free_daily=0,safe_seconds=1,peak=0);self.assertEqual(z['peak_active_upper_bound'],0);self.assertEqual(z['paid_monthly_30_day_upper_bound'],0)
    def test_invalid_input(self):
        for args in ((True,0,0,0),(-1,0,0,0),(100001,0,0,0)):
            with self.assertRaises(ValueError):scenario(*args,paid_daily=1,free_daily=0,safe_seconds=120,peak=0)
        with self.assertRaises(ValueError):scenario(1,0,0,0,paid_daily=1,free_daily=0,safe_seconds=0,peak=0)
if __name__=='__main__':unittest.main()
