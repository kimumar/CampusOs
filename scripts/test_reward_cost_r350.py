import unittest
from accounts.reward_cost_rules_r350 import classify_reward
from accounts.university_profit_rules_m54a import cost_evidence_inventory

class RewardCost(unittest.TestCase):
    def test_embedded_accrual(self):
        self.assertEqual(classify_reward('commercial_commission',3,200,[('bank',1000,0),('commercial_revenue',0,1000),('commission_expense',200,0),('ambassador_payable',0,200)]),'reward_ledger_accrual')
    def test_referral_and_pool_distinguished(self):
        self.assertEqual(classify_reward('personal_commission',None,50,[('commission_expense',50,0),('student_referral_payable',0,50)]),'reward_ledger_accrual')
        self.assertEqual(classify_reward('university_month_profit',1,50,[('commission_expense',50,0),('ambassador_payable',0,50)]),'replacement_pool_accrual')
    def test_paid_and_unpaid_reversal(self):
        self.assertEqual(classify_reward('commercial_commission',1,60,[('commission_expense',0,60),('ambassador_payable',20,0),('ambassador_receivable',40,0)],reversal=True,recovery=40,cumulative=70,original_amount=100),'reward_ledger_reversal')
    def test_reject_unbalanced_conflicting_and_duplicate(self):
        original=[('commission_expense',200,0),('ambassador_payable',0,200)]
        for lines in [original+[('commission_expense',1,0),('ambassador_payable',0,1)],original+[('commission_expense',0,1),('ambassador_payable',1,0)],original[:1],[('commission_expense',200,0),('student_referral_payable',0,200)]]:
            with self.subTest(lines=lines),self.assertRaises(ValueError):classify_reward('commercial_commission',1,200,lines)
        with self.assertRaises(ValueError):classify_reward('commercial_commission',1,60,[('commission_expense',0,60),('ambassador_payable',60,0)],reversal=True,cumulative=110,original_amount=100)
    def test_conservation_and_pool_separation(self):
        rows=[(1,'commission_expense',100,0),(2,'commission_expense',0,30),(3,'commission_expense',90,0),(4,'commission_expense',0,10)]
        kinds=['reward_ledger_accrual','reward_ledger_reversal','replacement_pool_accrual','replacement_pool_reversal']
        witnesses=[dict(line_id=i,account=a,signed_kobo=d-c,source_kind=k,source_id=i) for (i,a,d,c),k in zip(rows,kinds)]
        result=cost_evidence_inventory(rows,witnesses)
        self.assertEqual(result['other_reward_ledger_net_kobo'],70)
        self.assertEqual(result['replacement_pool_net_kobo'],80)
        self.assertEqual(result['rows'][0]['evidenced_kobo'],150)
        self.assertFalse(result['payout_authorized'])
        with self.assertRaises(ValueError):cost_evidence_inventory(rows,[*witnesses[:2],{**witnesses[2],'source_id':1},witnesses[3]])
        with self.assertRaises(ValueError):cost_evidence_inventory(rows,[{**witnesses[0],'source_kind':'reward_ledger_reversal'},*witnesses[1:]])
