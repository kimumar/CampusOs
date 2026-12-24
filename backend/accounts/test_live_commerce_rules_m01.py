import unittest,copy
from datetime import datetime,timezone,timedelta
from .paystack_live_rules_m01 import invoice_signal,renewal_evidence,can_create
from .google_order_rules_m01 import parse_order,money
from .commerce_rules_m01 import token_digest,PRODUCT,BASE_PLAN,INTRO_OFFER

class PaystackLiveRules(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,6,tzinfo=timezone.utc);self.email='fixture@example.test'
        self.invoice={'domain':'live','paid':True,'status':'success','amount':100000,'invoice_code':'INV_fixture','subscription':{'subscription_code':'SUB_fixture'},'transaction':{'reference':'renewal-fixture'}}
        self.customer={'email':self.email,'customer_code':'CUS_fixture'}
        self.sub={'domain':'live','subscription_code':'SUB_fixture','amount':100000,'customer':dict(self.customer),'plan':{'plan_code':'PLN_fixture','amount':100000,'currency':'NGN','interval':'monthly'},'most_recent_invoice':{'invoice_code':'INV_fixture','transaction':55,'domain':'live','paid':1,'amount':100000}}
        self.tx={'id':55,'domain':'live','status':'success','amount':100000,'currency':'NGN','reference':'renewal-fixture','customer':dict(self.customer),'paid_at':self.now.isoformat()}
    def checked(self):return renewal_evidence(self.sub,self.tx,invoice='INV_fixture',subscription_code='SUB_fixture',ref='renewal-fixture',email=self.email,plan='PLN_fixture',now=self.now,earliest=self.now)
    def test_valid_signal_and_receipt(self):
        self.assertEqual(invoice_signal(self.invoice),('INV_fixture','SUB_fixture','renewal-fixture'));self.assertEqual(self.checked(),self.now)
    def test_test_invoice_denied(self):
        self.invoice['domain']='test'
        with self.assertRaises(ValueError):invoice_signal(self.invoice)
    def test_unpaid_invoice_denied(self):
        self.invoice['paid']=False
        with self.assertRaises(ValueError):invoice_signal(self.invoice)
    def test_different_transaction_denied(self):
        self.sub['most_recent_invoice']['transaction']=56
        with self.assertRaises(ValueError):self.checked()
    def test_different_customer_denied(self):
        self.tx['customer']['customer_code']='CUS_other'
        with self.assertRaises(ValueError):self.checked()
    def test_old_payment_denied(self):
        self.tx['paid_at']=(self.now-timedelta(days=2)).isoformat()
        with self.assertRaises(ValueError):self.checked()
    def test_no_intro_recurring_amount(self):
        self.sub['amount']=30000
        with self.assertRaises(ValueError):self.checked()
    def test_missing_subscription_price_denied(self):
        del self.sub['amount']
        with self.assertRaises(ValueError):self.checked()
    def test_catalogue_change_does_not_reprice_existing_subscription(self):
        self.sub['plan']['amount']=120000
        self.assertEqual(self.checked(),self.now)
    def test_creation_needs_current_matching_period(self):
        expiry=self.now+timedelta(days=2);args=dict(active=True,verified=True,staff=False,expiry=expiry,now=self.now,paid_until=expiry,amount=30000,plan_amount=1000)
        self.assertTrue(can_create(**args));self.assertFalse(can_create(**dict(args,paid_until=self.now)));self.assertFalse(can_create(**dict(args,plan_amount=300)))

class GoogleOrderRules(unittest.TestCase):
    def setUp(self):
        self.start='2026-12-06T00:00:00Z';self.end='2027-01-06T00:00:00Z';self.token='fixture-token';self.oid='GPA.1234-1234-1234-12345'
        self.record={'orderId':self.oid,'purchaseToken':self.token,'state':'PROCESSED','total':{'currencyCode':'NGN','units':'300'},'tax':{'currencyCode':'NGN','units':'0'},'developerRevenueInBuyerCurrency':{'currencyCode':'NGN','units':'255'},'lastEventTime':self.start,'lineItems':[{'productId':PRODUCT,'subscriptionDetails':{'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER,'offerPhaseDetails':{'introductoryPriceDetails':{}},'servicePeriodStartTime':self.start,'servicePeriodEndTime':self.end}}]}
    def checked(self):return parse_order(self.record,order_id=self.oid,digest=token_digest(self.token))
    def test_intro_order_exact(self):
        result=self.checked();self.assertEqual(result['amount_kobo'],30000);self.assertEqual(result['developer_net_kobo'],25500);self.assertTrue(result['intro'])
    def test_base_order(self):
        self.record['lineItems'][0]['subscriptionDetails']['offerPhaseDetails']={'baseDetails':{}};self.record['total']['units']='1000';self.assertEqual(self.checked()['amount_kobo'],100000)
    def test_missing_developer_net_unknown(self):
        del self.record['developerRevenueInBuyerCurrency'];self.assertIsNone(self.checked()['developer_net_kobo'])
    def test_token_binding(self):
        self.record['purchaseToken']='other-token'
        with self.assertRaises(ValueError):self.checked()
    def test_no_fake_money(self):
        for value in ({'currencyCode':'USD','units':'300'},{'currencyCode':'NGN','units':'-1'},{'currencyCode':'NGN','nanos':1}):
            with self.assertRaises(ValueError):money(value)
    def test_no_wrong_amount(self):
        self.record['total']['units']='299'
        with self.assertRaises(ValueError):self.checked()
    def test_partial_refund(self):
        self.record['state']='PARTIALLY_REFUNDED';self.record['orderHistory']={'partialRefundEvents':[{'state':'PROCESSED_SUCCESSFULLY','refundDetails':{'total':{'currencyCode':'NGN','units':'50'}}}]};self.assertEqual(self.checked()['refund_kobo'],5000)
    def test_full_refund(self):
        self.record['state']='REFUNDED';self.record['orderHistory']={'refundEvent':{'refundDetails':{'total':{'currencyCode':'NGN','units':'300'}}}};self.assertEqual(self.checked()['refund_kobo'],30000)
    def test_free_trial_rejected(self):
        self.record['lineItems'][0]['subscriptionDetails']['offerPhaseDetails']={'freeTrialDetails':{}}
        with self.assertRaises(ValueError):self.checked()
