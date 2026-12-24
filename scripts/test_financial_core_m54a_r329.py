"""Portable M54A: actual production rules and extracted orchestration against synthetic stores."""
import hashlib,json,unittest
from datetime import datetime,timezone,timedelta
from contextlib import nullcontext
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from accounts.university_profit_rules_m54a import monthly_period,allocate_review
from accounts.financial_core_rules_m14 import legacy_pool_period
from scripts.test_m30c_r205 import extract
NOW=datetime(2027,2,1,0,tzinfo=timezone.utc)
START=datetime(2026,12,31,23,tzinfo=timezone.utc); END=datetime(2027,1,31,23,tzinfo=timezone.utc)
LINES=[(1,'subscription_revenue',0,100000),(2,'subscription_revenue',10000,0),(3,'commission_expense',15000,0),(4,'hosting_expense',20000,0),(5,'commission_expense',0,5000),(6,'tax_expense',5000,0)]

def row(i,*parts):return {'line_id':i,'parts':[{'university_id':u,'amount_kobo':v} for u,v in parts]}
ALLOC=[row(1,(1,70000),(2,30000)),row(2,(1,10000)),row(3,(1,15000)),row(4,(1,10000),(2,10000)),row(5,(1,5000)),row(6,(2,5000))]
class MonthRules(unittest.TestCase):
 def test_lagos_month(self):
  a,b=monthly_period(START,END,NOW);self.assertEqual((a.month,a.day,a.hour,b.month,b.day,b.hour),(1,1,0,2,1,0))
  for s,e,n in ((START+timedelta(seconds=1),END,NOW),(START,END+timedelta(days=1),NOW),(START,START,NOW),(START,END,START),(START.replace(tzinfo=None),END,NOW),(START,END+timedelta(days=28),NOW)):
   with self.subTest(s=s,e=e),self.assertRaises(ValueError):monthly_period(s,e,n)
 def test_conservation_refunds_reversals_and_no_reserve_assumption(self):
  a=allocate_review(LINES,ALLOC,[1,2]);r=a['rows'];self.assertEqual([(x['revenue_kobo'],x['expenses_kobo'],x['accounting_surplus_kobo'],x['candidate_pool_before_approved_reserve_kobo']) for x in r],[(60000,20000,40000,10000),(30000,15000,15000,3750)])
  self.assertFalse(a['payout_authorized']);self.assertFalse(a['money_moved']);self.assertTrue(a['all_lines_attributed'])
 def test_unassigned_not_pool(self):
  a=allocate_review(LINES,ALLOC[:-1]+[row(6,(None,5000))],[1,2]);self.assertFalse(a['all_lines_attributed']);self.assertIsNone(a['rows'][-1]['candidate_pool_before_approved_reserve_kobo'])
 def test_loss_not_cross_subsidized(self):
  a=allocate_review([(1,'subscription_revenue',0,1000),(2,'hosting_expense',900,0)],[row(1,(1,1000)),row(2,(2,900))],[1,2]);self.assertEqual([r['candidate_pool_before_approved_reserve_kobo'] for r in a['rows']],[250,0])
 def test_duplicate_missing_bad_scope_or_amount(self):
  invalid=[ALLOC[:-1],ALLOC[:-1]+[ALLOC[0]],ALLOC[:-1]+[row(6,(1,1))],ALLOC[:-1]+[row(6,(1,5001))],ALLOC[:-1]+[row(6,(999,5000))],ALLOC[:-1]+[row(6,(1,2500),(1,2500))],ALLOC[:-1]+[row(6,(True,5000))],ALLOC[:-1]+[row(6,(1,True))],ALLOC[:-1]+[row(6,(1,-5000))],ALLOC[:-1]+[row(6,(1,0))],ALLOC[:-1]+[row(6,(1,5000.0))],ALLOC[:-1]+[row(True,(1,5000))]]
  for value in invalid:
   with self.subTest(value=value),self.assertRaises(ValueError):allocate_review(LINES,value,[1,2])
 def test_bad_canonical_lines(self):
  for source in (LINES+LINES[:1],[(1,'bank',1,0)],[(1,'hosting_expense',1,1)],[(1,'hosting_expense',0,0)],[(1,'hosting_expense',True,0)]):
   with self.subTest(source=source),self.assertRaises(ValueError):allocate_review(source,[row(x[0],(1,max(x[2],x[3]))) for x in source],[1,2])

