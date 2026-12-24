"""R171 executable portable tests of the actual shared financial rules."""
import unittest, sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from accounts.campaign_finance_rules_r65 import project,balances
from accounts.campaign_accounting_m27a import period_delta,commission_totals

class ChargebackRestoration(unittest.TestCase):
 def check(self,ops,total=700000,prize=0):
  for _,lines in project(total,prize,ops):
   self.assertEqual(sum(d for _,d,c in lines),sum(c for _,d,c in lines))
  return balances(total,prize,ops)
 def test_partial_restore_and_repeat_chargeback(self):
  ops=[('provider_allocate',350000,3500),('provider_allocate',350000,3500),('recognize_period',350000,''),('provider_refund',350000,350000)]
  s=self.check(ops);self.assertEqual((s['returned'],s['net_revenue']),(350000,0))
  ops.append(('chargeback_restore',175000,{'original':3,'fee':175000,'earned':175000}));s=self.check(ops)
  self.assertEqual((s['returned'],s['gross_returned'],s['chargeback_recovered'],s['net_revenue']),(175000,350000,175000,175000))
  ops.append(('chargeback_restore',175000,{'original':3,'fee':175000,'earned':175000}));s=self.check(ops);self.assertEqual((s['returned'],s['net_revenue']),(0,350000))
  ops.append(('provider_refund',700000,700000));s=self.check(ops);self.assertEqual((s['returned'],s['gross_returned'],s['net_revenue'],s['deferred']),(700000,1050000,0,0))
  self.assertEqual(commission_totals(700000,200000,200000,100000,100000,100000,100000)['commission_net_kobo'],0)
 def test_restore_exact_original_prize_and_deferred_buckets(self):
  ops=[('receive',100000,''),('recognize',80000,''),('provider_refund',50000,30000)]
  recovery=('chargeback_restore',35000,{'original':2,'fee':15000,'earned':15000})
  s=self.check(ops+[recovery],100000,20000);self.assertEqual((s['prize_refund'],s['earned_refund'],s['deferred']),(0,15000,20000))
  self.assertEqual(list(project(100000,20000,ops+[recovery]))[-1][1],[('bank',35000,0),('commercial_revenue',0,15000),('deferred_revenue',0,20000)])
 def test_invalid_recovery_original_amount_allocation(self):
  ops=[('receive',700000,''),('recognize_period',140000,''),('provider_refund',350000,350000)]
  for n,b in [(0,{'original':2,'fee':0,'earned':0}),(-1,{'original':2,'fee':0,'earned':0}),(1,{'original':0,'fee':1,'earned':1}),(1,{'original':3,'fee':1,'earned':1}),(140001,{'original':2,'fee':140001,'earned':140001}),(210001,{'original':2,'fee':210001,'earned':0}),(1,{'original':2,'fee':0,'earned':0}),(1,{'original':2,'fee':1,'earned':1,'extra':1})]:
   with self.subTest(n=n,b=b),self.assertRaises(ValueError):self.check(ops+[('chargeback_restore',n,b)])
  restore=('chargeback_restore',350000,{'original':2,'fee':350000,'earned':140000})
  self.check(ops+[restore])
  with self.assertRaises(ValueError):self.check(ops+[restore,restore])
 def test_restored_unearned_fee_recognizes_only_reviewed_period(self):
  start=datetime(2026,1,1,tzinfo=timezone.utc);end=start+timedelta(days=5)
  ops=[('receive',700000,''),('provider_refund',350000,350000),('recognize_period',350000,'')]
  s=self.check(ops);self.assertEqual(s['net_revenue'],350000)
  ops.append(('chargeback_restore',350000,{'original':1,'fee':350000,'earned':0}));s=self.check(ops)
  self.assertEqual((s['net_revenue'],s['deferred']),(350000,350000))
  n=period_delta(700000,s,start,end,end);self.assertEqual(n,350000)
  self.assertEqual(self.check(ops+[('recognize_period',n,'')])['net_revenue'],700000)
 def test_tax_cost_recovery_stays_separate(self):
  ops=[('receive',700000,''),('recognize_period',700000,''),('tax_assess',20000,''),('tax_pay',20000,''),('direct_cost',30000,''),('provider_refund',100000,100000),('tax_recover',5000,''),('cost_recover',10000,''),('chargeback_restore',100000,{'original':5,'fee':100000,'earned':100000})]
  s=self.check(ops);self.assertEqual((s['net_revenue'],s['tax_recovered'],s['cost_recovered'],s['net_contribution']),(700000,5000,10000,665000))
if __name__=='__main__':unittest.main()
