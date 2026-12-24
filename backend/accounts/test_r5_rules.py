import unittest
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from .business_rules_m09 import defaults
from .roster_rules_m12 import close_boundary,roster_change
from .commercial_collection_rules_m15 import collection_lines,refund_lines
from .provider_prices_m10_rules import google_prices,paystack_prices
from .commerce_rules_m01 import PACKAGE,PRODUCT,BASE_PLAN,INTRO_OFFER
from cwic.finance_rules053 import summarize
from cwic.finance_rules055k import cash_flow

class R5Rules(unittest.TestCase):
    def test_service_boundary(self):
        now=datetime.now(timezone.utc);expiry=now+timedelta(days=1)
        self.assertEqual(close_boundary(now,expiry,now+timedelta(days=2)),expiry)
        self.assertEqual(close_boundary(now,expiry,now),now)
        with self.assertRaises(ValueError):close_boundary(now,expiry,now-timedelta(seconds=1))
    def test_roster_identity(self):
        self.assertTrue(roster_change('transfer',1,1,2,3,'lead','lead'))
        self.assertTrue(roster_change('replacement',1,2,2,2,'lead','lead'))
        for args in [('transfer',1,2,2,3,'lead','lead'),('transfer',1,1,2,2,'lead','lead'),('replacement',1,2,2,3,'lead','lead'),('replacement',1,1,2,2,'lead','lead')]:
            with self.assertRaises(ValueError):roster_change(*args)
    def test_commercial_journal(self):
        reward,lines=collection_lines(100000000,1500)
        self.assertEqual(reward,15000000)
        report=summarize(lines);self.assertTrue(report['balanced']);self.assertEqual(report['surplus_kobo'],85000000);self.assertEqual(report['liabilities_kobo'],15000000);self.assertEqual(report['unclassified_accounts'],[])
        self.assertEqual(cash_flow([lines])['operating_in_kobo'],100000000)
    def test_refund_rounding(self):
        prior=prior_reward=0;gross=100003;reward,_=collection_lines(gross,1500)
        for part in (1,9,333,99660):
            reverse,lines=refund_lines(gross,reward,prior,prior_reward,part)
            self.assertTrue(summarize(lines)['balanced']);self.assertEqual(cash_flow([lines])['operating_out_kobo'],part)
            prior+=part;prior_reward+=reverse
        self.assertEqual(prior,gross);self.assertEqual(prior_reward,reward)
    def test_refund_reject(self):
        for args in [(100,15,0,0,101),(100,15,50,0,1),(100,150,0,0,1),(100,15,0,0,0)]:
            with self.assertRaises(ValueError):refund_lines(*args)
    def products(self):
        def money(n):return {'currencyCode':'NGN','units':str(n)}
        base={'basePlanId':BASE_PLAN,'state':'ACTIVE','autoRenewingBasePlanType':{'billingPeriodDuration':'P1M'},'regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True,'price':money(700)}]}
        offer={'packageName':PACKAGE,'productId':PRODUCT,'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER,'state':'ACTIVE','regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True}],'phases':[{'duration':'P1M','recurrenceCount':1,'regionalConfigs':[{'regionCode':'NG','price':money(300)}]}]}
        return {'packageName':PACKAGE,'productId':PRODUCT,'basePlans':[base]},offer
    def test_google_catalogue(self):
        product,offer=self.products();self.assertTrue(google_prices(product,offer,defaults())['matches'])
        p=defaults();p['monthly_price_kobo']=120000;self.assertFalse(google_prices(product,offer,p)['matches'])
        offer['state']='INACTIVE';p=defaults();p['intro_enabled']=False;self.assertTrue(google_prices(product,offer,p)['matches'])
    def test_google_catalogue_reject(self):
        for field,val in [('state','DRAFT'),('autoRenewingBasePlanType',{'billingPeriodDuration':'P3M'}),('regionalConfigs',[])]:
            product,offer=self.products();product['basePlans'][0][field]=val
            with self.assertRaises(ValueError):google_prices(product,offer,defaults())
        product,offer=self.products();offer['phases'][0]['recurrenceCount']=2
        with self.assertRaises(ValueError):google_prices(product,offer,defaults())
    def test_paystack_catalogue(self):
        data={'plan_code':'PLN_abc','amount':70000,'currency':'NGN','interval':'monthly'}
        self.assertTrue(paystack_prices(data,'PLN_abc',defaults())['matches'])
        p=defaults();p['monthly_price_kobo']=120000;self.assertFalse(paystack_prices(data,'PLN_abc',p)['matches'])
        data['amount']=True
        with self.assertRaises(ValueError):paystack_prices(data,'PLN_abc',p)
