"""Portable rule and source contract tests; ORM behavior is separately staged."""
import ast, pathlib, sys, unittest, copy
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.university_ad_pricing_m27a import matches, quote, validate_snapshot, validate_invoice
from accounts.campaign_accounting_m27a import commission_totals,direct_projection,receipt_partition
from accounts.campaign_finance_rules_r65 import balances

def read(name):return (ROOT/name).read_text()
class Rules(unittest.TestCase):
 def test_selection_changes(self):
  self.assertTrue(matches(2,[1,2,2]));self.assertFalse(matches(3,[1,2]));self.assertTrue(matches(1,[1,2]));self.assertFalse(matches(None,[1,2]));self.assertFalse(matches(True,[1,2]));self.assertFalse(matches('1',[1,2]))
 def test_invalid_target(self):
  for values in ([],[True],[0],['1']):
   with self.assertRaises(ValueError):matches(1,values)
 def test_quote_and_invoice_immutable(self):
  q=quote([2,1,2],[1,2]);d={'university':1,'university_ids':[1,2],'university_ad_quote':q,'terms':{'kind':'event','days':5,'amount_kobo':900000}}
  self.assertEqual(validate_invoice(d,{'university_ad_quote':q,'total_kobo':900000}),q)
  bad=copy.deepcopy(d);bad['university_ids']=[1,3]
  with self.assertRaises(ValueError):validate_snapshot(bad)
 def test_liability_review_when_overallocated(self):
  v=commission_totals(900000,225000,75000,0,0,160000,10000);self.assertTrue(v['commission_review_required']);self.assertEqual(v['commission_net_kobo'],150000)
 def test_partial_deferred_and_commission(self):
  state=balances(900000,0,[('provider_receive',900000,10000),('recognize_period',180000,'')]);c=commission_totals(900000,225000,0,0,0,0,0);r=direct_projection(state,c)
  self.assertEqual(r['deferred_kobo'],720000);self.assertEqual(r['recognized_revenue_kobo'],180000);self.assertEqual(r['fees_kobo'],10000)
 def test_receipt_partition(self):
  self.assertEqual(receipt_partition(900000,700000,200000,1100000),{'positive_bank_backed_gross_kobo':700000,'nonpositive_or_netted_gross_kobo':200000,'provider_verified_pending_kobo':200000})
  with self.assertRaises(ValueError):receipt_partition(900000,700000,0)
  with self.assertRaises(ValueError):receipt_partition(900000,900000,0,800000)
  self.assertEqual(receipt_partition(0,0,0,None)['provider_verified_pending_kobo'],0)
class Wiring(unittest.TestCase):
 def test_owned_preference(self):
  s=read('backend/accounts/university_preference_m27a.py');self.assertIn('pk=user.pk,is_active=True',s);self.assertIn('select_for_update()',s);self.assertIn("update_fields=['selected_university','updated_at']",s);self.assertNotIn('AcademicMembership',s)
  s=read('backend/accounts/university_preference_views_m27a.py');self.assertIn("set(request.data.keys())!={'university_id'}",s);self.assertIn('_marker_valid(request)',s);self.assertIn('private, no-store',s)
 def test_payment_publication_target_contract(self):
  s=read('backend/accounts/university_ad_pricing_m27a.py');self.assertIn("values_list('selected_university_id'",s)
  for f in ('campaigns_r64','campaign_finance_r65','campaign_checkout_r66','listing_service_r163'):self.assertIn('require_sellable(',read('backend/accounts/'+f+'.py'))
  self.assertIn('University ad requires its immutable direct invoice',read('backend/accounts/campaigns_r64.py'))
 def test_serve_click_media_recheck(self):
  s=read('backend/accounts/campaign_delivery_r65.py');self.assertIn('student_match(user,data)',s);self.assertGreaterEqual(s.count('permitted(user,'),4);self.assertIn("access['paid_access']",s)
 def test_accounting_existing_services(self):
  s=read('backend/accounts/campaign_accounting_m27a.py');self.assertIn('audited=agreement_state(agreement)',s);self.assertIn('received=state(agreement)',s);self.assertIn('commission_reserved_kobo',s);self.assertIn('commission_paid_kobo',s);self.assertIn('fees<earned_fees',s);self.assertNotIn('post_journal(',s)
  self.assertIn("agreement_projection(c['id'],c['agreement'])",read('backend/accounts/campaign_views_r64.py'))
  self.assertIn('Audited agreement accounting',read('backend/accounts/templates/accounts/commercial_owner_r64.html'))
 def test_reward_release_checks_actual_claim_and_recovery(self):
  s=read('backend/accounts/financial_core_m14.py');release=s.split('def release_held_rewards(',1)[1].split('def _commercial_withdrawal_guard(',1)[0];self.assertIn("entry.source_type in ('m26a_campaign_commission','m26a_campaign_commission_recovery')",release);self.assertIn('_commercial_withdrawal_guard(entry)',release)
  s=read('backend/accounts/campaign_accounting_m27a.py');self.assertIn('_validate_claim_entry(entry,claim',s);self.assertIn('Campaign reversal journal mismatch',s)
  s=read('backend/accounts/business_acquisition_m26a.py');self.assertIn('entries=[claim.ledger_entry,*recovery_entries]',s);self.assertIn('part=min(remaining,_entry_net(entry))',s)
 def test_clients_and_migration(self):
  self.assertIn('0070_self_selected_university_m27a.py',[p.name for p in (ROOT/'backend/accounts/migrations').glob('*.py')]);self.assertIn('selected_university_id',read('backend/cwic/privacy_export055.py'));self.assertIn('universityPreferenceM27A',read('mobile/lib/screens/profile_screen.dart'));self.assertIn('cw_university_preference_m27a',read('backend/accounts/templates/accounts/student_profile_r249.html'))
  self.assertIn('student_hub_web_r249.profile',read('backend/config/urls.py'))
  self.assertIn("screen='profile_r249'",read('backend/accounts/student_hub_web_r249.py'))
  self.assertIn("fresh_content_state(request.user,'account',rights=True)",read('backend/accounts/student_hub_web_r249.py'))
  self.assertIn('@csrf_protect',read('backend/accounts/university_preference_views_m27a.py'))
  self.assertIn('_marker_valid(request)',read('backend/accounts/university_preference_views_m27a.py'))
if __name__=='__main__':unittest.main(verbosity=2)
