import unittest
from .business_rules_m09 import defaults,validate,commission
from .provider_prices_m10_rules import google_prices,paystack_prices
from .commerce_rules_m01 import PACKAGE,PRODUCT,BASE_PLAN,INTRO_OFFER
from .commercial_collection_rules_m15 import collection_lines,refund_lines
from .promotion_rules_m15 import discount_quote,refund_credit
from .personal_policy_rules_m13 import supported_policy

class M09M15PolicySyncRules(unittest.TestCase):
    def test_feature_entitlement_matrix_is_complete_and_security_bounded(self):
        p=validate(defaults())
        self.assertEqual(p['feature_tiers']['gigs'],'paid')
        self.assertEqual(p['feature_tiers']['worklife'],'free')
        self.assertEqual(p['feature_tiers']['account'],'free')
        p['feature_tiers']['account']='paid'
        with self.assertRaises(ValueError):validate(p)
        p=defaults();p['feature_tiers']['gigs']='unpaid'
        with self.assertRaises(ValueError):validate(p)
        p=defaults();del p['feature_tiers']['worklife']
        with self.assertRaises(ValueError):validate(p)

    def test_google_catalogue_price_write_readback_contract(self):
        p=defaults()
        product={'packageName':PACKAGE,'productId':PRODUCT,'basePlans':[{'basePlanId':BASE_PLAN,'state':'ACTIVE','autoRenewingBasePlanType':{'billingPeriodDuration':'P1M'},'regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True,'price':{'currencyCode':'NGN','units':'700','nanos':0}}]}]}
        offer={'packageName':PACKAGE,'productId':PRODUCT,'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER,'state':'ACTIVE','regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True}], 'phases':[{'duration':'P1M','recurrenceCount':1,'regionalConfigs':[{'regionCode':'NG','price':{'currencyCode':'NGN','units':'300','nanos':0}}]}]}
        self.assertTrue(google_prices(product,offer,p)['matches'])
        product['basePlans'][0]['regionalConfigs'][0]['price']['units']='1200'
        self.assertFalse(google_prices(product,offer,p)['matches'])
        p['monthly_price_kobo']=120000
        self.assertTrue(google_prices(product,offer,p)['matches'])

    def test_paystack_catalogue_uses_current_plan_amount(self):
        p=defaults();plan={'plan_code':'PLN_test','amount':70000,'currency':'NGN','interval':'monthly'}
        self.assertTrue(paystack_prices(plan,'PLN_test',p)['matches'])
        p['monthly_price_kobo']=120000
        self.assertFalse(paystack_prices(plan,'PLN_test',p)['matches'])

    def test_personal_commission_never_exceeds_dynamic_period_price(self):
        p=defaults();p['intro_price_kobo']=9000
        with self.assertRaises(ValueError):supported_policy(p)
        p=defaults();p['monthly_price_kobo']=120000
        self.assertEqual(commission(validate(p),1),5000)
        p=defaults();p['monthly_price_kobo']=100050
        with self.assertRaises(ValueError):validate(p)
        p=defaults();p['monthly_price_kobo']=120000
        self.assertEqual(supported_policy(p)['monthly_price_kobo'],120000)

    def test_commercial_commission_uses_net_after_tax_and_cost(self):
        commission_kobo,lines=collection_lines(100000,1500,70000)
        self.assertEqual(commission_kobo,10500)
        self.assertEqual(lines[0],('bank',100000,0))
        with self.assertRaises(ValueError):collection_lines(100000,1500,100001)

    def test_promotion_rounds_to_whole_naira_and_caps_budget(self):
        q=discount_quote(30000,1000,0,5000)
        self.assertEqual(q,{'base_amount_kobo':30000,'discount_kobo':3000,'charged_amount_kobo':27000})
        with self.assertRaises(ValueError):discount_quote(30000,10000,0,5000)
        with self.assertRaises(ValueError):discount_quote(30000,0,25000,25000)
        self.assertEqual(refund_credit(30000,3000,15000,0),(1500,1500))
        self.assertEqual(refund_credit(30000,3000,30000,1500),(1500,3000))

    def test_commercial_refund_reversal_is_cumulative(self):
        amount,lines=refund_lines(100000,10500,0,0,33333)
        self.assertEqual(amount,3499)
        amount2,_=refund_lines(100000,10500,33333,amount,66667)
        self.assertEqual(amount+amount2,10500)

if __name__=='__main__':unittest.main()
