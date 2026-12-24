"""Focused portable arithmetic and integration-contract tests, no database claim."""
import sys, unittest, pathlib, ast, copy
from datetime import datetime, timedelta, timezone
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts import university_ad_pricing_m27a as price
from accounts.campaign_accounting_m27a import commission_totals,direct_projection,period_delta,reviewed_period
from accounts.campaign_finance_rules_r65 import balances,project
from accounts.business_acquisition_rules_m26a import product_type,university_ad_commission,listing_commission
START=datetime(2027,1,1,tzinfo=timezone.utc);END=START+timedelta(days=5)
class Pricing(unittest.TestCase):
 def test_default_prices(self):
  for n,amount in enumerate((700000,900000,1100000,1300000,1500000),1):
   q=price.quote(list(range(1,n+1)),range(1,6));self.assertEqual(q['amount_kobo'],amount);self.assertEqual(q['days'],5);self.assertEqual(q['placement_fee_kobo'],0);self.assertFalse(q['auto_renewal'])
 def test_duplicates_are_not_charged_twice(self):
  self.assertEqual(price.quote([2,1,2,1],[1,2]),price.quote([1,2],[1,2]))
 def test_invalid_ids(self):
  for v in ([],[0],[-1],[True],['1'],[1.0],[2],[1]*1001):
   with self.assertRaises(ValueError):price.quote(v,[1])
 def fixture(self):
  return {'terms':{'kind':'campus_business','amount_kobo':900000,'days':5},'university':1,'university_ids':[1,2],'university_ad_quote':price.quote([1,2],[1,2])}
 def test_snapshot_and_invoice(self):
  d=self.fixture();q=d['university_ad_quote'];self.assertEqual(price.validate_invoice(d,{'total_kobo':900000,'university_ad_quote':q}),q)
  for key,val in [('amount_kobo',1),('days',6)]:
   b=copy.deepcopy(d);b['terms'][key]=val
   with self.assertRaises(ValueError):price.validate_snapshot(b)
  for k,v in [('policy_revision','fake'),('university_count',5),('additional_kobo',0),('placement_fee_kobo',100),('auto_renewal',True)]:
   b=copy.deepcopy(d);b['university_ad_quote'][k]=v
   with self.assertRaises(ValueError):price.validate_snapshot(b)
  with self.assertRaises(ValueError):price.validate_invoice(d,{'total_kobo':1,'university_ad_quote':q})
  with self.assertRaises(ValueError):price.validate_invoice(d,{'total_kobo':900000})
 def test_activation_guard_preserves_legacy(self):
  price.require_sellable({'terms':{'amount_kobo':700000}})
  # R169 adds the canonical preference; the old quote-only assertion is superseded.
  self.assertEqual(price.validate_snapshot(self.fixture())['amount_kobo'],900000)
 def test_product_is_exclusive_and_historical(self):
  self.assertEqual(product_type('campus_business',1),'listing');self.assertEqual(product_type('event',1),'university_ad')
  self.assertEqual(product_type('campus_business',1,self.fixture()['university_ad_quote']),'university_ad')
  self.assertEqual(listing_commission(1,200000,100000,4)[0],200000)
  self.assertEqual(university_ad_commission(900000,1,START,None,None)[0],0)
  self.assertEqual(university_ad_commission(900000,2,START+timedelta(days=5),START,START+timedelta(days=120))[0],225000)
  with self.assertRaises(ValueError):product_type('employer',1,self.fixture()['university_ad_quote'])
