import unittest
from datetime import datetime, timezone, timedelta
from accounts.community_outreach_reporting_rules_m48c import *
NOW=datetime(2026,12,15,tzinfo=timezone.utc)
class OutreachReportR323(unittest.TestCase):
 def test_department_aggregates(self):
  d={'department_code':'me','department':'Mechanical','events':2,'checkins':3,'participants':2}
  self.assertEqual(summarize_outreach([d]),[d]);self.assertEqual(summarize_outreach([]),[])
  for rows in ([d,d],[dict(d,participants=4)],[dict(d,events=0)],[dict(d,checkins=True)]):
   with self.assertRaises(ValueError):summarize_outreach(rows)
 def test_anonymous_ties_and_suppression(self):
  rows=[{'member':i,'events':n,'checkins':n*2} for i,n in enumerate([3,3,2,1,1])]
  a=anonymous_ranking(rows);self.assertEqual(a,{'suppressed':False,'ranks':[{'rank':1,'events':3,'checkins':6,'tied':2},{'rank':3,'events':2,'checkins':4,'tied':1},{'rank':4,'events':1,'checkins':2,'tied':2}]})
  self.assertEqual(anonymous_ranking(rows[:4]),{'suppressed':True,'ranks':[]})
  self.assertTrue(anonymous_ranking(rows[:4]+[dict(rows[4],events=0,checkins=0)])['suppressed'])
  for vals in (rows+[rows[0]],[dict(rows[0],events=0)]+rows[1:]):
   with self.assertRaises(ValueError):anonymous_ranking(vals)
  with self.assertRaises(ValueError):anonymous_ranking(rows,minimum_population=1)
  self.assertEqual(len(anonymous_ranking([{'member':i,'events':100-i,'checkins':0} for i in range(50)])['ranks']),20)
 def test_retention_windows(self):
  self.assertIsNone(retention_window(NOW-timedelta(days=7),7,NOW));self.assertEqual(retention_window(NOW-timedelta(days=8),7,NOW),(NOW-timedelta(days=1),NOW))
  self.assertEqual(retention_window(NOW-timedelta(days=31),30,NOW),(NOW-timedelta(days=1),NOW))
  self.assertEqual(retention_summary(10,4,2),{'mature':10,'observable':4,'returned':2,'unknown':6,'percent':50.0})
  self.assertIsNone(retention_summary(10,0,0)['percent'])
  with self.assertRaises(ValueError):retention_summary(10,2,3)
 def history(self):
  return [dict(provider='paystack',source_id=i,gross_kobo=70000,net_kobo=68000,service_start=NOW-timedelta(days=days),service_end=NOW-timedelta(days=days-30),bank_at=NOW-timedelta(days=days)) for i,days in [(1,90),(2,60)]]
 def test_exact_local_renewal(self):
  h=self.history();r={('paystack',1):0,('paystack',2):0};j=NOW-timedelta(days=95)
  self.assertEqual(renewal_outcome(h,r,NOW,j),'renewed')
  self.assertEqual(renewal_outcome(h,{**r,('paystack',2):70000},NOW,j),'no_recorded_renewal')
  self.assertEqual(renewal_outcome(h,{k:70000 for k in r},NOW,j),'no_retained_period')
  self.assertEqual(renewal_outcome(h,r,NOW-timedelta(days=31),j),'immature')
  self.assertEqual(renewal_summary(['renewed','no_recorded_renewal','unknown','immature'])['percent'],50)
 def test_bad_renewal_evidence(self):
  h=self.history();r={('paystack',1):0,('paystack',2):0};j=NOW-timedelta(days=95)
  for hist,refunds in [(h,{}),(h,{**r,('paystack',1):80000}),(h+[h[0]],r),([h[0],dict(h[1],service_start=h[0]['service_start'])],r),([dict(h[0],bank_at=NOW+timedelta(days=1)),h[1]],r)]:
   with self.assertRaises(ValueError):renewal_outcome(hist,refunds,NOW,j)
if __name__=='__main__':unittest.main()
