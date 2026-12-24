import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from .sponsorship_rules_m05 import contract_total, monthly_end, funding_lines, can_allocate
from cwic.subscription_rules055i import snapshot, FREE, PREMIUM, PAID_ONLY
from cwic.trust_lifecycle055f import changed_fields

class SponsorRulesM05(unittest.TestCase):
    now=datetime(2026,1,31,12,tzinfo=timezone.utc)
    def test_exact_contract(self):
        self.assertEqual(contract_total(10,75000),750000)
        for seats,price in [(0,75000),(1001,1),(True,1),(1,0),(1,True),(1,1.1)]:
            with self.assertRaises(ValueError):contract_total(seats,price)
    def test_calendar_month(self):
        self.assertEqual(monthly_end(self.now),datetime(2026,2,28,12,tzinfo=timezone.utc))
        self.assertEqual(monthly_end(self.now.replace(month=12)),datetime(2027,1,31,12,tzinfo=timezone.utc))
        with self.assertRaises(ValueError):monthly_end(self.now.replace(tzinfo=None))
    def test_funding(self):
        self.assertEqual(funding_lines(100,100),[('bank',100,0),('deferred_revenue',0,100)])
        for received in (99,101,0,-100,100.0,True):
            with self.assertRaises(ValueError):funding_lines(100,received)
    def test_allocation_guards(self):
        args=dict(active=True,verified=True,staff=False,scope_matches=True,starts=self.now,ends=monthly_end(self.now),now=self.now,used=0,capacity=1,other_access=False,unresolved=False)
        self.assertTrue(can_allocate(**args))
        for key,value in [('active',False),('verified',False),('staff',True),('scope_matches',False),('starts',self.now+timedelta(seconds=1)),('ends',self.now),('used',1),('used',True),('other_access',True),('unresolved',True)]:
            self.assertFalse(can_allocate(**(args|{key:value})),key)
    def user(self,**kw):
        return SimpleNamespace(**(dict(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,paid_until=None,google_paid_until=None,complimentary_until=None,sponsored_until=None,trial_expires_at=None,trial_started_at=None,trial_duration_days=3)|kw))
    def test_sponsored_entitlement_and_expiry(self):
        end=monthly_end(self.now);u=self.user(sponsored_until=end)
        x=snapshot(u,self.now);self.assertEqual(x['state'],'sponsored');self.assertEqual(x['expires_at'],end)
        self.assertEqual({k for k,v in x['features'].items() if v},FREE|PREMIUM|PAID_ONLY)
        self.assertEqual({k for k,v in snapshot(u,end)['features'].items() if v},FREE)
    def test_existing_rights_preserved(self):
        end=monthly_end(self.now);u=self.user(sponsored_until=end,paid_until=end+timedelta(days=1))
        self.assertEqual(snapshot(u,self.now)['expires_at'],u.paid_until)
        u.sponsored_until=None;self.assertTrue(snapshot(u,self.now)['paid_access'])
        u.paid_until=None;u.complimentary_lifetime=True;self.assertEqual(snapshot(u,self.now)['state'],'lifetime')
    def test_trust_invalidation(self):
        self.assertEqual(changed_fields({'sponsored_until':None},{'sponsored_until':self.now}),frozenset({'sponsored_until'}))

class PartialUnusedReturnTests(unittest.TestCase):
    def test_partial_return_exact_limit(self):
        from .sponsorship_rules_m05 import unused_partial_return_lines
        self.assertEqual(unused_partial_return_lines(1000,300,-700),[('deferred_revenue',700,0),('bank',0,700)])
    def test_partial_return_overrun_or_credit_rejected(self):
        from .sponsorship_rules_m05 import unused_partial_return_lines
        for vals in [(1000,300,-701),(1000,1000,-1),(1000,0,10),(1000,0,0)]:
            with self.assertRaises(ValueError):unused_partial_return_lines(*vals)
