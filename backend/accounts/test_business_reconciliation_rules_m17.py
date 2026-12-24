import unittest
from .business_rules_m09 import defaults
from .business_reconciliation_rules_m17 import allocate_net,compare_prices

class ReconciliationRules(unittest.TestCase):
    def test_rounding_exact(self):
        self.assertEqual(allocate_net([(3,100),(2,100),(1,100)],101),{1:34,2:34,3:33})
    def test_proportional(self):
        self.assertEqual(allocate_net([(1,30000),(2,100000)],98800),{1:22800,2:76000})
    def test_order_independent(self):
        rows=[(4,7),(2,13),(8,91)]
        self.assertEqual(allocate_net(rows,81),allocate_net(rows[::-1],81))
    def test_duplicate(self):
        with self.assertRaises(ValueError):allocate_net([(1,3),(1,9)],10)
    def test_overallocated(self):
        with self.assertRaises(ValueError):allocate_net([(1,3)],4)
    def test_bool_rejected(self):
        with self.assertRaises(ValueError):allocate_net([(True,3)],1)
    def test_price_drift(self):
        p=defaults();p['monthly_price_kobo']=125000
        r=compare_prices(p,30000,100000,True)
        self.assertEqual(r['different_fields'],['monthly_price_kobo']);self.assertFalse(r['provider_verified'])
    def test_existing_guard(self):
        self.assertFalse(compare_prices(defaults(),30000,120000,True)['existing_fixed_google_guard_matches'])
