import unittest
from datetime import datetime,timedelta,timezone
from .personal_policy_rules_m13 import supported_policy,chronological_periods,amount_for
from .business_rules_m09 import defaults
from .payout_destination_m01 import remaining_commission

class R6Rules(unittest.TestCase):
    def test_totals(self):
        p=defaults()
        self.assertEqual(sum(amount_for(p,'ordinary',n) for n in range(1,13)),65000)
        self.assertEqual(sum(amount_for(p,'ambassador',n) for n in range(1,13)),190000)
    def test_versioned_edit(self):
        p=defaults();p['ordinary_commissions']=[10000,25000];p['retention_rewards']=[[6,25000]]
        self.assertEqual(amount_for(p,'ordinary',2),25000)
        self.assertEqual(amount_for(p,'ambassador',6),35000)
        self.assertEqual(amount_for(defaults(),'ordinary',2),20000)
    def test_dynamic_provider_price_and_cost_bounds(self):
        p=defaults();p['monthly_price_kobo']=120000
        self.assertEqual(supported_policy(p)['monthly_price_kobo'],120000)
        p=defaults();p['intro_enabled']=False
        self.assertFalse(supported_policy(p)['intro_enabled'])
        for key,value in [('ordinary_commissions',[30001]),('retention_rewards',[[1,30000]])]:
            p=defaults();p[key]=value
            with self.assertRaises(ValueError):supported_policy(p)
    def rows(self):
        now=datetime(2026,1,1,tzinfo=timezone.utc);a=now+timedelta(days=31);b=a+timedelta(days=28)
        return now,[('google',1,a,b,100000),('paystack',1,now,a,30000)]
    def test_cross_provider(self):
        now,rows=self.rows();self.assertEqual(chronological_periods(rows,now),{('paystack',1):1,('google',1):2})
    def test_ambiguous(self):
        now,rows=self.rows()
        for invalid in [rows+rows,[(rows[0][0],1,now,rows[0][3],100000),rows[1]], [('paystack',1,None,rows[1][3],30000)], [('paystack',1,now,rows[1][3],0)]]:
            with self.assertRaises(ValueError):chronological_periods(invalid,now)
        self.assertEqual(chronological_periods([rows[0]],now),{('google',1):1})
        with self.assertRaises(ValueError):chronological_periods(rows,now+timedelta(seconds=1))
    def test_refund_reuses_existing_proportional_rule(self):
        amount=amount_for(defaults(),'ambassador',12)
        self.assertEqual(amount,40000)
        self.assertEqual(remaining_commission(amount,100000,50000),20000)
        self.assertEqual(remaining_commission(amount,100000,100000),0)
