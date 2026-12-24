"""Portable downstream OWNER1 and financial boundaries; no live payments."""
import unittest
from datetime import datetime,timezone
from types import SimpleNamespace as NS
from unittest.mock import Mock
from accounts.university_profit_close_rules_r349 import compile_close,correction_delta,digest
from scripts.test_m30c_r205 import extract

def row(key,bucket,total,*parts):
    return {'source':key,'bucket':bucket,'amount_kobo':total,'parts':[{'university_id':u,'amount_kobo':n} for u,n in parts]}

def reserve(u,n):return {'university_id':u,'approved_reserve_kobo':n}
def allocation(u,a,n):return {'university_id':u,'appointment_id':a,'amount_kobo':n}

class CloseRules(unittest.TestCase):
    def setUp(self):
        self.sources=[row('subscription:1','settled_revenue_kobo',100000,(1,80000),(2,20000)),
            row('refund:1','refunds_kobo',10000,(1,10000)),
            row('commission:1','commissions_kobo',10000,(1,10000)),
            row('hosting:1','allocated_shared_cost_kobo',10000,(1,5000),(2,5000)),
            row('tax:1','taxes_kobo',5000,(1,5000)),
            row('cost:1','attributable_cost_kobo',20000,(2,20000))]
        self.reserves=[reserve(1,2000),reserve(2,0)]
        self.allocations=[allocation(1,7,6000),allocation(1,8,6000)]
        self.roster={7:1,8:1,9:2}
    def build(self,s=None,r=None,a=None,ro=None):
        return compile_close(self.sources if s is None else s,self.reserves if r is None else r,self.allocations if a is None else a,self.roster if ro is None else ro)
    def test_positive_and_loss_do_not_offset_each_other(self):
        a,b=self.build();self.assertEqual((a['eligible_net_profit_kobo'],a['pool_kobo'],b['eligible_net_profit_kobo'],b['pool_kobo']),(50000,12000,-5000,0))
    def test_no_implicit_reserve_or_distribution(self):
        for reserves in ([],self.reserves[:1],self.reserves+[reserve(1,0)],[reserve(1,2000),reserve(3,0)]):
            with self.subTest(reserves=reserves),self.assertRaises(ValueError):self.build(r=reserves)
        with self.assertRaises(ValueError):self.build(a=[])
    def test_duplicate_economic_component_and_split_conservation(self):
        for sources in (self.sources+[row('refund:1','commissions_kobo',10000,(1,10000))],
                        [row('subscription:1','settled_revenue_kobo',100000,(1,80000),(2,19999))]+self.sources[1:],
                        [row('subscription:1','settled_revenue_kobo',100000,(1,50000),(1,50000))]+self.sources[1:]):
            with self.subTest(sources=sources),self.assertRaises(ValueError):self.build(s=sources)
    def test_cross_university_and_overdistribution_denied(self):
        for a in ([allocation(1,9,12000)],[allocation(1,7,12001)],[allocation(1,7,6000),allocation(1,7,6000)],[allocation(1,7,12000),allocation(2,9,1)]):
            with self.subTest(a=a),self.assertRaises(ValueError):self.build(a=a)
    def test_integer_kobo_and_no_profit_company_pool(self):
        self.assertEqual(compile_close([row('s','settled_revenue_kobo',7,(1,7))],[reserve(1,0)],[allocation(1,7,1)],{7:1})[0]['pool_kobo'],1)
        with self.assertRaises(ValueError):compile_close([row('s','settled_revenue_kobo',True,(1,1))],[reserve(1,0)],[],{})
        self.assertEqual(compile_close([],[],[],{}),[])
    def test_verified_cost_reversal_can_increase_net_profit_without_double_counting(self):
        s=[row('subscription:1','settled_revenue_kobo',100,(1,100)),row('commission-reversed:1','commissions_kobo',-20,(1,-20))]
        r=compile_close(s,[reserve(1,0)],[allocation(1,7,30)],{7:1})
        self.assertEqual(r[0]['eligible_net_profit_kobo'],120)
        with self.assertRaises(ValueError):compile_close([row('bad','commissions_kobo',-20,(1,20))],[reserve(1,0)],[],{})
    def test_corrected_source_results_in_exact_signed_deltas(self):
        old=self.build()
        new=self.build(s=self.sources+[row('refund:2','refunds_kobo',8000,(1,8000))],a=[allocation(1,7,4000),allocation(1,8,6000)])
        self.assertEqual(correction_delta(old,new),[{'university_id':1,'appointment_id':7,'delta_kobo':-2000}])
        self.assertEqual(correction_delta(new,old),[{'university_id':1,'appointment_id':7,'delta_kobo':2000}])
        self.assertEqual(correction_delta(old,old),[])
        self.assertNotEqual(digest(old),digest(new))

