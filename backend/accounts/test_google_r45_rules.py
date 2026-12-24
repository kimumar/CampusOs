"""Focused Google-only regression tests: synthetic values, no provider calls."""
import copy
import unittest
from datetime import datetime, timezone
from .commerce_rules_m01 import PACKAGE,PRODUCT,BASE_PLAN,INTRO_OFFER,token_digest,parse_google
from .google_promotion_rules_r45 import catalogue_price,amounts,capacity,refund_target,checkout_identity
from .google_order_rules_m01 import observe_order,observe_promotion_order
from .google_netted_rules_r45 import settlement_posting
from .google_tax_evidence_r45 import tax_breakdown
from cwic.policy import balanced_posting


def ngn(value):return {'currencyCode':'NGN','units':str(value)}


class NettedGoogleR45(unittest.TestCase):
    def test_positive_net_payout_with_prior_principal(self):
        lines,total=settlement_posting([(1,59500)],70000,38500,[(2,21000)])
        self.assertEqual(total,21000);self.assertEqual(balanced_posting(lines),70000)
        self.assertIn(('provider_clearing',21000,0),lines)
        self.assertIn(('processing_expense',10500,0),lines)
    def test_multi_order_and_multiple_refunds(self):
        lines,total=settlement_posting([(1,59500),(2,25500)],100000,55000,[(3,10000),(4,20000)])
        self.assertEqual(total,30000);self.assertEqual(balanced_posting(lines),100000)
    def test_zero_deduction_compatibility(self):
        self.assertEqual(settlement_posting([(1,59500)],70000,59500,[]),([('bank',59500,0),('provider_clearing',0,70000),('processing_expense',10500,0)],0))
    def test_wrong_payout_duplicate_and_invalid_refund_rejected(self):
        for credit,items in ((38000,[(2,21000)]),(39500,[(2,10000),(2,10000)]),(59501,[]),(59500,[(2,0)]),(59500,[(2,-1)]),(0,[(2,59500)])):
            with self.subTest(credit=credit,items=items),self.assertRaises(ValueError):settlement_posting([(1,59500)],70000,credit,items)