class Accounting(unittest.TestCase):
 def test_partial_recognition_and_exact_final(self):
  ops=[('receive',700001,'')];state=balances(700001,0,ops)
  delta=period_delta(700001,state,START,END,START+timedelta(days=1));self.assertEqual(delta,140000)
  ops+=[('recognize_period',delta,'')];state=balances(700001,0,ops);self.assertEqual(state['deferred'],560001)
  final=period_delta(700001,state,START,END,END);self.assertEqual(final,560001)
  self.assertEqual(balances(700001,0,ops+[('recognize_period',final,'')])['deferred'],0)
  with self.assertRaises(ValueError):period_delta(700001,state,START,END,START+timedelta(days=1))
 def test_unfunded_and_overrecognition(self):
  state=balances(700000,0,[('receive',350000,'')])
  with self.assertRaises(ValueError):period_delta(700000,state,START,END,END)
  for amount in (700001,):
   with self.assertRaises(ValueError):balances(700000,0,[('receive',700000,''),('recognize_period',amount,'')])
 def test_refund_recognition_conserves_deferred(self):
  ops=[('receive',700000,''),('recognize_period',140000,''),('refund',210000,'fee')]
  state=balances(700000,0,ops);self.assertEqual(state['earned_refund'],140000);self.assertEqual(state['deferred'],490000)
  delta=period_delta(700000,state,START,END,END);self.assertEqual(delta,490000)
  state=balances(700000,0,ops+[('recognize_period',delta,'')]);self.assertEqual(state['net_revenue'],490000);self.assertEqual(state['deferred'],0)
 def test_published_period(self):
  data={'terms':{'kind':'event'},'listing_rate_revision':0,'published_at':START.isoformat(),'starts_at':START.isoformat(),'ends_at':END.isoformat()}
  self.assertEqual(reviewed_period(data,END),(START,END))
  for c in (START,END+timedelta(seconds=1)):
   with self.assertRaises(ValueError):reviewed_period(data,c)
  data['published_at']=None
  with self.assertRaises(ValueError):reviewed_period(data,END)
 def test_ledger_projection(self):
  state=balances(900000,0,[('provider_receive',900000,10000),('recognize_period',900000,''),('provider_refund',300000,300000),('tax_assess',20000,''),('direct_cost',10000,'')])
  comm=commission_totals(900000,225000,75000,0,0,100000,0);result=direct_projection(state,comm)
  self.assertEqual(result['gross_settled_kobo'],900000);self.assertEqual(result['recognized_revenue_kobo'],600000);self.assertEqual(result['commission_net_kobo'],150000);self.assertEqual(result['net_retained_kobo'],410000)
 def test_bad_or_overallocated_commissions(self):
  for args in ((900000,900001,0,0,0,0,0),(900000,225000,225001,0,0,0,0),(900000,225000,75000,75001,0,0,0),(900000,True,0,0,0,0,0)):
   with self.assertRaises(ValueError):commission_totals(*args)
  self.assertTrue(commission_totals(900000,225000,75000,0,0,150001,0)['commission_review_required'])
  self.assertEqual(commission_totals(900000,225000,75000,25000,5000,0,0)['commission_net_kobo'],170000)
 def test_journals_balance(self):
  for _,lines in project(700000,0,[('receive',700000,''),('recognize_period',140000,''),('refund',100000,'fee')]):
   self.assertEqual(sum(d for _,d,c in lines),sum(c for _,d,c in lines))
class Contracts(unittest.TestCase):
 def read(self,name):return (ROOT/name).read_text()
 def test_payment_and_publication_gate(self):
  for f in ('campaigns_r64','campaign_finance_r65','campaign_checkout_r66','listing_service_r163'):
   self.assertIn('require_sellable(',self.read('backend/accounts/'+f+'.py'))
  self.assertIn('validate_invoice(c.payload,invoice.payload)',self.read('backend/accounts/campaign_checkout_r66.py'))
 def test_withdrawal_routes_actual_claim(self):
  self.assertIn('return require_campaign_withdrawal(entry)',self.read('backend/accounts/financial_core_m14.py'))
  s=self.read('backend/accounts/campaign_accounting_m27a.py');self.assertIn('claim.ledger_entry_id!=entry.pk',s);self.assertIn("provider_hold(claim.campaign_identity)",s);self.assertIn('movement.statement.signed_kobo<=0',s)
 def test_owner_only_adjustment_and_read(self):
  s=self.read('backend/cwic/owner_finance053.py');self.assertIn("if action=='nonbank_adjustment_m27a'",s);self.assertIn('if not fresh(request):return HttpResponseForbidden',s)
  s=self.read('backend/cwic/finance055k.py');self.assertIn("if signed_kobo:",s);self.assertIn("Reference belongs to a zero-value review",s);self.assertIn("record_event(key=key,kind='finance.nonbank_adjustment_m27a'",s)
  s=self.read('backend/accounts/campaign_views_r64.py');self.assertIn('if not owner(request):return HttpResponseForbidden()',s);self.assertIn('verified_claim_projection(c[\'id\'],state=c[\'direct\'])',s)
 def test_period_is_pinned_to_revision_and_reconciled(self):
  s=self.read('backend/accounts/campaign_finance_r65.py');self.assertIn("pub=DomainEvent.objects.get(pk=x['publication_revision']",s);self.assertIn('n!=period_delta(',s);self.assertIn("if operation in ('recognize','recognize_period','prize') and provider_hold",s)
if __name__=='__main__':unittest.main(verbosity=2)
