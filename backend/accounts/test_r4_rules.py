import unittest
from datetime import datetime,timedelta,timezone
from .attribution_rules_m13 import binding_terms,complete_history,planned_personal
from .business_rules_m09 import defaults
from .withdrawal_rules_m01 import require_amount,balances

class R4Rules(unittest.TestCase):
    now=datetime(2026,12,7,tzinfo=timezone.utc)
    def bind(self,**kw):
        values=dict(active=True,verified=True,service_until=self.now+timedelta(days=1),at=self.now,accepted_at=self.now-timedelta(days=2),activated_at=self.now-timedelta(days=1));values.update(kw);return binding_terms(defaults(),**values)
    def test_active_snapshot(self):
        kind,p=self.bind();self.assertEqual(kind,'ambassador');self.assertEqual(sum(planned_personal(p,kind,i) for i in range(1,13)),190000)
    def test_inactive_and_future(self):
        for kw in [dict(active=False),dict(verified=False),dict(service_until=self.now),dict(accepted_at=None),dict(activated_at=self.now+timedelta(days=1))]:
            kind,p=self.bind(**kw);self.assertEqual(kind,'ordinary');self.assertEqual(sum(planned_personal(p,kind,i) for i in range(1,13)),65000)
    def test_copy(self):
        p=defaults();kind,config=binding_terms(p,active=True,verified=True,service_until=self.now+timedelta(days=1),at=self.now,accepted_at=self.now,activated_at=self.now);p['ambassador_commissions'][0]=1;self.assertEqual(planned_personal(config,kind,1),5000)
    def row(self,provider,i,n):return dict(provider=provider,source_id=i,service_start=self.now+timedelta(days=n),service_end=self.now+timedelta(days=n+30),bank_at=self.now+timedelta(days=n+2),gross_kobo=30000,net_kobo=27000)
    def test_complete_history(self):
        p=self.row('paystack',1,0);g=self.row('google',2,30);self.assertEqual([r['evidence_ordinal'] for r in complete_history([('paystack',1),('google',2)],[g,p])],[1,2])
    def test_incomplete_or_duplicate_history(self):
        p=self.row('paystack',1,0);g=self.row('google',2,30)
        for expected,rows in [([],[]),([('paystack',1),('google',2)],[p]),([('paystack',1)],[p,g]),([('paystack',1),('paystack',1)],[p]),([('paystack',1)],[p,p])]:
            with self.assertRaises(ValueError):complete_history(expected,rows)
    def test_dynamic_withdrawal_minimum(self):
        self.assertEqual(require_amount(50000,50000,50000),50000);self.assertEqual(balances(50000,0,0,0,50000)['minimum_payout_kobo'],50000)
        with self.assertRaises(ValueError):require_amount(99999,200000)
        with self.assertRaises(ValueError):require_amount(100000,200000,150000)
    def test_invalid_minimum(self):
        for x in [0,-1,True,1.0,1000000001]:
            with self.assertRaises(ValueError):require_amount(100000,200000,x)
    def test_overdraw_unchanged(self):
        with self.assertRaises(ValueError):require_amount(50001,50000,50000)