class ReviewService(unittest.TestCase):
 def setUp(self):
  self.actor=object();self.owner=Mock();self.evidence=Mock();self.report={'period':{'balanced':True,'unclassified_accounts':[]},'statement_unmatched_count':0,'income_statement':{'revenue_kobo':90000,'expenses_kobo':35000,'surplus_kobo':55000}}
  self.close=NS(closed_before=END);self.journal=Mock();self.journal.filter.return_value.order_by.return_value.values_list.return_value=[(*r,f'entry-{r[0]}') for r in LINES]
  self.attachment=Mock();self.attachment.filter.return_value.exists.return_value=True
  self.env=extract({'review'},dict(hashlib=hashlib,json=json,owner=self.owner,monthly_period=monthly_period,timezone=NS(now=lambda:NOW),financial_snapshot=lambda:nullcontext(True),FinanceClose=NS(objects=NS(filter=lambda **k:NS(first=lambda:self.close))),_statements=lambda *a:self.report,JournalLine=NS(objects=self.journal),University=NS(objects=NS(order_by=lambda *a:NS(values_list=lambda *b:[(1,'A'),(2,'B')]))),FinanceAttachment=NS(objects=self.attachment),source_evidence=self.evidence,allocate_review=allocate_review,MAX_LINES=5000,REVENUE={'subscription_revenue'},EXPENSES={'commission_expense','hosting_expense','tax_expense'}),path='backend/accounts/university_profit_review_m54a.py')
  self.fn=self.env['review']
 def test_inventory_then_exact_candidate(self):
  inv=self.fn(self.actor,START,END);self.assertIsNone(inv['allocation']);self.evidence.assert_not_called()
  r=self.fn(self.actor,START,END,allocation_json=json.dumps(ALLOC),methodology_sha256='a'*64,expected_inventory=inv['inventory_sha256']);self.assertFalse(r['payout_authorized']);self.assertEqual(r['allocation']['line_count'],6);self.evidence.assert_called_once_with('a'*64);self.attachment.filter.assert_called_once_with(sha256='a'*64,uploaded_by=self.actor)
 def test_stale_changed_closed_and_unauthorized(self):
  inv=self.fn(self.actor,START,END);kwargs=dict(allocation_json=json.dumps(ALLOC),methodology_sha256='a'*64,expected_inventory=inv['inventory_sha256'])
  with self.assertRaises(ValueError):self.fn(self.actor,START,END,**{**kwargs,'expected_inventory':'old'})
  self.evidence.assert_not_called();self.attachment.filter.return_value.exists.return_value=False
  with self.assertRaises(ValueError):self.fn(self.actor,START,END,**kwargs)
  self.owner.side_effect=PermissionError('not owner');self.journal.reset_mock()
  with self.assertRaises(PermissionError):self.fn(self.actor,START,END)
  self.journal.filter.assert_not_called()
 def test_unclosed_unreconciled_or_inconsistent(self):
  self.close.closed_before=START
  with self.assertRaises(ValueError):self.fn(self.actor,START,END)
  self.close.closed_before=END;self.report['statement_unmatched_count']=1
  with self.assertRaises(ValueError):self.fn(self.actor,START,END)
  self.report['statement_unmatched_count']=0;self.env['financial_snapshot']=lambda:nullcontext(False)
  with self.assertRaises(ValueError):self.fn(self.actor,START,END)
 def test_inconsistent_totals(self):
  inv=self.fn(self.actor,START,END);self.report['income_statement']['expenses_kobo']+=1
  with self.assertRaises(ValueError):self.fn(self.actor,START,END,allocation_json=json.dumps(ALLOC),methodology_sha256='a'*64,expected_inventory=inv['inventory_sha256'])

class LegacyWriter(unittest.TestCase):
 def setUp(self):
  self.store=Mock();self.store.select_for_update.return_value.filter.return_value.first.return_value=None
  self.batch=Mock();self.close=Mock();self.journal=Mock(side_effect=RuntimeError('journal boundary reached'));self.at=NS(pk=7,university_id=2,user_id='student');self.user=NS(pk='student');self.uni=NS(pk=2);self.policy=NS(pk=3)
  self.env=extract({'create_accrual'},dict(transaction=NS(atomic=lambda fn:fn),_lock_business=Mock(),RewardLedgerEntryM14=NS(CATEGORIES=[('campus_revenue',''),('annual_profit_share',''),('personal_commission','')],objects=self.store),_payable_account=lambda *a:'ambassador_payable',CampusRevenueBatchM14=NS(objects=self.batch),AnnualProfitShareCloseM14=NS(objects=self.close),legacy_pool_period=legacy_pool_period,_posting_date=lambda x:x,timezone=NS(now=lambda:NOW),post_journal=self.journal,_journal_reference=lambda *a:'test',Sum=lambda *a:'sum'),path='backend/accounts/financial_core_m14.py')
  self.fn=self.env['create_accrual'];self.kw=dict(category='campus_revenue',beneficiary=self.user,source_key='campus-evidence:1:appointment:7',source_type='campus_settlement',source_id=1,amount_kobo=100,policy=self.policy,appointment=self.at,university=self.uni,occurred_at=NOW)
 def test_new_legacy_campus_cannot_post(self):
  b=NS(evidence=NS(bank_at=NOW,campus_attribution_verified=True,university_id=2),allocations=[{'appointment_id':7,'beneficiary_id':'student','amount_kobo':100}]);self.batch.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value=b
  with self.assertRaises(ValueError):self.fn(**self.kw)
  self.journal.assert_not_called()
 def test_valid_historical_source_reaches_posting_and_conflict_denied(self):
  date=datetime(2026,12,12,tzinfo=timezone.utc);b=NS(evidence=NS(bank_at=date,campus_attribution_verified=True,university_id=2),allocations=[{'appointment_id':7,'beneficiary_id':'student','amount_kobo':100}]);self.batch.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value=b
  with self.assertRaisesRegex(RuntimeError,'journal boundary reached'):self.fn(**{**self.kw,'occurred_at':date})
  self.journal.reset_mock()
  with self.assertRaises(ValueError):self.fn(**{**self.kw,'occurred_at':date,'amount_kobo':101})
  self.journal.assert_not_called()
 def test_annual_new_and_overbooked_denied(self):
  kw={**self.kw,'category':'annual_profit_share','source_type':'annual_profit_close','source_key':'profit-close:1:appointment:7'};c=NS(period_end=NOW,pool_kobo=100);self.close.select_for_update.return_value.filter.return_value.first.return_value=c
  with self.assertRaises(ValueError):self.fn(**kw)
  c.period_end=datetime(2026,12,10,tzinfo=timezone.utc);self.store.filter.return_value.aggregate.return_value={'n':1}
  with self.assertRaises(ValueError):self.fn(**kw)
  self.journal.assert_not_called()
 def test_existing_identical_replay_remains_valid(self):
  r=NS(category='campus_revenue',beneficiary_id='student',amount_kobo=100,source_type='campus_settlement',source_id=1,policy_id=3,appointment_id=7,university_id=2,window_start=None,window_end=None,metadata={});self.store.select_for_update.return_value.filter.return_value.first.return_value=r
  self.assertIs(self.fn(**self.kw),r);self.journal.assert_not_called();self.batch.select_for_update.assert_not_called()

