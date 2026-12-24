"""Isolated ORM/provider contract tests. No external payments or network calls."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cryptography.fernet import Fernet
from .models import StudentUser,CommerceReceiptM01,GooglePurchaseReservationM01,GoogleOrderM01,SubscriptionPayment,CommerceRenewalM01,PaystackRenewalInvoiceM01
from .commerce_rules_m01 import PACKAGE,PRODUCT,BASE_PLAN,INTRO_OFFER
from .google_billing_m01 import binding
from .google_live_m01 import verify_live,reserve
from .paystack_live_m01 import enqueue_verified_signal,post_invoice
from .commercial_m01 import competing_subscription,intro_eligible

@override_settings(DEBUG=False,CW_GOOGLE_BILLING_LIVE=True,CW_TRUST_REQUIRED=True,CW_REQUEST_PROOF_REQUIRED=True,CW_TRUST_ENABLED=False,CW_SUBSCRIPTION_PROVIDER_ONLY=True,CWIC_CANDIDATE_ENABLED=True,CW_GOOGLE_RTDN_ENCRYPTION_KEY=Fernet.generate_key().decode())
class LiveGoogleSourceTests(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='live-google-fixture@example.test',email_verified=True)
        self.now=timezone.now();self.token='synthetic-live-token';self.oid='GPA.1234-1234-1234-12345'
        self.subscription={'externalAccountIdentifiers':{'obfuscatedExternalAccountId':binding(self.user)},'subscriptionState':'SUBSCRIPTION_STATE_ACTIVE','acknowledgementState':'ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED','lineItems':[{'productId':PRODUCT,'offerDetails':{'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER},'expiryTime':(self.now+timedelta(days=30)).isoformat(),'autoRenewingPlan':{},'latestSuccessfulOrderId':self.oid}]}
        self.order={'orderId':self.oid,'purchaseToken':self.token,'state':'PROCESSED','total':{'currencyCode':'NGN','units':'300'},'lastEventTime':self.now.isoformat(),'lineItems':[{'productId':PRODUCT,'subscriptionDetails':{'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER,'offerPhaseDetails':{'introductoryPriceDetails':{}},'servicePeriodStartTime':self.now.isoformat(),'servicePeriodEndTime':(self.now+timedelta(days=30)).isoformat()}}]}
        from .models import CampusBusinessSettings
        CampusBusinessSettings.objects.update_or_create(pk=1, defaults={'monthly_sales_enabled':True,'monthly_intro_price_ngn':300,'monthly_price_ngn':700})
        self.catalogue_monthly=700
        self.catalogue_intro=300
        # All provider calls are synthetic, including the new price readback.
        patcher=patch('accounts.google_billing_m01.publisher',side_effect=self.publisher)
        self.publisher_mock=patcher.start();self.addCleanup(patcher.stop)
    def publisher(self,method,path,body=None):
        def money(n):return {'currencyCode':'NGN','units':str(n)}
        if method=='GET' and path=='/subscriptions/'+PRODUCT:
            return {'packageName':PACKAGE,'productId':PRODUCT,'basePlans':[{'basePlanId':BASE_PLAN,'state':'ACTIVE','autoRenewingBasePlanType':{'billingPeriodDuration':'P1M'},'regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True,'price':money(self.catalogue_monthly)}]}]}
        if method=='GET' and path=='/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER:
            return {'packageName':PACKAGE,'productId':PRODUCT,'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER,'state':'ACTIVE','regionalConfigs':[{'regionCode':'NG','newSubscriberAvailability':True}],'phases':[{'duration':'P1M','recurrenceCount':1,'regionalConfigs':[{'regionCode':'NG','price':money(self.catalogue_intro)}]}]}
        if method=='GET' and path.startswith('/orders/'):return self.order
        if method=='GET' and path.startswith('/purchases/subscriptionsv2/tokens/'):return self.subscription
        raise AssertionError('Unexpected synthetic Google provider operation')
    def test_r44_terminal_refund_releases_checkout_only_after_provider_expiry(self):
        from .google_billing_m01 import google_status
        reserve(self.user);verify_live(self.user,self.token)
        self.order['state']='REFUNDED'
        self.order['lastEventTime']=(self.now+timedelta(seconds=1)).isoformat()
        self.order['orderHistory']={'refundEvent':{'refundDetails':{'total':{'currencyCode':'NGN','units':'300'}}}}
        self.assertEqual(verify_live(self.user,self.token)['state'],'REFUNDED')
        self.user.refresh_from_db();self.assertIsNone(self.user.google_paid_until)
        self.assertFalse(google_status(self.user)['purchase_allowed'])
        self.subscription['subscriptionState']='SUBSCRIPTION_STATE_EXPIRED'
        self.assertEqual(verify_live(self.user,self.token)['state'],'SUBSCRIPTION_STATE_EXPIRED')
        self.user.refresh_from_db();self.assertFalse(competing_subscription(self.user,provider='paystack'))
        self.assertEqual(GoogleOrderM01.objects.get().refund_kobo,30000)

    def test_r44_restricted_account_worker_reconciles_without_access(self):
        reserve(self.user);verify_live(self.user,self.token)
        StudentUser.objects.filter(pk=self.user.pk).update(is_active=False)
        self.user.refresh_from_db()
        with self.assertRaises(ValueError):verify_live(self.user,self.token)
        self.subscription['acknowledgementState']='ACKNOWLEDGEMENT_STATE_PENDING'
        result=verify_live(self.user,self.token,reconcile_existing=True)
        self.assertFalse(result['access']);self.assertFalse(result['acknowledged'])
        self.user.refresh_from_db();self.assertIsNone(self.user.google_paid_until)
        self.assertEqual(GoogleOrderM01.objects.count(),1)
        self.assertTrue(all(call.args[0]=='GET' for call in self.publisher_mock.call_args_list))

    def test_r44_reservation_mutation_during_provider_read_rejected(self):
        reserve(self.user)
        original=self.publisher
        def mutate(method,path,body=None):
            if path.startswith('/orders/'):
                GooglePurchaseReservationM01.objects.filter(user=self.user).update(state='consumed')
            return original(method,path,body)
        with patch('accounts.google_billing_m01.publisher',side_effect=mutate),self.assertRaises(ValueError):
            verify_live(self.user,self.token)
        self.assertFalse(CommerceReceiptM01.objects.exists())
        self.assertFalse(GoogleOrderM01.objects.exists())

    def test_delayed_live_refresh_cannot_overwrite_newer_receipt(self):
        reserve(self.user);verify_live(self.user,self.token)
        original=self.publisher
        def mutate(method,path,body=None):
            if path.startswith('/orders/'):
                CommerceReceiptM01.objects.filter(user=self.user,provider='google').update(state='REFUNDED',checked_at=timezone.now()+timedelta(seconds=1))
            return original(method,path,body)
        with patch('accounts.google_billing_m01.publisher',side_effect=mutate),self.assertRaises(ValueError):
            verify_live(self.user,self.token)
        # No second order or entitlement extension. Mutation is rolled back with the test transaction only.
        self.assertEqual(GoogleOrderM01.objects.count(),1)
        self.assertEqual(CommerceReceiptM01.objects.get(user=self.user,provider='google').state,'REFUNDED')

    def test_catalogue_mismatch_blocks_reservation(self):
        self.catalogue_monthly=1000
        with self.assertRaises(ValueError):reserve(self.user)
        self.assertFalse(GooglePurchaseReservationM01.objects.exists())
    def test_catalogue_failure_blocks_reservation(self):
        with patch('accounts.google_billing_m01.publisher',side_effect=RuntimeError('synthetic unavailable')):
            with self.assertRaises(ValueError):reserve(self.user)
        self.assertFalse(GooglePurchaseReservationM01.objects.exists())
    def test_unreserved_new_order_is_rejected(self):
        with self.assertRaises(ValueError):verify_live(self.user,self.token)
        self.assertFalse(GoogleOrderM01.objects.exists())
        self.assertFalse(CommerceReceiptM01.objects.exists())
    def test_restore_does_not_consume_unrelated_reservation(self):
        reserve(self.user);verify_live(self.user,self.token)
        unrelated=GooglePurchaseReservationM01.objects.create(user=self.user,offer='')
        self.assertTrue(verify_live(self.user,self.token)['access'])
        unrelated.refresh_from_db()
        self.assertEqual(unrelated.state,'open');self.assertEqual(unrelated.purchase_digest,'')
    def test_reserve_blocks_paystack(self):
        reserve(self.user);self.assertTrue(competing_subscription(self.user,provider='paystack'))
        with self.assertRaises(ValueError):reserve(self.user)
    def test_verified_order_projects_separate_entitlement_idempotently(self):
        reserve(self.user)
        with patch('accounts.google_billing_m01.publisher',side_effect=self.publisher):
            self.assertTrue(verify_live(self.user,self.token)['access']);self.assertTrue(verify_live(self.user,self.token)['access'])
        self.user.refresh_from_db();self.assertIsNone(self.user.paid_until);self.assertTrue(self.user.google_paid_until>self.now);self.assertFalse(intro_eligible(self.user));self.assertEqual(GoogleOrderM01.objects.count(),1);self.assertEqual(GooglePurchaseReservationM01.objects.get().state,'consumed')
    def test_r34_existing_cohort_survives_sales_hold_and_applied_decrease(self):
        from .models import CampusBusinessSettings
        from .google_price_evidence_r34 import price_authorized
        reserve(self.user)
        GooglePurchaseReservationM01.objects.filter(user=self.user).update(monthly_price_kobo=100000)
        verify_live(self.user,self.token)
        CampusBusinessSettings.objects.filter(pk=1).update(monthly_sales_enabled=False)
        def next_order(n,amount,start,change=None):
            self.oid=f'GPA.1234-1234-1234-{n}'
            end=start+timedelta(days=30)
            line=self.subscription['lineItems'][0]
            line.update(latestSuccessfulOrderId=self.oid,expiryTime=end.isoformat(),autoRenewingPlan={'priceChangeDetails':change,'recurringPrice':{'currencyCode':'NGN','units':str(amount)}} if change else {})
            self.order.update(orderId=self.oid,total={'currencyCode':'NGN','units':str(amount)},lastEventTime=start.isoformat())
            self.order['lineItems'][0]['subscriptionDetails'].update(offerPhaseDetails={'baseDetails':{}},servicePeriodStartTime=start.isoformat(),servicePeriodEndTime=end.isoformat())
            return end
        first_end=self.now+timedelta(days=30)
        second_end=next_order(12346,1000,first_end)
        with patch('django.utils.timezone.now',return_value=first_end+timedelta(seconds=1)):
            self.assertTrue(verify_live(self.user,self.token)['access'])
        old=GoogleOrderM01.objects.get(order_id=self.oid);self.assertTrue(price_authorized(old))
        money={'currencyCode':'NGN','units':'700'}
        change={'priceChangeState':'CONFIRMED','priceChangeMode':'PRICE_DECREASE','newPrice':money}
        next_order(12347,700,second_end,change)
        with patch('django.utils.timezone.now',return_value=second_end+timedelta(seconds=1)):
            with self.assertRaises(ValueError):verify_live(self.user,self.token)
            change['priceChangeState']='APPLIED'
            self.assertTrue(verify_live(self.user,self.token)['access'])
            self.assertTrue(verify_live(self.user,self.token)['access'])
        self.assertEqual(GoogleOrderM01.objects.count(),3)
        self.assertTrue(price_authorized(GoogleOrderM01.objects.get(order_id=self.oid)))
        old.refresh_from_db();self.assertEqual(old.amount_kobo,100000)

    def test_expiry_preserves_legacy(self):
        reserve(self.user)
        with patch('accounts.google_billing_m01.publisher',side_effect=self.publisher):verify_live(self.user,self.token)
        self.user.refresh_from_db();legacy=self.now+timedelta(days=60);self.user.paid_until=legacy;self.user.save(update_fields=['paid_until'])
        self.subscription['subscriptionState']='SUBSCRIPTION_STATE_EXPIRED'
        with patch('accounts.google_billing_m01.publisher',side_effect=self.publisher):verify_live(self.user,self.token)
        self.user.refresh_from_db();self.assertIsNone(self.user.google_paid_until);self.assertEqual(self.user.paid_until,legacy)
    def test_test_purchase_rejected(self):
        self.subscription['testPurchase']={}
        with patch('accounts.google_billing_m01.publisher',side_effect=self.publisher):
            with self.assertRaises(ValueError):verify_live(self.user,self.token)
        self.assertFalse(GoogleOrderM01.objects.exists())

    def test_pending_purchase_binds_then_consumes_reservation(self):
        reserve(self.user)
        self.subscription['subscriptionState']='SUBSCRIPTION_STATE_PENDING'
        line=self.subscription['lineItems'][0];expiry=line.pop('expiryTime');line.pop('latestSuccessfulOrderId')
        with patch('accounts.google_billing_m01.publisher',side_effect=self.publisher):
            self.assertFalse(verify_live(self.user,self.token)['access'])
            self.assertEqual(GooglePurchaseReservationM01.objects.get().state,'open')
            from .commerce_rules_m01 import token_digest
            self.assertEqual(GooglePurchaseReservationM01.objects.get().purchase_digest,token_digest(self.token))
            self.subscription['subscriptionState']='SUBSCRIPTION_STATE_ACTIVE';line['expiryTime']=expiry;line['latestSuccessfulOrderId']=self.oid
            self.assertTrue(verify_live(self.user,self.token)['access'])
        self.assertEqual(GooglePurchaseReservationM01.objects.get().state,'consumed')

    def test_linked_same_account_replacement_and_old_order_refund(self):
        from .models import GooglePurchaseM01
        from .google_history_m01 import recover_order
        from copy import deepcopy
        reserve(self.user)
        with patch('accounts.google_billing_m01.publisher',side_effect=self.publisher):verify_live(self.user,self.token)
        original=GooglePurchaseM01.objects.get();old_order=deepcopy(self.order);old_token=self.token
        self.token='synthetic-replacement-token';self.oid='GPA.1234-1234-1234-12346'
        self.subscription['linkedPurchaseToken']=old_token
        self.subscription['lineItems'][0]['offerDetails']={'basePlanId':BASE_PLAN}
        self.subscription['lineItems'][0]['latestSuccessfulOrderId']=self.oid
        self.order['orderId']=self.oid;self.order['purchaseToken']=self.token;self.order['total']['units']='700'
        self.order['lineItems'][0]['subscriptionDetails']['offerPhaseDetails']={'baseDetails':{}}
        self.order['lineItems'][0]['subscriptionDetails'].pop('offerId',None)
        self.order['total']['units']='999'
        with self.assertRaises(ValueError):verify_live(self.user,self.token)
        self.assertEqual(GoogleOrderM01.objects.count(),1)
        original.refresh_from_db();self.assertIsNone(original.superseded_by_id)
        self.order['total']['units']='700'
        with patch('accounts.google_billing_m01.publisher',side_effect=self.publisher):self.assertTrue(verify_live(self.user,self.token)['access'])
        original.refresh_from_db();self.assertIsNotNone(original.superseded_by_id)
        old_order['state']='REFUNDED';old_order['orderHistory']={'refundEvent':{'refundDetails':{'total':{'currencyCode':'NGN','units':'300'}}}}
        # Reject contradictory same-event evidence without changing the old order.
        with patch('accounts.google_history_m01.publisher',return_value=old_order):
            with self.assertRaisesMessage(ValueError,'Conflicting order evidence at the same event time'):
                recover_order(original.pk,old_order['orderId'])
        prior=GoogleOrderM01.objects.get(order_id=old_order['orderId'])
        self.assertEqual(prior.state,'PROCESSED');self.assertEqual(prior.refund_kobo,0)
        self.user.refresh_from_db();self.assertTrue(self.user.google_paid_until>self.now)
        # The valid subsequent refund must carry a later provider event timestamp.
        old_order['lastEventTime']=(self.now+timedelta(seconds=1)).isoformat()
        with patch('accounts.google_history_m01.publisher',return_value=old_order):
            self.assertEqual(recover_order(original.pk,old_order['orderId']),'REFUNDED')
            self.assertEqual(recover_order(original.pk,old_order['orderId']),'REFUNDED')
        prior.refresh_from_db();self.assertEqual(prior.refund_kobo,30000)
        self.assertEqual(prior.state,'REFUNDED')
        self.user.refresh_from_db();self.assertTrue(self.user.google_paid_until>self.now)
