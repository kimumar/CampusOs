import unittest
from pathlib import Path
from accounts.university_profit_rules_m54a import commercial_journal_attribution as reconcile

class CommercialInventory(unittest.TestCase):
 def setUp(self):
  self.lines=[(1,10,0,10000),(2,11,2000,0),(3,12,0,5000)]
  self.rows=[dict(line_id=l,journal_id=j,kind=k,source_id=s,agreement_id=a,referral_university_id=u,amount_kobo=n) for l,j,k,s,a,u,n in [(1,10,'earned',1,4,7,10000),(2,11,'refund',1,3,7,2000),(3,12,'earned',2,5,8,5000)]]
 def test_refund_can_be_from_earlier_month_and_not_assumed_profit(self):
  r=reconcile(self.lines,self.rows);self.assertEqual(r['rows'],[dict(referral_university_id=7,earned_kobo=10000,refund_kobo=2000),dict(referral_university_id=8,earned_kobo=5000,refund_kobo=0)]);self.assertTrue(r['unassigned_eligible_profit_attribution']);self.assertFalse(r['payout_authorized']);self.assertFalse(r['money_moved'])
 def test_reject_missing_duplicate_forged_wrong_side(self):
  for rows in [self.rows[:-1],self.rows+[self.rows[0]], [{**self.rows[0],'journal_id':99}]+self.rows[1:], [{**self.rows[0],'kind':'refund'}]+self.rows[1:], [{**self.rows[0],'amount_kobo':10001}]+self.rows[1:],self.rows[:2]+[{**self.rows[2],'source_id':1}], [{**self.rows[0],'referral_university_id':True}]+self.rows[1:]]:
   with self.subTest(rows=rows),self.assertRaises(ValueError):reconcile(self.lines,rows)
  with self.assertRaises(ValueError):reconcile(self.lines+[self.lines[0]],self.rows)
 def test_empty_and_refund_only(self):
  self.assertEqual(reconcile([],[])['rows'],[]);r=reconcile(self.lines[1:2],self.rows[1:2]);self.assertEqual(r['rows'][0]['refund_kobo'],2000);self.assertEqual(r['rows'][0]['earned_kobo'],0)
 def test_owner_and_exact_period_wiring(self):
  root=Path(__file__).resolve().parents[1];s=(root/'backend/accounts/university_profit_review_m54a.py').read_text().split('def commercial_inventory(',1)[1]
  self.assertLess(s.index('owner(actor)'),s.index('JournalLine.objects.filter'));self.assertIn('entry__occurred_at__gte=start,entry__occurred_at__lt=end',s);self.assertIn('refund_time(row)!=j.occurred_at',s);self.assertIn('validated_part(',s);self.assertIn('financial_snapshot()',s)
  for forbidden in ('post_journal(','create_accrual(','objects.create(','objects.update(','payout('):self.assertNotIn(forbidden,s)
  for f in ('backend/accounts/business_views_m09.py','backend/accounts/templates/accounts/business_m09.html'):self.assertIn('university_profit_commercial_inventory_m54a',(root/f).read_text())
