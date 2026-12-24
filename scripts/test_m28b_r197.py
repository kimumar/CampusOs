"""Portable lifecycle rules; ORM acceptance is a separate registered test."""
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from cwic.entitlement_reconcile_rules056 import continuous_recorded_end as end
from cwic.test_entitlement_consumer_inventory_r193 import user
from cwic.subscription_rules055i import snapshot
N=datetime(2026,12,13,tzinfo=timezone.utc)
def t(n):return N+timedelta(days=n)
class Lifecycle(unittest.TestCase):
    def test_ambiguous_no_coverage(self):self.assertIsNone(end(t(10),N,[]))
    def test_future_does_not_grant_today(self):self.assertIsNone(end(t(10),N,[(t(1),t(10))]))
    def test_independent_continuous_cover(self):self.assertEqual(end(t(10),N,[(t(1),t(4)),(t(-1),t(1)),(t(3),t(7))]),t(7))
    def test_gap(self):self.assertEqual(end(t(10),N,[(t(-1),t(1)),(t(2),t(10))]),t(1))
    def test_no_extension(self):self.assertEqual(end(t(2),N,[(t(-1),t(10))]),t(2))
    def test_malformed(self):self.assertIsNone(end(t(2),N,[(t(-1),None)]))
    def test_expired_at_exact_boundary(self):self.assertIsNone(end(N,N,[(t(-1),t(10))]))
    def test_invalid_clock(self):self.assertIsNone(end(t(2),N.replace(tzinfo=None),[(t(-1),t(10))]))
    def test_legacy_paid_no_refund_keeps_rights(self):self.assertTrue(snapshot(user(paid_until=t(2)),N)['paid_access'])
    def test_lifetime_and_sponsored_parity(self):
        self.assertEqual(snapshot(user(complimentary_lifetime=True),N)['features'],snapshot(user(sponsored_until=t(1)),N)['features'])
    def test_lifetime_invalid_account(self):self.assertFalse(snapshot(user(complimentary_lifetime=True,is_active=False),N)['paid_access'])
    def test_exact_sponsor_cutoff(self):self.assertFalse(snapshot(user(sponsored_until=N),N)['paid_access'])
class Wiring(unittest.TestCase):
    def test_shared_sponsor_predicate(self):
        root=Path(__file__).resolve().parents[1]
        self.assertIn('expiry=funded_end(user,now,require_current_membership=False)',(root/'backend/accounts/sponsorship_m05.py').read_text())
        self.assertIn('end = funded_end(user, now)',(root/'backend/accounts/sponsored_access_r100.py').read_text())
    def test_refund_conflict_uses_positive_coverage(self):
        root=Path(__file__).resolve().parents[1]
        self.assertIn('return continuous_recorded_end(projected,now,surviving)',(root/'backend/cwic/entitlement_reconcile056.py').read_text())
