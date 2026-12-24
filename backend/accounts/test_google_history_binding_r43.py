from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cryptography.fernet import Fernet
from cwic.models import DomainEvent,JournalEntry
from .models import StudentUser,GooglePurchaseReservationM01,GoogleOrderM01,CommerceReceiptM01
from .commerce_rules_m01 import PRODUCT,BASE_PLAN,token_digest
from .google_billing_m01 import binding
from .google_history_binding_r43 import recover_terminal_unbound
from .google_price_evidence_r34 import price_authorized

@override_settings(DEBUG=False,CW_GOOGLE_BILLING_LIVE=True,CW_TRUST_REQUIRED=True,CW_REQUEST_PROOF_REQUIRED=True,CW_TRUST_ENABLED=False,CW_SUBSCRIPTION_PROVIDER_ONLY=True,CWIC_CANDIDATE_ENABLED=True,CW_GOOGLE_RTDN_ENCRYPTION_KEY=Fernet.generate_key().decode())
class TerminalHistory(TestCase):
    def setUp(self):
        now=timezone.now();start=now-timedelta(days=60);end=now-timedelta(days=30)
        self.user=StudentUser.objects.create_user(email='history-r43@example.test',email_verified=True)
        self.q=GooglePurchaseReservationM01.objects.create(user=self.user,offer='',monthly_price_kobo=70000,intro_price_kobo=30000,provider_readback_sha256='a'*64)
        GooglePurchaseReservationM01.objects.filter(pk=self.q.pk).update(created_at=start-timedelta(minutes=1))
        self.oid='GPA.1234-5678-9012-34567';self.token='synthetic-r43-purchase'
        self.order={'orderId':self.oid,'purchaseToken':self.token,'state':'PROCESSED','total':{'currencyCode':'NGN','units':'700'},'lastEventTime':start.isoformat(),'lineItems':[{'productId':PRODUCT,'subscriptionDetails':{'basePlanId':BASE_PLAN,'offerPhaseDetails':{'baseDetails':{}},'servicePeriodStartTime':start.isoformat(),'servicePeriodEndTime':end.isoformat()}}]}
        self.sub={'externalAccountIdentifiers':{'obfuscatedExternalAccountId':binding(self.user)},'subscriptionState':'SUBSCRIPTION_STATE_EXPIRED','acknowledgementState':'ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED','lineItems':[{'productId':PRODUCT,'offerDetails':{'basePlanId':BASE_PLAN},'expiryTime':end.isoformat(),'autoRenewingPlan':{},'latestSuccessfulOrderId':self.oid}]}
    def test_terminal_order_bound_without_access_or_money(self):
        with patch('accounts.google_history_binding_r43.publisher',return_value=self.sub) as provider:
            purchase=recover_terminal_unbound(self.oid,self.order)
        provider.assert_called_once();self.assertEqual(provider.call_args.args[0],'GET')
        self.q.refresh_from_db();self.user.refresh_from_db()
        self.assertEqual(self.q.purchase_digest,token_digest(self.token));self.assertEqual(self.q.state,'consumed')
        self.assertEqual(purchase.receipt.state,'SUBSCRIPTION_STATE_EXPIRED');self.assertIsNone(self.user.google_paid_until)
        self.assertTrue(price_authorized(GoogleOrderM01.objects.get(order_id=self.oid)))
        self.assertFalse(JournalEntry.objects.exists());self.assertTrue(DomainEvent.objects.filter(kind='finance.google_terminal_history_bound_r43').exists())
    def test_wrong_binding_or_active_purchase_refused(self):
        self.sub['externalAccountIdentifiers']['obfuscatedExternalAccountId']='b'*64
        with patch('accounts.google_history_binding_r43.publisher',return_value=self.sub),self.assertRaises(ValueError):recover_terminal_unbound(self.oid,self.order)
        self.sub['externalAccountIdentifiers']['obfuscatedExternalAccountId']=binding(self.user);self.sub['subscriptionState']='SUBSCRIPTION_STATE_ACTIVE'
        with patch('accounts.google_history_binding_r43.publisher',return_value=self.sub),self.assertRaises(ValueError):recover_terminal_unbound(self.oid,self.order)
        self.assertFalse(CommerceReceiptM01.objects.exists());self.q.refresh_from_db();self.assertEqual(self.q.state,'open')
    def test_missing_quote_and_wrong_price_are_not_guessed(self):
        self.order['total']['units']='701'
        with patch('accounts.google_history_binding_r43.publisher',return_value=self.sub),self.assertRaises(ValueError):recover_terminal_unbound(self.oid,self.order)
        self.order['total']['units']='700';GooglePurchaseReservationM01.objects.filter(pk=self.q.pk).update(provider_readback_sha256='')
        with patch('accounts.google_history_binding_r43.publisher',return_value=self.sub),self.assertRaises(ValueError):recover_terminal_unbound(self.oid,self.order)
        self.assertFalse(CommerceReceiptM01.objects.exists())

    def test_r44_earlier_bound_period_keeps_latest_identity(self):
        latest='GPA.1234-5678-9012-34568'
        self.sub['lineItems'][0]['latestSuccessfulOrderId']=latest
        with patch('accounts.google_history_binding_r43.publisher',return_value=self.sub),self.assertRaises(ValueError):
            recover_terminal_unbound(self.oid,self.order)
        GooglePurchaseReservationM01.objects.filter(pk=self.q.pk).update(purchase_digest=token_digest(self.token),state='consumed')
        with patch('accounts.google_history_binding_r43.publisher',return_value=self.sub):
            purchase=recover_terminal_unbound(self.oid,self.order)
        self.assertEqual(purchase.latest_order,latest)
        self.assertEqual(GoogleOrderM01.objects.get().order_id,self.oid)
        self.user.refresh_from_db();self.assertIsNone(self.user.google_paid_until)
