"""Portable negative boundary tests; no Django/provider runtime claimed."""
import unittest, json, hashlib, hmac
from types import SimpleNamespace, MappingProxyType
from unittest.mock import patch
from accounts.payment_guard034 import receipt_matches, webhook_reference, checkout_witness, require_checkout_witness
from accounts.provider_rules056 import confirmed_receipt
from cwic import assistant_contract_r136 as contract
from cwic.policy import balanced_posting

class PaymentBoundary(unittest.TestCase):
    def setUp(self):
        self.ref='cw_'+'a'*32
        self.receipt=dict(status='success',reference=self.ref,currency='NGN',amount=30000,customer={'email':'test@example.invalid'},domain='live',id=1)
        self.payment=SimpleNamespace(pk=1,user_id=2,user=SimpleNamespace(email='test@example.invalid'),external_reference=self.ref,plan='monthly',amount_ngn=300,quoted_amount_ngn=300,pricing_basis='intro')
    def test_non_positive_or_non_integer_expected_amount(self):
        for n in (0,-1,True,30000.0,None,'30000'):
            with self.subTest(n=n): self.assertFalse(receipt_matches(dict(self.receipt,amount=n),self.ref,n,'test@example.invalid'))
    def test_malformed_expected_identity(self):
        for email in (None,42,'',' '):
            self.assertFalse(receipt_matches(dict(self.receipt,customer={'email':email}),self.ref,30000,email))
        for ref in (None,'',3): self.assertFalse(receipt_matches(dict(self.receipt,reference=ref),ref,30000,'test@example.invalid'))
    def test_valid_provider_receipt_and_environment(self):
        self.assertTrue(confirmed_receipt(self.receipt,self.ref,30000,'TEST@example.invalid',require_live=True))
        for domain in ('test',None,'unknown'):
            self.assertFalse(confirmed_receipt(dict(self.receipt,domain=domain),self.ref,30000,'test@example.invalid',require_live=True))
    def test_witness_rejects_quote_account_plan_and_reference_changes(self):
        for k,v in [('pk',9),('user_id',3),('plan','quarterly'),('amount_ngn',700),('quoted_amount_ngn',700),('pricing_basis','standard'),('external_reference','cw_'+'b'*32)]:
            with self.subTest(k=k):
                witness=checkout_witness(self.payment); changed=SimpleNamespace(**(vars(self.payment)|{k:v}))
                with self.assertRaises(ValueError):require_checkout_witness(changed,witness)
        witness=checkout_witness(self.payment);self.payment.user.email='other@example.invalid'
        with self.assertRaises(ValueError):require_checkout_witness(self.payment,witness)
    def test_unchanged_witness(self): require_checkout_witness(self.payment,checkout_witness(self.payment))
    def test_signed_duplicate_or_nonfinite_fields_denied(self):
        for body in (b'{"event":"charge.success","event":"refund.processed"}',b'{"event":"charge.success","data":{"reference":"x","reference":"y"}}',b'{"event":"other","data":{"x":NaN}}'):
            sig=hmac.new(b'secret',body,hashlib.sha512).hexdigest()
            with self.assertRaises(ValueError):webhook_reference(body,sig,'secret')
    def test_signed_valid_event(self):
        body=json.dumps({'event':'charge.success','data':{'reference':self.ref}}).encode();sig=hmac.new(b'secret',body,hashlib.sha512).hexdigest()
        self.assertEqual(webhook_reference(body,sig,'secret'),self.ref)
        for bad in (sig.upper(),sig+'0','z'*128,None):
            with self.assertRaises(PermissionError):webhook_reference(body,bad,'secret')

class ActionBoundary(unittest.TestCase):
    def setUp(self):self.auth=contract.Authority('a','1',frozenset({'account','planner','study'}))
    def test_read_only_finance(self):
        for name in contract.TOOLS:
            if name.startswith('finance.'):self.assertFalse(contract.validate_tool(name,{},self.auth,self.auth).confirms)
        for name in ('finance.payment.apply','finance.withdrawals.apply','finance.commissions.write','finance.subscription.apply'):
            with self.assertRaises(contract.ContractDenied):contract.validate_tool(name,{},self.auth,self.auth)
    def test_new_financial_or_unknown_mutation_fails_closed(self):
        for name in ('finance.payout.apply','finance.payout.read','other.apply'):
            tool=contract.Tool((),'account',True)
            with patch.object(contract,'TOOLS',MappingProxyType(dict(contract.TOOLS)|{name:tool})):
                with self.assertRaises(contract.ContractDenied):contract.validate_tool(name,{},self.auth,self.auth)
    def test_confirmation_cannot_be_repurposed(self):
        token=contract.issue_confirmation('academic.planner.apply',{'token':'signed'},self.auth,self.auth,secret=b'x'*32,now=10)
        consume=lambda *a: self.fail('forged confirmation reached reservation')
        for name,args,current in [('finance.withdrawals.read',{},self.auth),('academic.planner.apply',{'token':'different'},self.auth),('academic.planner.apply',{'token':'signed'},contract.Authority('b','1',self.auth.features))]:
            with self.assertRaises(contract.ContractDenied):contract.confirm(token,name,args,self.auth,current,secret=b'x'*32,now=11,consume=consume)
    def test_balanced_journal_negative_boundary(self):
        self.assertEqual(balanced_posting([('cash',1,0),('liability',0,1)]),1)
        for lines in ([('cash',True,0),('liability',0,1)],[('cash',-1,0),('liability',0,-1)],[('cash',1,0),('liability',0,2)],[('cash',1,1),('liability',1,1)]):
            with self.assertRaises(ValueError):balanced_posting(lines)
