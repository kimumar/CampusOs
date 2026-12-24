import unittest
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from .ambassador_lifecycle_rules_m12 import next_state
from .evidence_rules_m13 import chronological,exact_batch_net
from cwic.subscription_rules055i import snapshot
from cwic.trust_lifecycle055f import changed_fields

class LifecycleEvidenceRules(unittest.TestCase):
    now=datetime(2026,12,7,tzinfo=timezone.utc)
    def test_activate_and_renew(self):
        end=self.now+timedelta(days=30)
        for state,action in [('accepted','activate'),('active','renew'),('suspended','reinstate')]:self.assertEqual(next_state(state,action,self.now,end),'active')
    def test_no_bypass(self):
        for state in ['invited','ended','active']:
            with self.assertRaises(ValueError):next_state(state,'activate',self.now,self.now+timedelta(days=1))
        for end in [None,self.now,self.now+timedelta(days=366),self.now.replace(tzinfo=None)]:
            with self.assertRaises(ValueError):next_state('accepted','activate',self.now,end)
    def test_revoke_and_suspend(self):
        self.assertEqual(next_state('active','suspend',self.now),'suspended');self.assertEqual(next_state('suspended','end',self.now),'ended')
    def test_independent_entitlement(self):
        end=self.now+timedelta(days=30);paid=self.now+timedelta(days=2)
        u=SimpleNamespace(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,paid_until=paid,google_paid_until=None,complimentary_until=None,ambassador_until=end,trial_expires_at=None,trial_started_at=None,trial_duration_days=3)
        self.assertEqual(snapshot(u,self.now)['state'],'complimentary');self.assertEqual(snapshot(u,self.now)['expires_at'],end)
        u.ambassador_until=None;self.assertEqual(snapshot(u,self.now)['state'],'paid');self.assertEqual(snapshot(u,self.now)['expires_at'],paid)
        self.assertEqual(changed_fields({'ambassador_until':end},{'ambassador_until':None}),frozenset({'ambassador_until'}))
    def test_exact_evidence(self):
        self.assertTrue(exact_batch_net('paystack',1,30000,29500));self.assertTrue(exact_batch_net('paystack',2,60000,60000));self.assertTrue(exact_batch_net('google',2,60000,55000))
        with self.assertRaises(ValueError):exact_batch_net('paystack',2,60000,55000)
    def row(self,provider,i,offset):
        return dict(provider=provider,source_id=i,service_start=self.now+timedelta(days=offset),service_end=self.now+timedelta(days=offset+30),bank_at=self.now+timedelta(days=offset+2),gross_kobo=30000,net_kobo=25000)
    def test_provider_switch_ordering(self):
        a,b=self.row('paystack',1,0),self.row('google',1,30);self.assertEqual([r['provider'] for r in chronological([b,a])],['paystack','google'])
    def test_duplicate_and_overlap(self):
        a=self.row('paystack',1,0)
        for rows in [[a,a],[a,self.row('google',1,29)]]:
            with self.assertRaises(ValueError):chronological(rows)
