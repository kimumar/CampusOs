"""Portable sandbox binding and provider isolation; no simulated live settlement."""
import unittest, hashlib, hmac, json
from dataclasses import replace
from accounts.opay_contract_m51a import Quote, PaymentStatus, OPayContractError
from accounts.opay_checkout_rules_m51a import reservation_binding,bound_quote,sandbox_verdict,merchant_digest
from accounts.payment_guard034 import receipt_matches,webhook_reference,is_opay_reference
from accounts.provider_rules056 import activation_allowed

class SandboxBindingTests(unittest.TestCase):
    def setUp(self):
        self.q=Quote('opay_'+'a'*32,30000,'42','transfer'); self.merchant='1234'
        self.binding=reservation_binding(self.q,self.merchant)
        self.args=dict(reference=self.q.reference,account='42',amount_kobo=30000,merchant=self.merchant)
        self.status=PaymentStatus(self.q.reference,'5678',30000,'SUCCESS',False)
    def test_roundtrip(self):
        self.assertEqual(bound_quote(self.binding,**self.args),self.q)
        self.assertNotIn(self.merchant,self.binding.values())
    def test_account_amount_reference_merchant(self):
        for changes in ({'account':'43'},{'amount_kobo':70000},{'reference':'opay_'+'b'*32},{'merchant':'5678'}):
            with self.subTest(changes=changes),self.assertRaises(OPayContractError):bound_quote(self.binding,**(self.args|changes))
    def test_environment_and_method(self):
        for changes in ({'environment':'live'},{'method':'recurring'},{'amount_kobo':30000.0},{'unexpected':1}):
            with self.subTest(changes=changes),self.assertRaises(OPayContractError):bound_quote(self.binding|changes,**self.args)
    def test_legacy_namespace_rejected(self):
        with self.assertRaises(OPayContractError):reservation_binding(Quote('cw_'+'a'*32,30000,'42','transfer'),self.merchant)
    def test_order_identity_mismatch(self):
        for changes in ({'order_no':'8765'},{'reference':'opay_'+'c'*32},{'amount_kobo':70000}):
            with self.subTest(changes=changes),self.assertRaises(OPayContractError):sandbox_verdict(replace(self.status,**changes),self.q,'5678')
    def test_success_is_sandbox_evidence_only(self):
        self.assertEqual(sandbox_verdict(self.status,self.q,'5678'),'verified')
        for state in ('INITIAL','PENDING'):
            self.assertEqual(sandbox_verdict(replace(self.status,status=state),self.q,'5678'),'pending')
        for state in ('FAIL','CLOSE'):
            self.assertEqual(sandbox_verdict(replace(self.status,status=state),self.q,'5678'),'review')
        self.assertEqual(sandbox_verdict(replace(self.status,voided=True),self.q,'5678'),'review')
    def test_no_legacy_activation_even_non_provider_only(self):
        for provider_only in (True,False):
            for confirmed in (True,False):
                self.assertFalse(activation_allowed(provider_only=provider_only,provider_confirmed=confirmed,reference=self.q.reference,quoted_amount=300))
    def test_paystack_verification_isolated(self):
        data={'status':'success','reference':self.q.reference,'currency':'NGN','amount':30000,'customer':{'email':'x@example.test'}}
        self.assertFalse(receipt_matches(data,self.q.reference,30000,'x@example.test'))
        body=json.dumps({'event':'charge.success','data':{'reference':self.q.reference}}).encode()
        signature=hmac.new(b'fixture',body,hashlib.sha512).hexdigest()
        self.assertIsNone(webhook_reference(body,signature,'fixture'))
    def test_paystack_unchanged(self):
        ref='cw_'+'a'*32
        self.assertFalse(is_opay_reference(ref));self.assertTrue(is_opay_reference(self.q.reference))
        data={'status':'success','reference':ref,'currency':'NGN','amount':30000,'customer':{'email':'x@example.test'}}
        self.assertTrue(receipt_matches(data,ref,30000,'x@example.test'))
        self.assertTrue(activation_allowed(provider_only=True,provider_confirmed=True,reference=ref,quoted_amount=300))
    def test_merchant_invalid(self):
        for value in ('','not-numeric',None,123):
            with self.assertRaises(OPayContractError):merchant_digest(value)

