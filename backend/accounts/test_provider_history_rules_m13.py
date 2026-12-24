import unittest
from .provider_history_rules_m13 import transaction_candidate,exact_subscription_invoice

class ProviderHistoryRulesM13(unittest.TestCase):
    def test_only_exact_live_customer_plan_and_amount_is_candidate(self):
        row={'domain':'live','status':'success','amount':100000,'reference':'tx_12345','customer':{'customer_code':'CUS_123'},'plan':{'plan_code':'PLN_123'}}
        self.assertTrue(transaction_candidate(row,customer_code='CUS_123',plan_code='PLN_123',amount_kobo=100000))
        self.assertFalse(transaction_candidate(row,customer_code='CUS_other',plan_code='PLN_123',amount_kobo=100000))
        self.assertFalse(transaction_candidate(row,customer_code='CUS_123',plan_code='PLN_other',amount_kobo=100000))
        self.assertFalse(transaction_candidate(row,customer_code='CUS_123',plan_code='PLN_123',amount_kobo=30000))
        row['domain']='test'
        self.assertFalse(transaction_candidate(row,customer_code='CUS_123',plan_code='PLN_123',amount_kobo=100000))

    def test_exact_invoice_requires_subscription_reference_customer_plan_and_paid_time(self):
        detail={'domain':'live','status':'success','amount':100000,'reference':'tx_12345','paid_at':'2026-12-01T12:00:00Z',
                'customer':{'customer_code':'CUS_123'},'plan':{'plan_code':'PLN_123'},
                'subscription':{'subscription_code':'SUB_123'},'invoice_code':'INV_123'}
        expected={'invoice_code':'INV_123','transaction_reference':'tx_12345','amount_kobo':100000,'paid_at':'2026-12-01T12:00:00Z'}
        self.assertEqual(exact_subscription_invoice(detail,subscription_code='SUB_123',reference='tx_12345',amount_kobo=100000,customer_code='CUS_123',plan_code='PLN_123'),expected)
        self.assertIsNone(exact_subscription_invoice(detail,subscription_code='SUB_other',reference='tx_12345',amount_kobo=100000,customer_code='CUS_123',plan_code='PLN_123'))
        self.assertIsNone(exact_subscription_invoice(detail,subscription_code='SUB_123',reference='tx_12345',amount_kobo=100000,customer_code='CUS_other',plan_code='PLN_123'))

    def test_reject_naive_malformed_or_foreign_currency_invoice(self):
        detail={'domain':'live','status':'success','amount':100000,'reference':'tx_12345','paid_at':'2026-12-01T12:00:00Z','currency':'NGN','customer':{'customer_code':'CUS_123'},'plan':{'plan_code':'PLN_123'},'subscription':{'subscription_code':'SUB_123'},'invoice_code':'INV_123'}
        args=dict(subscription_code='SUB_123',reference='tx_12345',amount_kobo=100000,customer_code='CUS_123',plan_code='PLN_123')
        self.assertIsNotNone(exact_subscription_invoice(detail,**args))
        for bad in ({'paid_at':'2026-12-01T12:00:00'},{'paid_at':'invalid'},{'currency':'USD'}):
            self.assertIsNone(exact_subscription_invoice({**detail,**bad},**args))

if __name__=='__main__':unittest.main()
