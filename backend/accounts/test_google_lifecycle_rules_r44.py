import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from .google_lifecycle_rules_r44 import receipt_state, allow_known_refresh, historical_period, reservation_identity, assert_reservation_unchanged
from .google_refund_rules_r44 import refund_principal
from .google_order_rules_m01 import money
from .google_offer_review_rules_r44 import reviewed_offer_price
from .commerce_rules_m01 import PACKAGE, PRODUCT, BASE_PLAN


def ngn(n):return {'currencyCode':'NGN','units':str(n)}

class GoogleLifecycleR44(unittest.TestCase):
    def test_refund_does_not_infer_terminal_agreement(self):
        self.assertEqual(receipt_state('SUBSCRIPTION_STATE_ACTIVE','REFUNDED'),'REFUNDED')
        self.assertEqual(receipt_state('SUBSCRIPTION_STATE_CANCELED','REFUNDED'),'REFUNDED')
        self.assertEqual(receipt_state('SUBSCRIPTION_STATE_EXPIRED','REFUNDED'),'SUBSCRIPTION_STATE_EXPIRED')
        self.assertEqual(receipt_state('SUBSCRIPTION_STATE_EXPIRED','REFUNDED',superseded=True),'SUPERSEDED')
    def test_worker_refresh_only_existing_matching_purchase(self):
        args=dict(configured=True,student=False,existing=True,matching=True,internal=True)
        self.assertTrue(allow_known_refresh(**args))
        for key in ('configured','existing','matching','internal'):
            self.assertFalse(allow_known_refresh(**dict(args,**{key:False})))
    def test_historical_coverage(self):
        start=datetime(2026,12,1,tzinfo=timezone.utc); evidence={'service_start':start,'intro':True}
        args=dict(existing=False,quote_created=start-timedelta(days=1),overlapping=False,intro_exists=False)
        historical_period(evidence,**args)
        for changed in ({'quote_created':start+timedelta(seconds=1)},{'overlapping':True},{'intro_exists':True},{'quote_created':None}):
            with self.assertRaises(ValueError):historical_period(evidence,**dict(args,**changed))
        historical_period(evidence,**dict(args,existing=True,overlapping=True))
    def test_reservation_change(self):
        row=SimpleNamespace(pk=1,user_id=3,offer='intro',policy_id=2,intro_price_kobo=30000,monthly_price_kobo=70000,provider_readback_sha256='a'*64,state='open',purchase_digest='')
        before=reservation_identity(row);assert_reservation_unchanged(before,row)
        row.monthly_price_kobo=100000
        with self.assertRaises(ValueError):assert_reservation_unchanged(before,row)

class RefundEvidenceR44(unittest.TestCase):
    def setUp(self):
        self.p={'state':'PROCESSED_SUCCESSFULLY','refundDetails':{'total':ngn(100)},'createTime':'2026-12-01T00:00:00Z','processTime':'2026-12-01T00:01:00Z'}
    def test_final_after_partial(self):
        for n in (200,300):
            self.assertEqual(refund_principal({'partialRefundEvents':[self.p],'refundEvent':{'refundDetails':{'total':ngn(n)}}},'REFUNDED',30000,money),30000)
    def test_partial_duplicate_and_inconsistent_state(self):
        for h,state in (({'partialRefundEvents':[self.p,self.p]},'PARTIALLY_REFUNDED'),({'partialRefundEvents':[self.p]},'PROCESSED'),({'partialRefundEvents':[self.p],'refundEvent':{'refundDetails':{'total':ngn(100)}}},'REFUNDED'),({'partialRefundEvents':[self.p],'refundEvent':{}},'REFUNDED')):
            with self.assertRaises(ValueError):refund_principal(h,state,30000,money)
    def test_pending_not_counted(self):
        self.assertEqual(refund_principal({'partialRefundEvents':[dict(self.p,state='PENDING')]},'PENDING_REFUND',30000,money),0)
    def test_excess_tax_rejected(self):
        self.p['refundDetails']['tax']=ngn(101)
        with self.assertRaises(ValueError):refund_principal({'partialRefundEvents':[self.p]},'PARTIALLY_REFUNDED',30000,money)

class PromotionCatalogueR44(unittest.TestCase):
    def setUp(self):
        self.row={'packageName':PACKAGE,'productId':PRODUCT,'basePlanId':BASE_PLAN,'offerId':'winter','state':'ACTIVE','regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True}],'phases':[{'duration':'P1M','recurrenceCount':1,'regionalConfigs':[{'regionCode':'NG','price':ngn(400)}]}]}
    def test_exact_price(self):
        self.assertEqual(reviewed_offer_price(self.row,'winter'),{'catalogue_price_kobo':40000,'available_to_new_subscribers':True})
        self.row['state']='INACTIVE';self.assertFalse(reviewed_offer_price(self.row,'winter')['available_to_new_subscribers'])
    def test_unsupported_phase(self):
        self.row['phases'][0]['recurrenceCount']=2
        with self.assertRaises(ValueError):reviewed_offer_price(self.row,'winter')
    def test_wrong_offer(self):
        with self.assertRaises(ValueError):reviewed_offer_price(self.row,'other')
