import sys,unittest,ast
from pathlib import Path
from datetime import datetime,timezone,timedelta
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.community_incentive_rules_m48c import sustainability,referral_findings,CATEGORIES
from accounts.community_training_rules_m48b import founding_training_eligible,context_key,MODULES,grade,digest
class Incentives(unittest.TestCase):
 def setUp(self):
  self.sett=[dict(provider='paystack',source_id=1,gross_kobo=70000,net_kobo=68000,refund_kobo=1000)];self.reward={k:(0,0) for k in CATEGORIES};self.reward['personal_commission']=(20000,5000)
 def test_canonical_totals(self):
  d=sustainability(self.sett,self.reward,consistent=True);self.assertEqual(d['contribution_proxy_kobo'],52000);self.assertEqual(d['net_reward_movement_kobo'],15000)
 def test_incomplete(self):
  for opts in [{},{'unknown':1,'consistent':True}]:self.assertIsNone(sustainability(self.sett,self.reward,**opts)['contribution_proxy_kobo'])
  self.assertIsNone(sustainability([],self.reward,consistent=True)['contribution_proxy_kobo'])
 def test_alert_and_signed_reversal(self):
  self.reward['campus_revenue']=(70000,0);self.assertEqual(sustainability(self.sett,self.reward,consistent=True)['alert'],'reward_movement_exceeds_retained_proxy');self.reward['campus_revenue']=(0,70000);self.assertEqual(sustainability(self.sett,self.reward,consistent=True)['net_reward_movement_kobo'],-55000)
 def test_reject_invalid(self):
  for r in [dict(self.sett[0],net_kobo=80000),dict(self.sett[0],refund_kobo=80000),dict(self.sett[0],gross_kobo=True),dict(self.sett[0],provider='unknown')]:
   with self.assertRaises(ValueError):sustainability([r],self.reward)
  with self.assertRaises(ValueError):sustainability(self.sett*2,self.reward)
  with self.assertRaises(ValueError):sustainability(self.sett,{})
 def row(self,**kw):return dict(dict(commission_id=1,buyer='a',referrer='b',sandbox=False,attribution_matches=True,partner_conflict=False,expected_kobo=5000,amount_kobo=5000,receipt_kobo=30000,period=1),**kw)
 def test_no_unfounded_alert(self):self.assertEqual(referral_findings([self.row()]),[])
 def test_specific_conflicts(self):
  r=self.row(referrer='a',sandbox=True,attribution_matches=False,partner_conflict=True,expected_kobo=None,amount_kobo=40000,period=0);f=referral_findings([r])[0];self.assertEqual(len(f['flags']),7);self.assertNotIn('buyer',f)
 def test_duplicate_and_changed_peer_witness(self):
  a,b,c=self.row(),self.row(commission_id=2),self.row(commission_id=3);x=referral_findings([a,b]);y=referral_findings([a,c]);self.assertEqual(x[0]['flags'],['duplicate_paid_ordinal']);self.assertNotEqual(x[0]['witness'],y[0]['witness']);self.assertEqual(x,referral_findings([b,a]));self.assertEqual(referral_findings([a,self.row(commission_id=2,period=2)]),[])
 def test_witness_tamper(self):self.assertNotEqual(referral_findings([self.row(sandbox=True)])[0]['witness'],referral_findings([self.row(sandbox=True,amount_kobo=5001)])[0]['witness'])
class Training(unittest.TestCase):
 def test_context(self):
  self.assertNotEqual(context_key('community',1),context_key('founding',1))
  for bad in [0,True,-1,'1',2**63]:
   with self.assertRaises(ValueError):context_key('founding',bad)
 def test_founding_eligibility(self):
  now=datetime.now(timezone.utc);base=dict(state='accepted',eligible=True,agreement_valid=True,accepted_at=now,now=now,active_service=False);self.assertTrue(founding_training_eligible(**base))
  for diff in [dict(state='invited'),dict(state='suspended'),dict(state='ended'),dict(state='active'),dict(eligible=False),dict(agreement_valid=False),dict(accepted_at=None),dict(accepted_at=now+timedelta(seconds=1))]:self.assertFalse(founding_training_eligible(**dict(base,**diff)))
  self.assertTrue(founding_training_eligible(**dict(base,state='active',active_service=True)))
 def test_same_curriculum(self):
  for module,(_,_,items) in MODULES.items():self.assertEqual(grade(module,digest(module),[q[2] for q in items],True),(3,3))
 def test_source_routes_and_constraints(self):
  for path in ['community_training_m48b.py','founding_training_m48b.py','community_incentive_m48c.py','growth_campaigns_m03.py','migrations/0083_founding_training_context.py','models.py']:
   ast.parse((ROOT/'backend/accounts'/path).read_text())
  for path in ['backend/accounts/business_views_m09.py','backend/accounts/templates/accounts/ambassador_m12.html','mobile/lib/screens/ambassador_m16_screen.dart']:self.assertIn('training_context',(ROOT/path).read_text())
  for path in ['backend/accounts/models.py','backend/accounts/migrations/0083_founding_training_context.py']:self.assertIn('m48b_training_one_context',(ROOT/path).read_text())
if __name__=='__main__':unittest.main()
