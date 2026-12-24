import unittest
from .financial_evidence_rules_r37 import provider_fee,exact_fee_allocations,refund_increment,exact_journal,order_identifiers
from .evidence_rules_m13 import exact_batch_net
from .provider_history_rules_m13 import matching_transaction_identity,transaction_candidate

class FinancialEvidenceRulesR37(unittest.TestCase):
    def test_exact_fees_and_batch(self):
        data={'reference':'tx_1234','domain':'live','currency':'NGN','status':'success','amount':30000,'fees':450}
        self.assertEqual(provider_fee(data,'tx_1234',30000),450)
        for changes in ({'fees':True},{'fees':30000},{'currency':'USD'},{'domain':'test'},{'amount':30001},{'reference':'other'}):
            with self.assertRaises(ValueError):provider_fee({**data,**changes},'tx_1234',30000)
        self.assertEqual(exact_fee_allocations(100000,1500,98500,[(1,30000,450),(2,70000,1050)]),{1:29550,2:68950})
        self.assertTrue(exact_batch_net('paystack',2,100000,98500,itemised=True))
        with self.assertRaises(ValueError):exact_batch_net('paystack',2,100000,98500,itemised=False)
        for rows in ([(1,30000,450),(1,70000,1050)],[(1,30000,450)],[(1,30000,450),(2,70000,1051)],[(1,30000,-1),(2,70000,1501)]):
            with self.assertRaises(ValueError):exact_fee_allocations(100000,1500,98500,rows)
    def test_exact_refund_increment_and_replay(self):
        first=refund_increment(70000,0,21000,35000)
        self.assertEqual(sorted(first),sorted([('provider_clearing',0,21000),('subscription_revenue',10500,0),('deferred_revenue',10500,0)]))
        self.assertEqual(refund_increment(70000,21000,21000,24500),[])
        second=refund_increment(70000,21000,70000,24500)
        self.assertEqual(sorted(second),sorted([('provider_clearing',0,49000),('subscription_revenue',24500,0),('deferred_revenue',24500,0)]))
        for args in ((70000,21000,20000,24500),(70000,0,70001,0),(70000,21000,35000,50000),(70000,0,True,0)):
            with self.assertRaises(ValueError):refund_increment(*args)
        self.assertTrue(exact_journal(first,list(reversed(first))))
        with self.assertRaises(ValueError):exact_journal(first,first+[('bank',1,0)])
    def test_historical_mismatch_still_matches_identity_for_review(self):
        row={'domain':'live','status':'success','amount':100000,'reference':'tx_12345','customer':{'customer_code':'CUS_123'},'plan':{'plan_code':'PLN_123'},'currency':'NGN'}
        args={'customer_code':'CUS_123','plan_code':'PLN_123'}
        self.assertTrue(matching_transaction_identity(row,**args))
        self.assertFalse(transaction_candidate(row,**args,amount_kobo=70000))
        self.assertFalse(transaction_candidate({**row,'currency':'USD'},**args,amount_kobo=100000))
    def test_inventory_only_unique_provider_ids(self):
        self.assertEqual(order_identifiers('GPA.1234-5678-9012-34567\nGPA.1234-5678-9012-34567..1'),['GPA.1234-5678-9012-34567','GPA.1234-5678-9012-34567..1'])
        for raw in ('','token-secret','GPA.1\nGPA.1','GPA.1,email@example.test','\n'.join('GPA.'+str(i) for i in range(501))):
            with self.assertRaises(ValueError):order_identifiers(raw)