class UncertainCreateRecoveryTests(unittest.TestCase):
    def setUp(self):
        from accounts.opay_contract_m51a import SandboxClient,SandboxCredentials
        self.q=Quote('opay_'+'b'*32,30000,'42','wallet')
        self.status=PaymentStatus(self.q.reference,'5678',30000,'SUCCESS',False)
        self.client=SandboxClient(SandboxCredentials('123','fixture',True))
        self.signed={'reference':self.q.reference,'transactionId':'5678','amount':'30000','currency':'NGN'}
    def test_lookup_uses_existing_reference_status_route_only(self):
        from unittest.mock import patch
        raw=json.dumps({'code':'00000','data':{'reference':self.q.reference,'orderNo':'5678','amount':{'currency':'NGN','total':30000},'status':'SUCCESS','isVoided':False}}).encode()
        with patch.object(self.client,'_post',return_value=raw) as post:
            self.assertEqual(self.client.status_by_reference(self.q),self.status)
            post.assert_called_once_with('cashier/status',{'country':'NG','reference':self.q.reference})
    def test_recovery_requires_exact_quote_and_signed_identity(self):
        from accounts.opay_checkout_rules_m51a import recovery_order
        self.assertEqual(recovery_order(self.status,self.q), '5678')
        self.assertEqual(recovery_order(self.status,self.q,self.signed), '5678')
        for changes in ({'reference':'other'},{'amount_kobo':70000},{'order_no':'bad'}):
            with self.subTest(changes=changes),self.assertRaises(OPayContractError):recovery_order(replace(self.status,**changes),self.q)
        for changes in ({'reference':'other'},{'transactionId':'4321'},{'amount':'70000'},{'currency':'USD'}):
            with self.subTest(changes=changes),self.assertRaises(OPayContractError):recovery_order(self.status,self.q,self.signed|changes)
        with self.assertRaises(OPayContractError):recovery_order(None,self.q)
    def test_known_order_cannot_be_replaced_by_recovery(self):
        from unittest.mock import patch
        with patch.object(self.client,'status_by_reference',return_value=self.status):
            with self.assertRaises(OPayContractError):self.client.status(self.q,'9999')


class ReconciliationTransitionTests(unittest.TestCase):
    def test_adverse_evidence_is_sticky_even_when_superseded(self):
        from accounts.opay_checkout_rules_m51a import reconcile_transition
        for current in ('initial','pending','verified','review'):
            for stale in (False,True):
                self.assertEqual(reconcile_transition(current,'review',superseded=stale),'review')
        for observed in ('pending','verified'):
            for stale in (False,True):
                self.assertEqual(reconcile_transition('review',observed,superseded=stale),'review')
    def test_stale_non_adverse_never_grants_or_regresses(self):
        from accounts.opay_checkout_rules_m51a import reconcile_transition
        for current in ('initial','pending','verified'):
            for observed in ('pending','verified'):
                self.assertEqual(reconcile_transition(current,observed,superseded=True),'superseded')
        self.assertEqual(reconcile_transition('verified','pending',superseded=False),'verified')
        self.assertEqual(reconcile_transition('pending','verified',superseded=False),'verified')
    def test_invalid_state_fails_closed(self):
        from accounts.opay_checkout_rules_m51a import reconcile_transition
        for current,observed,stale in (('settled','verified',False),('pending','SUCCESS',False),('pending','verified',1)):
            with self.assertRaises(OPayContractError):reconcile_transition(current,observed,superseded=stale)