class BankAttribution(unittest.TestCase):
 def setUp(self):
  from accounts.university_profit_rules_m54a import bank_subscription_attribution
  self.fn=bank_subscription_attribution
  self.expected=[('paystack',1,7),('opay',2,8),('google',1,9)]
  self.rows=[dict(provider=p,source_id=s,settlement_id=b,gross_kobo=30000,net_kobo=29000,bank_at=START,university_id=u,membership_verified_at=START if u else None,campus_attribution_verified=bool(u)) for (p,s,b),u in zip(self.expected,[1,1,None])]
 def run_rows(self,expected=None,rows=None):
  return self.fn(self.expected if expected is None else expected,self.rows if rows is None else rows,START,END)
 def test_exact_cross_provider_receipts_and_unassigned(self):
  r=self.run_rows();self.assertEqual(r['payment_count'],3);self.assertEqual([(x['university_id'],x['payments'],x['bank_net_kobo']) for x in r['rows']],[(1,2,58000),(None,1,29000)]);self.assertFalse(r['all_receipts_attributed']);self.assertFalse(r['money_moved']);self.assertFalse(r['payout_authorized']);self.assertIn('not_profit',r['basis'])
 def test_missing_duplicate_and_foreign_sources(self):
  for rows in (self.rows[:-1],self.rows+[self.rows[0]],self.rows[:-1]+[{**self.rows[-1],'source_id':17}],self.rows[:-1]+[{**self.rows[-1],'settlement_id':7}]):
   with self.subTest(rows=rows),self.assertRaises(ValueError):self.run_rows(rows=rows)
  with self.assertRaises(ValueError):self.run_rows(expected=self.expected+[self.expected[0]])
 def test_invalid_historical_attribution_and_money(self):
  for change in ({'membership_verified_at':START+timedelta(seconds=1)},{'university_id':None},{'university_id':True},{'campus_attribution_verified':False},{'bank_at':END},{'bank_at':START.replace(tzinfo=None)},{'net_kobo':30001},{'net_kobo':True}):
   with self.subTest(change=change),self.assertRaises(ValueError):self.run_rows(rows=[{**self.rows[0],**change}]+self.rows[1:])
 def test_empty_is_explicit_no_payment(self):
  r=self.run_rows(expected=[],rows=[]);self.assertEqual(r['payment_count'],0);self.assertEqual(r['rows'],[]);self.assertFalse(r['payout_authorized'])
 def test_wiring_and_readonly_boundary(self):
  from pathlib import Path
  root=Path(__file__).resolve().parents[1];source=(root/'backend/accounts/university_profit_review_m54a.py').read_text();fn=source.split('def bank_inventory(',1)[1];self.assertLess(fn.index('owner(actor)'),fn.index('BankSettlementPayment.objects.filter'));self.assertIn('financial_snapshot()',fn);self.assertIn('_verify_evidence(evidence,read_only=True)',fn);self.assertIn('_receipt_for_evidence(evidence)',fn);self.assertIn('GoogleSettlementAllocationM01.objects.filter',fn)
  for forbidden in ('post_journal(','create_accrual(','objects.create(','objects.update(','payout('):self.assertNotIn(forbidden,fn)
  self.assertIn('university_profit_bank_inventory_m54a',(root/'backend/accounts/business_views_m09.py').read_text());self.assertIn('university_profit_bank_inventory_m54a',(root/'backend/accounts/templates/accounts/business_m09.html').read_text())
