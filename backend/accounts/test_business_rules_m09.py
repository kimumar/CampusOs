import unittest
from .business_rules_m09 import defaults,validate,commission,achievement,campus,commercial,profit,forecast

class BusinessRulesM09(unittest.TestCase):
    def setUp(self):self.p=validate(defaults())
    def test_policy_exact_defaults(self):
        self.assertEqual(sum(commission(self.p,i) for i in range(1,25)),65000)
        self.assertEqual(sum(commission(self.p,i,True) for i in range(1,25)),190000)
        self.assertEqual(commission(self.p,6,True),25000)
        self.assertEqual(commission(self.p,12,True),40000)
    def test_milestones_incremental(self):
        for n,already,target,increment in [(24,0,0,0),(25,0,250000,250000),(50,250000,500000,250000),(100,500000,1000000,500000),(50000,250000000,500000000,250000000)]:
            result=achievement(self.p,n,already);self.assertEqual((result['entitlement_kobo'],result['increment_kobo']),(target,increment))
        self.assertEqual(achievement(self.p,25,500000)['reversal_review_kobo'],250000)
    def test_pool_exact(self):
        result=campus(self.p,100000000);self.assertEqual(result['pool_kobo'],7500000)
        self.assertEqual(result['allocations_kobo']['lead'],2250000)
        self.assertEqual(result['allocations_kobo']['media'],1312500)
        self.assertEqual(result['unallocated_kobo'],0)
    def test_vacant_slot_and_rounding(self):
        x=campus(self.p,100000001,['lead']);self.assertEqual(x['pool_kobo'],7500000);self.assertEqual(x['unallocated_kobo'],5250000)
        for n in range(1000):
            x=campus(self.p,n);self.assertEqual(sum(x['allocations_kobo'].values())+x['unallocated_kobo'],x['pool_kobo'])
    def test_commercial_profit(self):
        self.assertEqual(commercial(self.p,'sponsorship',100000000),15000000)
        self.assertEqual(profit(self.p,1000000000),{'pool_kobo':75000000,'individual_kobo':45000000,'team_kobo':30000000})
        self.assertEqual(profit(self.p,-1000000)['pool_kobo'],0)
    def test_forecast(self):
        x=forecast(self.p,1,12,7600,0,0)
        self.assertEqual(x['gross_kobo'],800000);self.assertEqual(x['net_kobo'],608000);self.assertEqual(x['campus_kobo'],45600);self.assertEqual(x['personal_kobo'],190000);self.assertEqual(x['achievement_reserve_kobo'],10000)
        y=forecast(self.p,1,1,7600,0,0);self.assertEqual(y['net_kobo']-y['personal_kobo']-y['achievement_reserve_kobo']-y['campus_kobo'],6090)
    def test_no_profit_sharing_in_loss(self):
        self.assertEqual(forecast(self.p,0,1,7600,10000,3500)['annual_pool_kobo'],0)
    def test_configuration_validation(self):
        for k,v in [('campus_share_bps',True),('campus_share_bps',10001),('intro_price_kobo',0),('intro_price_kobo',100001),('ordinary_commissions',[1.5]),('achievement_tiers',[[50,10],[25,20]]),('achievement_tiers',[[25,20],[50,10]]),('role_share_bps',{'lead':10000}),('free_session_window_days',0),('apply_session_quota',1)]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):validate(dict(self.p,**{k:v}))
        with self.assertRaises(ValueError):validate(dict(self.p,unknown=1))
    def test_defaults_isolated(self):
        self.p['ordinary_commissions'][0]=0
        self.assertEqual(defaults()['ordinary_commissions'][0],5000)
    def test_edited_figures_drive_rules(self):
        self.p['campus_share_bps']=1200;self.p['annual_profit_share_bps']=1000;self.p['ordinary_commissions']=[7000];self.p['achievement_tiers']=[[3,12345]]
        validate(self.p);self.assertEqual(campus(self.p,100000)['pool_kobo'],12000);self.assertEqual(profit(self.p,100000)['pool_kobo'],10000);self.assertEqual(commission(self.p,1),7000);self.assertEqual(achievement(self.p,3)['increment_kobo'],12345)
