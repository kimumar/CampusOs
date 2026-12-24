import unittest
from accounts.university_profit_rules_m54a import cost_evidence_inventory as reconcile
from cwic.finance_rules053 import EXPENSE_ACCOUNTS

class CostInventory(unittest.TestCase):
 def setUp(self):
  self.account=sorted(EXPENSE_ACCOUNTS)[0]
  self.lines=[(1,self.account,1000,0),(2,'tax_expense',200,0),(3,'commercial_direct_cost_expense',300,0),(4,self.account,0,100)]
  self.w=[dict(line_id=i,account=a,signed_kobo=d-c,source_kind=k,source_id=s) for (i,a,d,c),(k,s) in zip(self.lines,[('recorded_bank_expense',1),('tax_assessment',1),('commercial_direct_cost',1),('unresolved',None)])]
 def test_exact_signed_reconciliation(self):
  r=reconcile(self.lines,self.w);self.assertEqual(sum(x['evidenced_kobo'] for x in r['rows']),1500);self.assertEqual(sum(x['unresolved_kobo'] for x in r['rows']),-100);self.assertEqual(r['unresolved_line_count'],1);self.assertFalse(r['payout_authorized']);self.assertFalse(r['money_moved'])
 def test_reject_forgery_and_omission(self):
  for rows in [self.w[:-1],self.w+[self.w[0]],[{**self.w[0],'signed_kobo':1}]+self.w[1:],self.w[:1]+[{**self.w[1],'source_kind':'commercial_direct_cost'}]+self.w[2:],self.w[:3]+[{**self.w[3],'source_id':1}]]:
   with self.subTest(rows=rows),self.assertRaises(ValueError):reconcile(self.lines,rows)
 def test_duplicate_source(self):
  with self.assertRaises(ValueError):reconcile(self.lines+[(5,self.account,1000,0)],self.w+[{**self.w[0],'line_id':5}])
 def test_tax_payment_not_expense(self):
  with self.assertRaises(ValueError):reconcile([(1,'tax_payable',200,0)],[{**self.w[1],'line_id':1,'account':'tax_payable'}])