class Gates(unittest.TestCase):
    def test_methodology_registry_and_setting_both_required(self):
        start=datetime(2027,1,1,tzinfo=timezone.utc)
        config=NS(CW_UNIVERSITY_MONTHLY_PROFIT_ENABLED=True);registry={}
        env=extract({'_method'},dict(ACCEPTED_METHODOLOGIES=registry,settings=config),path='backend/accounts/university_profit_close_r349.py')
        f=env['_method']
        with self.assertRaises(ValueError):f('a'*64,start)
        verifier=Mock();registry['a'*64]=(start,verifier)
        config.CW_UNIVERSITY_MONTHLY_PROFIT_ENABLED=False
        with self.assertRaises(ValueError):f('a'*64,start)
        config.CW_UNIVERSITY_MONTHLY_PROFIT_ENABLED=True
        self.assertIs(f('a'*64,start),verifier)
        with self.assertRaises(ValueError):f('a'*64,datetime(2026,12,1,tzinfo=timezone.utc))
    def test_direct_accrual_cannot_bypass_gate(self):
        e=extract({'require_accrual'},dict(KIND='k',_method=Mock(side_effect=ValueError('disabled')),DomainEvent=NS(objects=NS(get=lambda **k:NS(payload={'methodology_sha256':'x'})))),path='backend/accounts/university_profit_close_r349.py')['require_accrual']
        kw=dict(beneficiary=object(),source_key='x',source_type='k',source_id=1,amount_kobo=1,policy=object(),appointment=object(),university=object(),window_start=None,window_end=None,metadata={},cash_eligible=False)
        with self.assertRaisesRegex(ValueError,'disabled'):e(**kw)
        with self.assertRaisesRegex(ValueError,'held'):e(**{**kw,'cash_eligible':True})
    def test_owner_approval_uses_same_exact_allocations_as_transfer(self):
        from pathlib import Path
        s=(Path(__file__).resolve().parents[1]/'backend/accounts/withdrawals_m01.py').read_text()
        section=s.split('def review(actor,pk,action',1)[1].split('def confirm(',1)[0]
        self.assertLess(section.index('verify_withdrawal_allocations(row)'),section.index("row.state='approved'"))
    def test_closed_period_and_invalid_reversals_do_not_post_recognition(self):
        from pathlib import Path
        s=(Path(__file__).resolve().parents[1]/'backend/cwic/finance051.py').read_text()
        self.assertIn('verify_reversal_source(r,p)',s);self.assertIn('reversed_gross>gross',s)
        self.assertLess(s.index('posted_at<close.closed_before'),s.index("description='Earned subscription revenue'"))
    def test_new_category_is_distinct_and_bounded(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        for p in ('backend/accounts/models.py','backend/accounts/migrations/0085_university_monthly_profit_r349.py','backend/accounts/financial_core_m14.py'):
            self.assertIn('university_month_profit',(root/p).read_text())
        self.assertLessEqual(len('university_month_profit'),24)
        s=(root/'backend/accounts/university_profit_close_r349.py').read_text()
        self.assertIn('ACCEPTED_METHODOLOGIES={}',s);self.assertIn('reverse_accrual(entry',s);self.assertIn('cash_eligible=False',s)

if __name__=='__main__':unittest.main()
