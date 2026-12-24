"""Portable new accounting invariants; native behavior tested separately."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.ambassador_prize_rules_r68 import projection,advance_lines
from accounts.campaign_provider_batch_r68 import normalize,match
from accounts.commercial_collection_rules_m15 import collection_lines
from cwic.policy import balanced_posting

class GroupC68(unittest.TestCase):
    def test_reserve_separate_and_balanced(self):
        rows=list(projection(300,[('fund',100,''),('fund',200,''),('pay',175,'winner'),('return',125,'')],{'winner':175}))
        self.assertEqual(sum(d-c for lines in rows for a,d,c in lines if a=='deferred_revenue'),0)
        for lines in rows:
            balanced_posting(lines);self.assertFalse(any(a in ('commercial_revenue','commission_expense','ambassador_payable') for a,d,c in lines))
    def test_reserve_caps_and_duplicate_payment(self):
        bad=[(300,[('fund',301,'')],{}),(300,[('fund',299,''),('pay',200,'a')],{'a':200}),(300,[('fund',300,''),('return',101,'')],{'a':200}),(300,[('fund',300,''),('pay',100,'a'),('pay',100,'a')],{'a':100}),(300,[('fund',100,'')],{'a':200}),(0,[('fund',1,'')],{}),(300,[('fund',300,''),('pay',200,'x')],{'a':200})]
        for cap,ops,awards in bad:
            with self.assertRaises(ValueError):list(projection(cap,ops,awards))
        self.assertEqual(list(projection(0,[],{})),[])
    def test_provider_fee_deducted_before_commission(self):
        a=advance_lines(100000,1500);balanced_posting(a)
        reward,earned=collection_lines(100000,1500,100000-1500-2000-5000)
        self.assertEqual(reward,13725)
        earned=[('deferred_revenue',d,c) if k=='bank' else (k,d,c) for k,d,c in earned];balanced_posting(earned)
        self.assertEqual(sum(d-c for k,d,c in a+earned if k=='deferred_revenue'),0)
        self.assertEqual(sum(d-c for k,d,c in a if k=='processing_expense'),1500)
        for f in [-1,True,100000]:
            with self.assertRaises(ValueError):advance_lines(100000,f)
    def batch(self):
        a='cwc_'+'a'*32;b='cwc_'+'b'*32
        batch={'id':12,'status':'success','domain':'live','currency':'NGN','total_processed':3000,'total_fees':30,'total_amount':2970,'effective_amount':2970,'deductions':None}
        rows=[{'reference':a,'amount':1000,'currency':'NGN'},{'reference':b,'amount':2000,'currency':'NGN'}]
        receipts=[{'reference':a,'gross_kobo':1000,'fee_kobo':10},{'reference':b,'gross_kobo':2000,'fee_kobo':20}]
        return batch,rows,receipts
    def test_independent_batch_readback_exact(self):
        batch,rows,receipts=self.batch();snapshot=normalize(batch,rows);self.assertTrue(match(snapshot,receipts,2970))
        for wrong in [2969,2971,True]:
            with self.assertRaises(ValueError):match(snapshot,receipts,wrong)
        with self.assertRaises(ValueError):match(snapshot,receipts[:1],2970)
        with self.assertRaises(ValueError):match(snapshot,[receipts[0],receipts[0]],2970)
    def test_adjusted_and_mixed_not_guessed(self):
        batch,rows,_=self.batch()
        for update in [{'deductions':[{'amount':10}]},{'effective_amount':2960},{'domain':'test'},{'total_fees':False},{'id':True}]:
            with self.assertRaises(ValueError):normalize({**batch,**update},rows)
        with self.assertRaises(ValueError):normalize(batch,[rows[0],{**rows[1],'reference':'cw_'+'c'*32}])
        with self.assertRaises(ValueError):normalize(batch,rows[:1])
        with self.assertRaises(ValueError):normalize(batch,[rows[0],rows[0]])
    def test_net_deduction_exact_clearing(self):
        from accounts.campaign_finance_rules_r65 import project,balances
        from accounts.campaign_settlement_rules_r67 import batch_lines
        ops=[('provider_allocate',1000,25),('provider_refund_allocate',200,150)]
        rows=[lines for _,lines in project(1000,300,ops)]
        rows.append(batch_lines(775,[('campaign',1000,25)],200))
        for lines in rows:balanced_posting(lines)
        self.assertEqual(sum(d-c for lines in rows for a,d,c in lines if a=='provider_clearing'),0)
        self.assertEqual(balances(1000,300,ops)['deferred'],800)
        for net in (774,776,975):
            with self.assertRaises(ValueError):batch_lines(net,[('campaign',1000,25)],200)
        with self.assertRaises(ValueError):list(project(1000,300,[ops[0],('provider_refund_allocate',400,0)]))
    def test_no_loss_requires_exact_reviewable_outcome(self):
        from accounts.campaign_provider_batch_r68 import no_loss
        p={'reference':'ref','gross_kobo':1000,'status':'resolved','resolution':'declined','amount_kobo':0}
        self.assertTrue(no_loss(p,'ref',1000))
        for patch in ({'amount_kobo':1},{'amount_kobo':False},{'status':'pending'},{'resolution':'accepted'},{'reference':'other'},{'gross_kobo':999},{'linked_dispute':1},{'final_review':True}):
            self.assertFalse(no_loss({**p,**patch},'ref',1000))
    def test_downstream_wiring(self):
        read=lambda path:(ROOT/path).read_text()
        for path,needle in [('campaign_views_r64.py','prize.post'),('campaigns_r64.py',"reserve['funded']==reserve['cap']"),('commercial_collection_m15.py','eligible=amount-tax-cost-processing_fee'),('cost_recovery_m15_r12.py','row.direct_cost_kobo-settlement_processing_fee(row)'),('financial_core_m14.py','_commercial_withdrawal_guard(a.entry)'),('campaign_reversals_r67.py','settle_m15'),('commercial_audit_r67.py','exhaustive=False')]:self.assertIn(needle,read('backend/accounts/'+path))

if __name__=='__main__':unittest.main()
