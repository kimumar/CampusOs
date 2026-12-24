"""Synthetic issuer/mandate and lifecycle provider fixtures. Never contact a provider."""
from datetime import timedelta
from unittest.mock import patch
import hashlib,hmac,json
from django.test import TestCase,override_settings
from django.utils import timezone
from .models import StudentUser,CampusBusinessSettings,SubscriptionPayment,CommerceReceiptM01,CommerceRenewalM01,PaystackRenewalInvoiceM01
from .paystack_live_m01 import start,refresh,enqueue_lifecycle_hint
from .paystack_live_rules_m01 import verified_card_identity,consent_identity,readback_consent_matches
from cwic.models import DomainEvent

@override_settings(DEBUG=False,PAYSTACK_SECRET_KEY='sk_live_fixture',CW_PAYSTACK_LIVE_RENEWALS=True,
    CW_PAYSTACK_MONTHLY_LIVE_PLAN='PLN_fixture',CW_SUBSCRIPTION_PROVIDER_ONLY=True,
    CW_TRUST_REQUIRED=True,CW_OWNER_MFA_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True)
class CardMandateR351(TestCase):
    def setUp(self):
        self.now=timezone.now().replace(microsecond=0);self.end=self.now+timedelta(days=15)
        self.u=StudentUser.objects.create_user(email='card-fixture@example.test',email_verified=True,paid_until=self.end)
        CampusBusinessSettings.objects.update_or_create(pk=1,defaults={'monthly_sales_enabled':True,'monthly_intro_price_ngn':300,'monthly_price_ngn':700})
        # The old historical price was 1000; the newly consented plan is 700.
        self.p=SubscriptionPayment.objects.create(user=self.u,plan='monthly',external_reference='cw_'+'a'*32,amount_ngn=1000,verified=True,verified_at=self.now-timedelta(days=15),service_starts_at=self.now-timedelta(days=15),service_ends_at=self.end)
        self.r=CommerceReceiptM01.objects.create(provider='paystack',reference=self.p.external_reference,user=self.u,payment=self.p,sandbox=False,amount_kobo=100000,state='verified',expires_at=self.end)
        self.plan={'domain':'live','plan_code':'PLN_fixture','amount':70000,'currency':'NGN','interval':'monthly'}
        self.card={'id':77,'status':'success','domain':'live','reference':self.p.external_reference,'amount':100000,'currency':'NGN','customer':{'email':self.u.email,'customer_code':'CUS_fixture','id':4},'authorization':{'channel':'card','reusable':True,'authorization_code':'AUTH_fixture','bank':'OPay'}}
        self.provider={'domain':'live','subscription_code':'SUB_fixture','status':'active','amount':70000,'plan':self.plan,'customer':self.card['customer'].copy(),'authorization':self.card['authorization'].copy(),'start':int(self.end.timestamp())}
        # Only external pricing/policy readiness is mocked; actual DB locks,
        # receipt and reservation checks, provider binding and outbox run.
        for name,value in [('accounts.provider_prices_m10.checkout_allowed',True),('accounts.provider_prices_m10.assert_checkout_current',{'policy_id':None}),('accounts.business_m09.current',(None,{})),('accounts.remote_enforcement_m11_r36.pending_required',False),('accounts.commercial_m01.pending_checkout',False),('accounts.commercial_m01.competing_subscription',False)]:
            p=patch(name,return_value=value);p.start();self.addCleanup(p.stop)
        self.calls=[]
    def provider_call(self,method,path,body=None,**kw):
        self.calls.append((method,path,body))
        if method=='GET' and path.startswith('/plan/'):return self.plan
        if method=='POST' and path=='/subscription':return {'domain':'live','subscription_code':'SUB_fixture','amount':70000}
        if method=='GET' and path=='/subscription/SUB_fixture':return self.provider
        raise AssertionError('Unexpected synthetic provider call')
    def create(self):
        with patch('accounts.paystack_live_m01.verify',return_value=self.card),patch('accounts.paystack_live_m01.commerce_call',side_effect=self.provider_call):
            return start(self.u,self.p.external_reference,expected_amount_kobo=70000,explicit_consent=True)
    def test_eligible_card_acceptance_history_and_no_raw_secret(self):
        row=self.create();self.assertEqual(row.state,'active');self.assertEqual(row.plan_amount_kobo,70000)
        self.p.refresh_from_db();self.assertEqual(self.p.amount_ngn,1000)
        event=DomainEvent.objects.get(kind='finance.paystack_card_mandate_r351')
        self.assertEqual(event.payload['amount_kobo'],70000)
        self.assertNotIn('AUTH_fixture',json.dumps(event.payload))
        self.assertEqual(event.payload['binding']['authorization_sha256'],hashlib.sha256(b'AUTH_fixture').hexdigest())
        self.assertEqual(sum(x[0]=='POST' for x in self.calls),1)
    def test_consent_required_no_provider_call(self):
        with patch('accounts.paystack_live_m01.verify') as remote,self.assertRaises(ValueError):start(self.u,self.p.external_reference,expected_amount_kobo=70000)
        remote.assert_not_called()
    def test_wrong_authorization_readback_needs_review(self):
        self.provider['authorization']['authorization_code']='AUTH_wrong'
        with self.assertRaises(ValueError):self.create()
        row=CommerceRenewalM01.objects.get();self.assertEqual(row.state,'review');self.assertEqual(row.provider_code,'SUB_fixture')
        with self.assertRaises(ValueError):self.create()
        self.assertEqual(sum(x[0]=='POST' for x in self.calls),1)
    def test_nonreusable_wallet_or_transfer_cannot_create_mandate(self):
        for a in ({'channel':'card','reusable':False},{'channel':'wallet','reusable':True},{'channel':'bank_transfer','reusable':True}):
            with self.subTest(a=a):
                self.card['authorization'].update(a)
                with self.assertRaises(ValueError):self.create()
        self.assertFalse(CommerceRenewalM01.objects.exists());self.assertFalse(any(x[0]=='POST' for x in self.calls))
    def test_receipt_mutation_during_provider_read_blocks_mandate(self):
        def mutate(_):CommerceReceiptM01.objects.filter(pk=self.r.pk).update(amount_kobo=30000);return self.card
        with patch('accounts.paystack_live_m01.verify',side_effect=mutate),patch('accounts.paystack_live_m01.commerce_call',side_effect=self.provider_call),self.assertRaises(ValueError):start(self.u,self.p.external_reference,expected_amount_kobo=70000,explicit_consent=True)
        self.assertFalse(CommerceRenewalM01.objects.exists());self.assertFalse(any(x[0]=='POST' for x in self.calls))
    def test_failed_webhook_is_idempotent_hint_and_no_access_change(self):
        row=self.create()
        hint={'domain':'live','invoice_code':'INV_fixture','amount':70000,'paid':False,'subscription':{'subscription_code':row.provider_code}}
        self.assertTrue(enqueue_lifecycle_hint('invoice.payment_failed',hint));row.refresh_from_db();stamp=row.checked_at
        self.assertTrue(enqueue_lifecycle_hint('invoice.payment_failed',hint));row.refresh_from_db()
        self.assertEqual(row.checked_at,stamp);self.assertEqual(row.state,'active')
        self.assertEqual(DomainEvent.objects.filter(kind='finance.paystack_lifecycle_hint_r351').count(),1)
        self.provider['status']='attention'
        with patch('accounts.paystack_live_m01.commerce_call',side_effect=self.provider_call):self.assertEqual(refresh(self.u).state,'review')
        self.u.refresh_from_db();self.assertEqual(self.u.paid_until,self.end);self.assertFalse(PaystackRenewalInvoiceM01.objects.exists())
    def test_terminal_cannot_allow_second_checkout_until_paid_invoice_handled(self):
        row=self.create();self.provider['status']='cancelled';self.provider['invoices']=[{'domain':'live','invoice_code':'INV_fixture','amount':70000,'paid':True,'transaction':99}]
        with patch('accounts.paystack_live_m01.commerce_call',side_effect=self.provider_call):self.assertEqual(refresh(self.u).state,'cancel_requested')
        self.assertFalse(PaystackRenewalInvoiceM01.objects.exists())
    def test_forged_webhook_cannot_trigger_hint(self):
        row=self.create();body=json.dumps({'event':'subscription.disable','data':{'domain':'live','subscription_code':row.provider_code}}).encode()
        from django.test import RequestFactory
        from .web_portal import paystack_webhook
        req=RequestFactory().post('/billing/webhook/',data=body,content_type='application/json',HTTP_X_PAYSTACK_SIGNATURE='0'*128)
        self.assertEqual(paystack_webhook(req).status_code,403)
        sig=hmac.new(b'sk_live_fixture',body,hashlib.sha512).hexdigest()
        req=RequestFactory().post('/billing/webhook/',data=body,content_type='application/json',HTTP_X_PAYSTACK_SIGNATURE=sig)
        self.assertEqual(paystack_webhook(req).status_code,200)
        row.refresh_from_db();self.assertEqual(row.state,'active')
        self.assertEqual(DomainEvent.objects.filter(kind='finance.paystack_lifecycle_hint_r351').count(),1)
