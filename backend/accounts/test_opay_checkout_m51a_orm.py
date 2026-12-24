"""Django integration cases for M51A. Synthetic responses only; no live provider calls."""
from unittest.mock import patch
from datetime import timedelta
from django.utils import timezone
from django.test import TestCase,override_settings
from django.conf import settings
from .models import StudentUser,CampusBusinessSettings,SubscriptionPayment,CommerceReceiptM01
from .opay_contract_m51a import PaymentStatus,OPayContractError
from .opay_checkout_m51a import start,reconcile,pending,credentials
from .commercial_m01 import pending_checkout,competing_subscription
from .subscription_service import verify_recorded_payment
from .commerce_m01 import record_paystack
from cwic.finance052 import post_verified_payment
from cwic.models import DomainEvent

@override_settings(DEBUG=True,CW_COMMERCE_SANDBOX=True,CW_OPAY_SANDBOX_ENABLED=True,
                   CW_OPAY_SANDBOX_MERCHANT_ID='12345',CW_OPAY_SANDBOX_SECRET='synthetic-only',
                   CW_OPAY_SANDBOX_CALLBACK='https://example.invalid/billing/opay/webhook/')
class OPayCheckoutIntegration(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='opay@example.test',email_verified=True,password='SyntheticOnly!')
        self.other=StudentUser.objects.create_user(email='other-opay@example.test',email_verified=True,password='SyntheticOnly!')
        self.config=CampusBusinessSettings.current()
        self.scope=override_settings(CW_COMMERCE_SANDBOX_ACCOUNT=str(self.user.pk))
        self.scope.enable();self.addCleanup(self.scope.disable)
        from .payment_control_r176 import DEFAULT,KIND
        from .campaigns_r64 import append
        self.owner=StudentUser.objects.create_superuser(email='owner-opay@example.test',password='SyntheticOnly!')
        append(KIND,'global',{'config':{**DEFAULT,'opay_sandbox':True}},self.owner)
        self.quote={'account':str(self.user.pk),'monthly':300,'basis':'intro','promo':None}
        self.order='1234567'
    def start(self,method='transfer'):
        def create(q,*a,**kw):
            return PaymentStatus(q.reference,self.order,q.amount_kobo,'PENDING',False),{'bank':'Test','account_number':'0123456789','expires_at':2000000000}
        with patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('accounts.opay_checkout_m51a.SandboxClient.create',side_effect=create):
            start(self.user,self.quote,method)
        return CommerceReceiptM01.objects.get(user=self.user,provider='opay')
    def test_reservation_and_settlement_never_grant_live_access(self):
        row=self.start();p=row.payment
        self.assertTrue(pending(self.user));self.assertTrue(pending_checkout(self.user));self.assertTrue(competing_subscription(self.user,provider='paystack'))
        self.assertEqual(p.amount_ngn,300);self.assertEqual(row.amount_kobo,30000)
        with self.assertRaises(ValueError):verify_recorded_payment(p.pk,provider_confirmed=True)
        with self.assertRaises(ValueError):record_paystack(p,{'status':'success'})
        with self.assertRaises(ValueError):post_verified_payment(p)
        status=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=status) as provider:
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
            self.assertEqual(provider.call_count,1)
        row.refresh_from_db();p.refresh_from_db();self.user.refresh_from_db()
        self.assertEqual(row.state,'verified');self.assertFalse(p.verified);self.assertIsNone(self.user.paid_until)
        self.assertFalse(pending(self.user));self.assertFalse(DomainEvent.objects.filter(key=f'finance:payment_verified:{p.pk}').exists())
    def test_manual_sandbox_renewal_after_expiry_uses_standard_price(self):
        row=self.start()
        status=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=status):
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
        row.refresh_from_db();self.assertGreater(row.expires_at,timezone.now())
        quote=self.quote|{'monthly':700,'basis':'standard'}
        with patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('accounts.opay_checkout_m51a.SandboxClient.create') as remote:
            with self.assertRaises(OPayContractError):start(self.user,quote,'transfer')
            remote.assert_not_called()
        CommerceReceiptM01.objects.filter(pk=row.pk).update(expires_at=timezone.now()-timedelta(seconds=1))
        def create(q,*a,**kw):
            return PaymentStatus(q.reference,'1234568',q.amount_kobo,'PENDING',False),{'bank':'Test','account_number':'0123456789','expires_at':2000000000}
        with patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('accounts.opay_checkout_m51a.SandboxClient.create',side_effect=create):
            with self.assertRaises(OPayContractError):start(self.user,self.quote,'transfer')
            start(self.user,quote,'transfer')
        self.assertEqual(CommerceReceiptM01.objects.filter(user=self.user,provider='opay').count(),2)
        new=CommerceReceiptM01.objects.filter(user=self.user,provider='opay').exclude(pk=row.pk).get()
        self.assertEqual(new.amount_kobo,70000);self.assertFalse(new.payment.verified)
        self.user.refresh_from_db();self.assertIsNone(self.user.paid_until)

    def test_commercial_sandbox_receipt_is_bound_and_never_funds_invoice(self):
        from types import SimpleNamespace
        from .opay_checkout_m51a import start_commercial,reconcile_commercial,commercial_receipt
        from cwic.models import JournalEntry
        identity='synthetic-invoice'
        campaign=SimpleNamespace(payload={'partner':str(self.user.pk),'state':'approved','ends_at':(timezone.now()+timedelta(days=1)).isoformat()})
        invoice=SimpleNamespace(pk=1,payload={'total_kobo':700000,'route':'direct'})
        partner=SimpleNamespace(payload={'state':'approved'})
        def create(q,*a,**kw):
            return PaymentStatus(q.reference,self.order,q.amount_kobo,'PENDING',False),{'bank':'Test','account_number':'0123456789','expires_at':2000000000}
        before=JournalEntry.objects.count()
        with patch('accounts.campaign_checkout_r66._bound',return_value=(campaign,invoice)),patch('accounts.campaign_checkout_r66.intent',return_value=None),patch('accounts.campaigns_r64.partner',return_value=partner),patch('accounts.campaigns_r64.funding',return_value=(False,0,0)),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('accounts.opay_checkout_m51a.SandboxClient.create',side_effect=create) as remote:
            start_commercial(self.user,identity,'transfer')
            with self.assertRaises(OPayContractError):start_commercial(self.user,identity,'transfer')
            self.assertEqual(remote.call_count,1)
        row=commercial_receipt(self.user,identity)
        self.assertIsNone(row.payment_id);self.assertEqual(row.amount_kobo,700000)
        self.assertIsNone(commercial_receipt(self.other,identity))
        CommerceReceiptM01.objects.filter(pk=row.pk).update(checked_at=timezone.now()-timedelta(minutes=6))
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=PaymentStatus(row.reference,self.order,700000,'SUCCESS',False)):
            self.assertEqual(reconcile_commercial(self.user,identity),'verified')
        row.refresh_from_db();self.assertEqual(row.state,'verified')
        self.assertEqual(JournalEntry.objects.count(),before)
        self.assertFalse(SubscriptionPayment.objects.filter(user=self.user).exists())
        self.assertFalse(DomainEvent.objects.filter(kind='finance.campaign_checkout_verified_r66').exists())

    def test_foreign_account_and_merchant_rejected(self):
        row=self.start()
        with patch('accounts.opay_checkout_m51a.SandboxClient.status') as provider:
            with self.assertRaises(OPayContractError):reconcile(row.reference,user_id=self.other.pk)
            with override_settings(CW_OPAY_SANDBOX_MERCHANT_ID='99999'):
                with self.assertRaises(OPayContractError):reconcile(row.reference,user_id=self.user.pk)
            provider.assert_not_called()
    def test_uncertain_create_remains_reserved_and_no_retry(self):
        with patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('accounts.opay_checkout_m51a.SandboxClient.create',side_effect=OPayContractError('fixture failure')) as provider:
            with self.assertRaises(OPayContractError):start(self.user,self.quote,'transfer')
            self.assertTrue(pending(self.user))
            with self.assertRaises(OPayContractError):start(self.user,self.quote,'transfer')
            self.assertEqual(provider.call_count,1)
        self.assertEqual(SubscriptionPayment.objects.filter(user=self.user).count(),1)
    def test_disabled_or_missing_configuration(self):
        for flags in ({'CW_OPAY_SANDBOX_ENABLED':False},{'CW_OPAY_SANDBOX_SECRET':''},{'DEBUG':False}):
            with override_settings(**flags),self.assertRaises(OPayContractError):credentials(new=True)
        self.assertFalse(SubscriptionPayment.objects.filter(user=self.user).exists())
    def test_wrong_quote_and_promotion_rejected(self):
        for changes in ({'account':str(self.other.pk)},{'monthly':1},{'promo':{'code':'UNVERIFIED'}}):
            with patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('accounts.opay_checkout_m51a.SandboxClient.create') as provider:
                with self.assertRaises(OPayContractError):start(self.user,self.quote|changes,'transfer')
                provider.assert_not_called()
        self.assertFalse(SubscriptionPayment.objects.filter(user=self.user).exists())
    def test_signed_refund_freezes_review_no_cash(self):
        row=self.start()
        status=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=status):
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
        signed={'reference':row.reference,'transactionId':self.order,'amount':'30000','currency':'NGN','status':'SUCCESS','refunded':True}
        self.assertEqual(reconcile(row.reference,signed=signed),'review')
        self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'review')
        self.assertTrue(pending(self.user));row.payment.refresh_from_db();self.assertFalse(row.payment.verified)

    def test_owner_suspension_blocks_new_checkout_not_readback(self):
        from .payment_control_r176 import current,publish
        row=self.start()
        revision,config=current()
        publish(self.owner,revision,{**config,'opay_sandbox':False},'Sandbox suspension test')
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)):
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
        from .opay_checkout_m51a import available
        self.assertFalse(available(self.user,30000))
        self.assertTrue(current()[1]['paystack'])

    def test_manual_readback_detects_late_adverse_status(self):
        row=self.start()
        status=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=status):
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
        SubscriptionPayment.objects.filter(pk=row.payment_id).update(checkout_checked_at=timezone.now()-timedelta(minutes=6))
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=PaymentStatus(row.reference,self.order,30000,'SUCCESS',True)):
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'review')
        row.refresh_from_db();self.assertEqual(row.state,'review')

    def uncertain(self):
        with patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('accounts.opay_checkout_m51a.SandboxClient.create',side_effect=OPayContractError('uncertain create')):
            with self.assertRaises(OPayContractError):start(self.user,self.quote,'transfer')
        return CommerceReceiptM01.objects.get(user=self.user,provider='opay')

    def test_uncertain_create_recovers_without_second_charge(self):
        row=self.uncertain()
        status=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)
        with patch('accounts.opay_checkout_m51a.SandboxClient.status_by_reference',return_value=status) as lookup,patch('accounts.opay_checkout_m51a.SandboxClient.create') as create:
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
            lookup.assert_called_once();create.assert_not_called()
        row.refresh_from_db();row.payment.refresh_from_db();self.user.refresh_from_db()
        self.assertEqual(row.state,'verified');self.assertFalse(row.payment.verified);self.assertIsNone(self.user.paid_until)
        self.assertEqual(DomainEvent.objects.get(key='opay-order:sandbox:'+self.order).payload['reference'],row.reference)

    def test_uncertain_create_wrong_order_callback_cannot_bind(self):
        row=self.uncertain()
        signed={'reference':row.reference,'transactionId':'9999','amount':'30000','currency':'NGN','status':'SUCCESS','refunded':False}
        with patch('accounts.opay_checkout_m51a.SandboxClient.status_by_reference',return_value=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)):
            with self.assertRaises(OPayContractError):reconcile(row.reference,signed=signed)
        self.assertFalse(DomainEvent.objects.filter(key='opay-order:sandbox:'+self.order).exists())
        row.refresh_from_db();self.assertEqual(row.state,'initial');self.assertTrue(pending(self.user))

    def test_uncertain_create_existing_foreign_order_claim_fails(self):
        from cwic.services import record_event
        from .opay_checkout_m51a import ORDER
        row=self.uncertain()
        record_event(key='opay-order:sandbox:'+self.order,kind=ORDER,payload={'reference':'opay_'+'f'*32,'account':str(self.other.pk),'amount_kobo':30000,'order':self.order})
        with patch('accounts.opay_checkout_m51a.SandboxClient.status_by_reference',return_value=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)):
            with self.assertRaises(ValueError):reconcile(row.reference,user_id=self.user.pk)
        self.assertFalse(DomainEvent.objects.filter(key='opay-order-reference:'+row.reference).exists())
        row.refresh_from_db();self.assertEqual(row.state,'initial')

    def test_superseded_adverse_readback_quarantines_bound_order(self):
        row=self.start()
        def adverse(*args,**kwargs):
            SubscriptionPayment.objects.filter(pk=row.payment_id).update(checkout_checked_at=timezone.now()+timedelta(seconds=1))
            CommerceReceiptM01.objects.filter(pk=row.pk).update(state='verified')
            return PaymentStatus(row.reference,self.order,30000,'SUCCESS',True)
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',side_effect=adverse):
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'review')
        row.refresh_from_db();row.payment.refresh_from_db();self.user.refresh_from_db()
        self.assertEqual(row.state,'review');self.assertEqual(row.payment.checkout_resolution,'review')
        self.assertFalse(row.payment.verified);self.assertIsNone(self.user.paid_until)

    def test_owner_reconcile_is_scoped_and_redacted(self):
        from .opay_checkout_m51a import owner_reconcile
        row=self.start()
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)) as remote:
            with self.assertRaises(PermissionError):owner_reconcile(self.other,row.pk)
            remote.assert_not_called()
            with self.assertRaises(OPayContractError):owner_reconcile(self.owner,row.pk+99999)
            remote.assert_not_called()
            self.assertEqual(owner_reconcile(self.owner,row.pk),'verified')
            remote.assert_called_once()
        evidence=DomainEvent.objects.filter(kind='business.opay_sandbox_readback_result').get()
        self.assertEqual(evidence.payload,{'actor':str(self.owner.pk),'receipt':row.pk,'outcome':'verified'})
        row.payment.refresh_from_db();self.assertFalse(row.payment.verified)

    def test_settled_flag_without_matching_receipt_cannot_release_hold(self):
        row=self.start()
        SubscriptionPayment.objects.filter(pk=row.payment_id).update(checkout_resolution='settled')
        self.assertTrue(pending(self.user))
        CommerceReceiptM01.objects.filter(pk=row.pk).update(state='verified',amount_kobo=1)
        self.assertTrue(pending(self.user))
        CommerceReceiptM01.objects.filter(pk=row.pk).update(state='pending',amount_kobo=30000)
        status=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)
        with patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=status):
            self.assertEqual(reconcile(row.reference,user_id=self.user.pk),'verified')
        self.assertFalse(pending(self.user))
        CommerceReceiptM01.objects.filter(pk=row.pk).update(state='review')
        self.assertTrue(pending(self.user))

    def test_late_paystack_success_during_opay_hold_cannot_activate(self):
        self.start()
        p=SubscriptionPayment.objects.create(user=self.user,plan='monthly',amount_ngn=300,
            quoted_amount_ngn=300,pricing_basis='intro',external_reference='cw_'+'9'*32,
            checkout_resolution='retryable')
        with self.assertRaisesRegex(ValueError,'Conflicting OPay reservation'):
            verify_recorded_payment(p.pk,provider_confirmed=True)
        p.refresh_from_db();self.user.refresh_from_db()
        self.assertFalse(p.verified);self.assertIsNone(self.user.paid_until)
        self.assertFalse(CommerceReceiptM01.objects.filter(payment=p).exists())

    @override_settings(PAYSTACK_SECRET_KEY='sk_test_synthetic')
    def test_late_paystack_sandbox_success_during_opay_hold_cannot_claim(self):
        self.start()
        p=SubscriptionPayment.objects.create(user=self.user,plan='monthly',amount_ngn=300,
            quoted_amount_ngn=300,pricing_basis='intro',external_reference='cw_'+'8'*32,
            checkout_resolution='retryable')
        data={'id':123456,'domain':'test','status':'success','reference':p.external_reference,
              'amount':30000,'currency':'NGN','customer':{'email':self.user.email}}
        with self.assertRaisesRegex(ValueError,'Conflicting OPay sandbox receipt'):
            record_paystack(p,data)
        self.assertFalse(CommerceReceiptM01.objects.filter(payment=p).exists())
        self.assertFalse(DomainEvent.objects.filter(key='paystack-transaction:test:123456').exists())

    def test_reconcile_rechecks_identity_after_account_lock(self):
        row=self.start()
        from .opay_checkout_m51a import _locked_reservation
        from django.db import transaction
        with transaction.atomic():
            found=_locked_reservation(row.reference,user_id=self.user.pk,receipt_id=row.pk)
            self.assertEqual(found.pk,row.pk)
            with self.assertRaises(OPayContractError):
                _locked_reservation(row.reference,user_id=self.other.pk,receipt_id=row.pk)
            with self.assertRaises(OPayContractError):
                _locked_reservation(row.reference,user_id=self.user.pk,receipt_id=row.pk+1)


    def test_scheduled_readback_uses_bound_reservation_once_and_preserves_sandbox_isolation(self):
        from .checkout_batch_m51a import reconcile_checkouts
        from cwic.models import JournalEntry
        row=self.start();before=JournalEntry.objects.count()
        CommerceReceiptM01.objects.filter(pk=row.pk).update(checked_at=timezone.now()-timedelta(minutes=6))
        foreign=CommerceReceiptM01.objects.create(user=self.other,provider='opay',sandbox=True,
            reference='opay_'+'f'*32,state='initial',amount_kobo=30000)
        CommerceReceiptM01.objects.filter(pk=foreign.pk).update(checked_at=timezone.now()-timedelta(minutes=10))
        with patch('accounts.worker_run056y.checkpoint'),patch('accounts.opay_checkout_m51a.SandboxClient.status',return_value=PaymentStatus(row.reference,self.order,30000,'SUCCESS',False)) as provider:
            first=reconcile_checkouts(opay=True,limit=1);second=reconcile_checkouts(opay=True,limit=1)
        self.assertEqual(first['outcomes'],{'sandbox_verified':1});self.assertEqual(second['checked'],0)
        self.assertEqual(provider.call_count,1)
        row.refresh_from_db();row.payment.refresh_from_db();foreign.refresh_from_db();self.user.refresh_from_db()
        self.assertEqual(row.state,'verified');self.assertFalse(row.payment.verified);self.assertIsNone(self.user.paid_until)
        self.assertEqual(foreign.state,'initial');self.assertEqual(JournalEntry.objects.count(),before)

    def test_scheduled_uncertain_receipt_remains_held_and_owner_case_is_recorded(self):
        from .checkout_batch_m51a import reconcile_checkouts
        from .models import CommerceRecoveryCaseM01
        row=self.start();CommerceReceiptM01.objects.filter(pk=row.pk).update(checked_at=timezone.now()-timedelta(minutes=6))
        with patch('accounts.worker_run056y.checkpoint'),patch('accounts.opay_checkout_m51a.SandboxClient.status',side_effect=OPayContractError('synthetic provider unavailable')) as provider:
            result=reconcile_checkouts(opay=True,limit=1);again=reconcile_checkouts(opay=True,limit=1)
        self.assertEqual(result['outcomes'],{'readback_unresolved':1});self.assertEqual(again['checked'],0)
        provider.assert_called_once();row.refresh_from_db();self.assertEqual(row.state,'pending')
        self.assertTrue(pending(self.user));self.assertTrue(CommerceRecoveryCaseM01.objects.filter(provider='opay',reference=row.reference,kind='checkout_readback_unresolved',state='open').exists())
        self.assertFalse(row.payment.verified)


