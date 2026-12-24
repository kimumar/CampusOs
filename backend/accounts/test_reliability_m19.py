import unittest, logging
from datetime import datetime, timezone, timedelta
from .reliability_rules_m19 import effective_minimum, blocks_update, telemetry_envelope, metric_values, budget_allows
from .reliability_m19 import SafeOperationalLog
from .sponsor_invoice_rules_r14 import collect, unused_return
from .r12_rules import invoice_state
from .google_order_rules_m01 import parse_order
from .commerce_rules_m01 import PRODUCT,BASE_PLAN,token_digest

class RemoteSafety(unittest.TestCase):
    config={'minimum_build':12,'recommended_build':14}
    def test_all_essential_routes_exempt(self):
        paths=('login/','register/','refresh/','trust/login/','trust/refresh/','trust/entitlement/','trust/oauth/','trust/recovery/start/','trust/recovery/finish/','trust/device-retire/','trust/browser/google/callback/','profile/','me/','support-tickets/','password-reset/','subscription/','commerce/play/reserve/','commerce/play/verify/','academic-records/')
        for path in paths:
            for method in ('GET','POST','PUT','PATCH','DELETE'):
                with self.subTest(path=path,method=method):self.assertFalse(blocks_update('/api/v1/auth/'+path,method,self.config,'0',14))
    def test_verified_cap(self):
        for build in (0,11,True):self.assertEqual(effective_minimum(self.config,build),0)
        self.assertEqual(effective_minimum(self.config,12),12)
    def test_only_progress_writes(self):
        p='/api/v1/auth/academic-progress/'
        self.assertTrue(blocks_update(p,'POST',self.config,'11',14));self.assertFalse(blocks_update(p,'GET',self.config,'11',14));self.assertFalse(blocks_update(p,'POST',self.config,'12',14));self.assertFalse(blocks_update(p,'POST',self.config,'11',0))

class PrivacyAndBudget(unittest.TestCase):
    def test_envelope_strips_everything(self):
        self.assertEqual(telemetry_envelope({'kind':'request_error','user':'private','headers':{'Authorization':'secret'},'body':'notes','exception':'sensitive'}),{'kind':'request_error','severity':'error'})
    def test_unknown_category(self):
        with self.assertRaises(ValueError):telemetry_envelope({'kind':'token'})
    def test_log_redaction(self):
        record=logging.LogRecord('django.request',40,'private/path.py',1,'token=%s',('secret',),None)
        record.request_uri='/login?password=secret';record.status_code=500;record.stack_info='secret';record.exc_text='secret'
        self.assertTrue(SafeOperationalLog().filter(record));self.assertEqual(record.getMessage(),'Campus Walk framework event HTTP 500');self.assertIsNone(record.request_uri);self.assertIsNone(record.stack_info);self.assertIsNone(record.exc_text)
    def test_metric_bounds(self):
        self.assertEqual(metric_values(0,100,201),((0,1,1,1,1,1,1,1),2))
        for value in (-1,float('nan'),float('inf')):
            with self.assertRaises(ValueError):metric_values(0,value,200)
    def test_zero_new_cost(self):
        self.assertTrue(budget_allows(0));self.assertFalse(budget_allows(1));self.assertFalse(budget_allows(500001,500001));self.assertFalse(budget_allows(True))

class SponsorshipRules(unittest.TestCase):
    def test_partial_then_complete(self):
        self.assertEqual(collect(100000,0,40000),([('bank',40000,0),('deferred_revenue',0,40000)],False))
        self.assertTrue(collect(100000,40000,60000)[1])
    def test_overpayment_denied(self):
        for args in ((100,80,21),(100,100,1),(100,0,-1),(100,0,True)):
            with self.assertRaises(ValueError):collect(*args)
    def test_unused_capacity_only(self):
        self.assertEqual(unused_return(100000,100000,3,10000,20000,-50000),[('deferred_revenue',50000,0),('bank',0,50000)])
        with self.assertRaises(ValueError):unused_return(100000,100000,3,10000,20000,-50001)
        with self.assertRaises(ValueError):unused_return(100000,100000,10,10000,0,-1)
    def test_partial_invoice_states(self):
        now=datetime.now(timezone.utc);due=now+timedelta(days=1)
        self.assertEqual(invoice_state(voided=False,funded=30,returned=0,total=100,due=due,now=now),'partially_paid')
        self.assertEqual(invoice_state(voided=False,funded=30,returned=0,total=100,due=now,now=now),'partially_paid_overdue')
        self.assertEqual(invoice_state(voided=False,funded=30,returned=30,total=100,due=due,now=now),'refunded')

class PromotionReview(unittest.TestCase):
    def setUp(self):
        self.oid='GPA.1234-1234-1234-12345';self.token='synthetic-order-token';self.start='2026-12-06T00:00:00Z';self.end='2027-01-06T00:00:00Z'
        self.data={'orderId':self.oid,'purchaseToken':self.token,'state':'PROCESSED','total':{'currencyCode':'NGN','units':'700'},'lastEventTime':self.start,'lineItems':[{'productId':PRODUCT,'subscriptionDetails':{'basePlanId':BASE_PLAN,'offerId':'fixture-promo','offerPhaseDetails':{'introductoryPriceDetails':{}},'servicePeriodStartTime':self.start,'servicePeriodEndTime':self.end}}]}
    def checked(self,**kw):return parse_order(self.data,order_id=self.oid,digest=token_digest(self.token),**kw)
    def test_live_default_refuses(self):
        with self.assertRaises(ValueError):self.checked()
    def test_exact_review_only(self):
        self.assertEqual(self.checked(review_offer='fixture-promo',review_price_kobo=70000)['amount_kobo'],70000)
        for offer,amount in [('other',70000),('fixture-promo',69999),('fixture-promo',None)]:
            with self.assertRaises(ValueError):self.checked(review_offer=offer,review_price_kobo=amount)
    def test_refund_evidence(self):
        self.data['state']='PARTIALLY_REFUNDED';self.data['orderHistory']={'partialRefundEvents':[{'state':'PROCESSED_SUCCESSFULLY','refundDetails':{'total':{'currencyCode':'NGN','units':'50'}}}]}
        self.assertEqual(self.checked(review_offer='fixture-promo',review_price_kobo=70000)['refund_kobo'],5000)
