import unittest
from datetime import datetime,timedelta,timezone
from accounts.opay_checkout_rules_m51a import sandbox_subscription_basis,commercial_binding
from accounts.opay_contract_m51a import OPayContractError

class SandboxRenewal(unittest.TestCase):
    now=datetime(2026,12,14,tzinfo=timezone.utc)
    def basis(self,rows=(),eligible=True):return sandbox_subscription_basis(intro_eligible=eligible,receipts=rows,now=self.now)
    def test_new_account(self):self.assertEqual(self.basis(),'intro')
    def test_existing_paid_history(self):self.assertEqual(self.basis(eligible=False),'standard')
    def test_expired_period(self):self.assertEqual(self.basis([('opay','verified',self.now-timedelta(seconds=1))]),'standard')
    def test_active_period(self):self.assertIsNone(self.basis([('opay','verified',self.now+timedelta(seconds=1))]))
    def test_missing_expiry(self):self.assertIsNone(self.basis([('opay','verified',None)]))
    def test_review_hold(self):self.assertIsNone(self.basis([('opay','review',self.now)]))
    def test_pending_hold(self):self.assertIsNone(self.basis([('opay','pending',None)]))
    def test_foreign_provider_hold(self):self.assertIsNone(self.basis([('paystack','verified',self.now)]))
    def test_any_unresolved_period_blocks(self):self.assertIsNone(self.basis([('opay','verified',self.now),('opay','initial',None)]))
    def test_invalid_boolean(self):
        with self.assertRaises(OPayContractError):self.basis(eligible=1)

class CommercialBinding(unittest.TestCase):
    def setUp(self):self.data=dict(campaign='campaign-1',invoice=1,route='direct',account='123',amount_kobo=700000,reference='opay_'+'a'*32)
    def test_signed_invoice_binding(self):self.assertEqual(commercial_binding(**self.data),{**self.data,'environment':'sandbox'})
    def test_m15_binding(self):self.assertEqual(commercial_binding(**(self.data|{'route':'m15'}))['route'],'m15')
    def test_invalid_fields(self):
        for change in ({'invoice':True},{'amount_kobo':-1},{'amount_kobo':True},{'route':'unverified'},{'reference':'cw_'+'a'*32},{'campaign':''}):
            with self.subTest(change=change),self.assertRaises(OPayContractError):commercial_binding(**(self.data|change))
    def test_same_reference_cannot_hide_account_or_invoice_change(self):
        original=commercial_binding(**self.data)
        for change in ({'account':'456'},{'invoice':2},{'amount_kobo':700001},{'route':'m15'}):self.assertNotEqual(original,commercial_binding(**(self.data|change)))