from django.test import TransactionTestCase


@override_settings(DEBUG=True,CW_COMMERCE_SANDBOX=True,CW_OPAY_SANDBOX_ENABLED=True,
                   CW_OPAY_SANDBOX_MERCHANT_ID='12345',CW_OPAY_SANDBOX_SECRET='synthetic-only',
                   CW_OPAY_SANDBOX_CALLBACK='https://example.invalid/billing/opay/webhook/')
class OPayAccountLockPostgres(TransactionTestCase):
    def test_account_lock_is_held_at_binding_but_not_during_provider_read(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import DatabaseError,connection,connections,transaction
        from . import opay_checkout_m51a as service
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL row locking required')
        user=StudentUser.objects.create_user(email='opay-lock@example.test',email_verified=True,password='SyntheticOnly!')
        CampusBusinessSettings.current()
        from .payment_control_r176 import DEFAULT,KIND
        from .campaigns_r64 import append
        owner=StudentUser.objects.create_superuser(email='opay-lock-owner@example.test',password='SyntheticOnly!')
        append(KIND,'global',{'config':{**DEFAULT,'opay_sandbox':True}},owner)
        def create(q,*args,**kwargs):
            return PaymentStatus(q.reference,'1234567',q.amount_kobo,'PENDING',False),{'bank':'Test','account_number':'0123456789','expires_at':2000000000}
        with override_settings(CW_COMMERCE_SANDBOX_ACCOUNT=str(user.pk)),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch.object(service.SandboxClient,'create',side_effect=create):
            service.start(user,{'account':str(user.pk),'monthly':300,'basis':'intro','promo':None},'transfer')
        row=CommerceReceiptM01.objects.get(user=user,provider='opay')
        def can_lock():
            try:
                with transaction.atomic():
                    StudentUser.objects.select_for_update(nowait=True).get(pk=user.pk)
                return True
            except DatabaseError as exc:
                # PostgreSQL lock_not_available; do not mistake another error for success.
                cause=exc.__cause__
                if getattr(cause,'sqlstate',None)!='55P03':raise
                return False
            finally:connections.close_all()
        original=service._binding
        with ThreadPoolExecutor(max_workers=1) as pool:
            def binding(*args,**kwargs):
                self.assertFalse(pool.submit(can_lock).result(timeout=15))
                return original(*args,**kwargs)
            def read(*args,**kwargs):
                self.assertTrue(pool.submit(can_lock).result(timeout=15))
                return PaymentStatus(row.reference,'1234567',30000,'SUCCESS',False)
            with patch.object(service,'_binding',side_effect=binding),patch.object(service.SandboxClient,'status',side_effect=read):
                self.assertEqual(service.reconcile(row.reference,user_id=user.pk),'verified')
        self.assertFalse(service.pending(user))
        self.assertFalse(SubscriptionPayment.objects.get(pk=row.payment_id).verified)
