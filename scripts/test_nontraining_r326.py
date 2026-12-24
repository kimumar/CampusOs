import ast,sys,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.community_outreach_reporting_rules_m48c import renewal_outcome,renewal_summary
from accounts.community_incentive_rules_m48c import attribution_findings,journal_sustainability
NOW=datetime(2026,12,15,tzinfo=timezone.utc)
class NonTraining(unittest.TestCase):
 def test_late_bank_not_timely_renewal(self):
  history=[dict(provider='paystack',source_id=i,gross_kobo=70000,net_kobo=68000,service_start=NOW-timedelta(days=days),service_end=NOW-timedelta(days=days-30),bank_at=NOW-timedelta(days=days)) for i,days in [(1,90),(2,60)]]
  refunds={('paystack',1):0,('paystack',2):0};joined=NOW-timedelta(days=95)
  self.assertEqual(renewal_outcome(history,refunds,NOW,joined),'renewed')
  history[1]['bank_at']=NOW-timedelta(days=30);self.assertEqual(renewal_outcome(history,refunds,NOW,joined),'renewed')
  history[1]['bank_at']+=timedelta(seconds=1);self.assertEqual(renewal_outcome(history,refunds,NOW,joined),'no_recorded_renewal')
 def test_coverage_not_churn(self):
  r=renewal_summary(['renewed','no_recorded_renewal','unknown','immature']);self.assertEqual(r['percent'],50);self.assertEqual(r['recorded_nonrenewal_percent'],50);self.assertEqual(r['evidence_coverage_percent'],75)
  self.assertIsNone(renewal_summary(['unknown'])['recorded_nonrenewal_percent']);self.assertIsNone(renewal_summary([])['evidence_coverage_percent'])
 def test_journal_guard(self):
  a=dict(revenue_kobo=100,expenses_kobo=120,surplus_kobo=-20);flags=dict(consistent=True,unmatched=0,unposted=0,unresolved=0)
  self.assertEqual(journal_sustainability(a,**flags)['status'],'recorded_deficit');self.assertEqual(journal_sustainability(a,**flags)['journal_expense_percent'],120)
  for diff in [dict(consistent=False),dict(unmatched=1),dict(unposted=1),dict(unresolved=1)]:
   r=journal_sustainability(a,**dict(flags,**diff));self.assertEqual(r['status'],'review_incomplete');self.assertIsNone(r['journal_surplus_kobo']);self.assertFalse(r['provider_completeness_verified'])
  with self.assertRaises(ValueError):journal_sustainability(dict(a,surplus_kobo=1),**flags)
  with self.assertRaises(ValueError):journal_sustainability(a,**dict(flags,consistent=False,unposted=-1))
 def test_attribution_direct_flags(self):
  a=dict(kind='direct',id=1,buyer='private-a',promoter='private-b',partner_conflict=False,reciprocal=False)
  self.assertEqual(attribution_findings([a]),[])
  b=dict(a,promoter='private-a',partner_conflict=True,reciprocal=True);r=attribution_findings([b])[0];self.assertEqual(r['flags'],['dual_financial_attribution','reciprocal_invitation','self_attribution']);self.assertNotIn('private-a',str(r));self.assertNotEqual(r['witness'],attribution_findings([dict(b,created_at=NOW)])[0]['witness'])
 def test_attribution_organic_and_duplicate(self):
  a=dict(kind='organic',id=1,buyer='a',promoter='b',window_valid=False);b=dict(a,kind='direct',partner_conflict=True,reciprocal=False)
  r=attribution_findings([a,b]);self.assertEqual(r,attribution_findings([b,a]));self.assertEqual(r[1]['flags'],['outside_campaign_authorized_window'])
  for bad in [a|{'id':True},a|{'kind':'unknown'}]:
   with self.assertRaises(ValueError):attribution_findings([bad])
  with self.assertRaises(ValueError):attribution_findings([a,a])
 def test_routes_parse_and_authorize(self):
  for file in ['growth_campaigns_m03.py','community_incentive_m48c.py','community_outreach_reporting_rules_m48c.py']:
   ast.parse((ROOT/'backend/accounts'/file).read_text())
  route=(ROOT/'backend/accounts/growth_campaigns_m03.py').read_text();self.assertIn("elif action=='review_attribution_risk':",route);self.assertIn('locked_owner_write(request)',route);self.assertIn('review_attribution_risk(request.user',route)
if __name__=='__main__':unittest.main()
