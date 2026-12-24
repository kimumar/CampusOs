import unittest
from pathlib import Path
from accounts.infra_reconcile_rules_r112 import reconcile,settlement_keys
from accounts.infra_reservation_rules_r97 import projected_admission
from accounts.provider_credit_rules_r94 import CAPS,valid_policy
ROOT=Path(__file__).resolve().parents[1]
class M5Rules(unittest.TestCase):
    def test_disjoint_actual_and_ledger(self):
        self.assertFalse(reconcile(300000,0,0,0,250000,0,0,0,0)['admission_allowed'])
    def test_explicit_overlap_once(self):
        r=reconcile(300000,10000,0,300000,250000,250000,0,0,0)
        self.assertEqual(r['exposure_kobo'],310000)
    def test_matched_settlement_once_and_unmatched_retained(self):
        r=reconcile(100000,0,0,100000,0,0,50000,120000,100000)
        self.assertEqual(r['exposure_kobo'],170000)
        self.assertEqual(r['unmatched_settled_kobo'],20000)
    def test_future_projection_and_reserve(self):
        r=reconcile(100000,0,0,450000,20000,0,30000,0,0)
        self.assertEqual(r['projected_kobo'],500000)
        self.assertFalse(projected_admission(r,1))
    def test_invalid_overlap_and_types(self):
        for args in ((1,0,0,0,1,2,0,0,0),(1,0,0,0,0,0,0,0,1),(1,0,0,0,0,0,0,2,2),(True,0,0,0,0,0,0,0,0),(0,0,0,0,-1,0,0,0,0)):
            with self.assertRaises(ValueError):reconcile(*args)
    def test_settlement_key_validation(self):
        self.assertEqual(settlement_keys(['b','a']),['a','b'])
        for keys in (['a','a'],['a b'],['a'*81],'a',['a']*1001):
            with self.assertRaises(ValueError):settlement_keys(keys)
    def test_optional_notifications_have_bounded_allowance(self):
        for name in ('fcm_wake','renewal_mail'):
            d,m=CAPS[name]; self.assertTrue(valid_policy(name,d,m,'zero charge evidence',True))
            self.assertFalse(valid_policy(name,d,m,'zero charge evidence',False))
    def test_source_contracts(self):
        src=lambda p:(ROOT/p).read_text()
        push=src('backend/cwic/push054.py');self.assertLess(push.index("reserve('fcm_wake')"),push.index('if send(endpoint.token'))
        mail=src('backend/accounts/management/commands/send_subscription_reminders.py');self.assertLess(mail.index("reserve('renewal_mail')"),mail.index('delivered=send_mail'))
        shared=src('backend/cwic/shared_source055n.py');self.assertIn('if scope is not None:\n            from accounts.optional_cost_r98',shared)
        owner=src('backend/accounts/infra_owner_r112.py');self.assertIn('if not fresh(request)',owner);self.assertIn('@csrf_protect',owner)
        self.assertNotIn('require_optional_budget',src('backend/accounts/brevo_mail.py'))
    def test_legacy_snapshot_requires_review(self):
        self.assertIn('New reconciled evidence required',(ROOT/'backend/accounts/infra_budget_r96.py').read_text())