class PromotionGoogleR45(unittest.TestCase):
    def setUp(self):
        self.row={'packageName':PACKAGE,'productId':PRODUCT,'basePlanId':BASE_PLAN,'offerId':'returning-400','state':'ACTIVE','targeting':{},'regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True}],'phases':[{'duration':'P1M','recurrenceCount':1,'regionalConfigs':[{'regionCode':'NG','price':ngn(400)}]}]}
        self.terms={'offer':'returning-400','base_kobo':70000,'charged_kobo':40000,'discount_kobo':30000,'budget_kobo':60000,'max_redemptions':3,'max_per_user':1}
        self.oid='GPA.1234-1234-1234-12345';self.token='fixture-token'
        self.order={'orderId':self.oid,'purchaseToken':self.token,'state':'PROCESSED','total':ngn(400),'tax':ngn(0),'developerRevenueInBuyerCurrency':ngn(340),'lastEventTime':'2026-12-06T00:00:00Z','lineItems':[{'productId':PRODUCT,'subscriptionDetails':{'basePlanId':BASE_PLAN,'offerId':'returning-400','offerPhaseDetails':{'introductoryPriceDetails':{}},'servicePeriodStartTime':'2026-12-06T00:00:00Z','servicePeriodEndTime':'2027-01-06T00:00:00Z'}}]}
    def test_catalogue(self):self.assertEqual(catalogue_price(self.row,'returning-400'),40000)
    def test_ineligible_catalogue(self):
        for changes in ({'targeting':{'acquisitionRule':{}}},{'state':'INACTIVE'},{'regionalConfigs':self.row['regionalConfigs']+[{'regionCode':'US','newSubscriberAvailability':True}]},{'otherRegionsConfig':{'newSubscriberAvailability':True}}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):catalogue_price(dict(self.row,**changes),'returning-400')
        with self.assertRaises(ValueError):catalogue_price(self.row,INTRO_OFFER)
    def test_budget_and_per_user(self):
        self.assertEqual(amounts(70000,40000,60000,3,1),30000)
        self.assertTrue(capacity(self.terms,[], 'a'))
        self.assertFalse(capacity(self.terms,[('a','open',30000)],'a'))
        self.assertFalse(capacity(self.terms,[('a','open',30000),('b','consumed',30000)],'c'))
        self.assertTrue(capacity(self.terms,[('a','consumed',15000),('b','cancelled',0)],'c'))
        self.assertFalse(capacity(self.terms,[('a','consumed',0)],'a'))
        with self.assertRaises(ValueError):capacity(self.terms,[('a','cancelled',1)],'b')
        with self.assertRaises(ValueError):amounts(70000,40000,29999,3,1)
    def test_discount_refund_cumulative(self):
        self.assertEqual(refund_target(self.terms,20000,0),(15000,15000))
        self.assertEqual(refund_target(self.terms,20000,15000),(0,15000))
        self.assertEqual(refund_target(self.terms,40000,15000),(15000,30000))
        with self.assertRaises(ValueError):refund_target(self.terms,10000,15000)
    def test_exact_paid_promo_never_ordinary_intro(self):
        out,discounted=observe_promotion_order(self.order,order_id=self.oid,digest=token_digest(self.token),quote=self.terms)
        self.assertTrue(discounted);self.assertFalse(out['intro']);self.assertEqual(out['amount_kobo'],40000)
        with self.assertRaises(ValueError):observe_order(self.order,order_id=self.oid,digest=token_digest(self.token))
        with self.assertRaises(ValueError):observe_promotion_order(self.order,order_id=self.oid,digest=token_digest(self.token),quote=dict(self.terms,charged_kobo=30000))
    def test_recurring_phase_separate(self):
        self.order['total']=ngn(700);self.order['lineItems'][0]['subscriptionDetails']['offerPhaseDetails']={'baseDetails':{}}
        out,discounted=observe_promotion_order(self.order,order_id=self.oid,digest=token_digest(self.token),quote=self.terms)
        self.assertFalse(discounted);self.assertEqual(out['amount_kobo'],70000)
    def test_unreserved_v2_offer_rejected(self):
        data={'externalAccountIdentifiers':{'obfuscatedExternalAccountId':'binding'},'subscriptionState':'SUBSCRIPTION_STATE_ACTIVE','lineItems':[{'productId':PRODUCT,'offerDetails':{'basePlanId':BASE_PLAN,'offerId':'returning-400'},'autoRenewingPlan':{},'expiryTime':'2027-01-06T00:00:00Z','latestSuccessfulOrderId':self.oid}]}
        now=datetime(2026,12,7,tzinfo=timezone.utc)
        with self.assertRaises(ValueError):parse_google(data,'binding',intro_allowed=True,now=now)
        result=parse_google(data,'binding',intro_allowed=False,now=now,promotion_offer='returning-400')
        self.assertTrue(result['access']);self.assertFalse(result['intro'])
    def test_checkout_identity_stale_price(self):
        status={'offer':'returning-400','offer_price_kobo':40000,'promotion_campaign_id':1,'intro_price_kobo':30000,'monthly_price_kobo':70000,'enabled':True}
        self.assertNotEqual(checkout_identity(status),checkout_identity(dict(status,offer_price_kobo=41000)))
        self.assertEqual(len(checkout_identity(status)),5)


class GoogleTaxR45(unittest.TestCase):
    def setUp(self):
        self.raw={'lineItems':[{'total':ngn(700)}],'total':ngn(700),'orderHistory':{}}
        self.parsed={'amount_kobo':70000,'refund_kobo':0,'developer_net_kobo':59500}
    def test_missing_not_zero(self):
        self.assertIsNone(tax_breakdown(self.raw,self.parsed)['customer_tax_kobo'])
        self.raw['tax']=ngn(0);self.assertEqual(tax_breakdown(self.raw,self.parsed)['customer_tax_kobo'],0)
    def test_order_line_tax_mismatch(self):
        self.raw['tax']=ngn(50);self.raw['lineItems'][0]['tax']=ngn(49)
        with self.assertRaises(ValueError):tax_breakdown(self.raw,self.parsed)
    def test_exact_partial_then_full_tax(self):
        self.raw['tax']=ngn(50);self.parsed['refund_kobo']=30000
        partial={'state':'PROCESSED_SUCCESSFULLY','refundDetails':{'total':ngn(300),'tax':ngn(20)}}
        self.raw['orderHistory']={'partialRefundEvents':[partial]}
        self.assertEqual(tax_breakdown(self.raw,self.parsed)['customer_refund_tax_kobo'],2000)
        self.raw['orderHistory']['refundEvent']={'refundDetails':{'total':ngn(400),'tax':ngn(30)}};self.parsed['refund_kobo']=70000
        self.assertEqual(tax_breakdown(self.raw,self.parsed)['customer_refund_tax_kobo'],5000)
        self.raw['orderHistory']['refundEvent']['refundDetails']['tax']=ngn(31)
        with self.assertRaises(ValueError):tax_breakdown(self.raw,self.parsed)
    def test_unknown_refund_tax_remains_unknown(self):
        self.raw['tax']=ngn(50);self.parsed['refund_kobo']=30000
        self.raw['orderHistory']={'partialRefundEvents':[{'state':'PROCESSED_SUCCESSFULLY','refundDetails':{'total':ngn(300)}}]}
        self.assertIsNone(tax_breakdown(self.raw,self.parsed)['customer_refund_tax_kobo'])
