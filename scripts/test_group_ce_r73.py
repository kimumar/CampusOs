"""Portable R73 hybrid reviewed settlement and employer intake regression."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.netted_rules_r73 import parse,review_link
from accounts.campaign_settlement_rules_r67 import batch_lines
from accounts.provider_deduction_rules_r72 import exact_deductions
from accounts.grouped_reversal_rules_r72 import clearing,exact_parts
from accounts.employer_rules_r73 import vacancy,transition
from cwic.policy import balanced_posting

class GroupCE73(unittest.TestCase):
    def test_exact_review_input(self):
        a,b='a'*64,'b'*64
        items=parse(f'2,m15,{b},3:200;1:100\n1,subscription,{a},-')
        self.assertEqual(items[1]['parts'],[[1,100],[3,200]])
        self.assertEqual(items[0]['parts'],[])
        self.assertTrue(exact_parts(300,items[1]['parts'],{1:100,3:200}))
        for bad in (f'1,m15,{a},1:0',f'1,subscription,{a},1:100',f'1,m15,{a},1:100;1:200',f'1,subscription,{a},-\n2,subscription,{a},-',f'1,other,{a},-',f'1,subscription,{a},-\n1,m15,{b},1:10'):
            with self.assertRaises(ValueError):parse(bad)
    def test_mixed_review_clearing(self):
        items=[review_link('refund',4,9,300),review_link('dispute',4,9,200)]
        snapshot={'id':9,'gross':3000,'fee':30,'net':2470,'deducted':500}
        self.assertTrue(exact_deductions(snapshot,items))
        rows=[batch_lines(2470,[('direct',1000,10),('sub',2000,20)],500),[('provider_clearing',990,0),('processing_expense',10,0),('deferred_revenue',0,1000)],[('provider_clearing',2000,0),('deferred_revenue',0,2000)],[('processing_expense',20,0),('provider_clearing',0,20)],clearing([('deferred_revenue',300,0),('bank',0,300)]),[('deferred_revenue',200,0),('provider_clearing',0,200)]]
        for row in rows:balanced_posting(row)
        self.assertEqual(sum(d-c for row in rows for a,d,c in row if a=='provider_clearing'),0)
        self.assertEqual(sum(d-c for row in rows for a,d,c in row if a=='bank'),2470)
        for bad in (items[:1],items+items[:1],[items[0],review_link('dispute',4,10,200)]):
            with self.assertRaises(ValueError):exact_deductions(snapshot,bad)
        with self.assertRaises(ValueError):review_link('unknown',4,9,200)
    def test_employer_intake(self):
        self.assertEqual(vacancy(' Engineer ','Official role','https://jobs.example.com/role','remote')['title'],'Engineer')
        for url in ('http://jobs.example.com/role','https://user@jobs.example.com/','https://127.0.0.1/job','https://example.local/job','https://jobs.example.com:123/job','https://jobs.example.com/#role'):
            with self.assertRaises(ValueError):vacancy('Engineer','Role',url,'remote')
        self.assertEqual(transition('submitted','approve'),'verified')
        self.assertEqual(transition('verified','revoke'),'revoked')
        for state,action in [('submitted','pay'),('rejected','approve'),('revoked','approve')]:
            with self.assertRaises(ValueError):transition(state,action)
    def test_consumer_and_release_guards(self):
        def src(p):return (ROOT/'backend'/p).read_text()
        self.assertIn('subscription_matched',src('cwic/finance053.py'))
        self.assertIn('subscription_matched',src('cwic/bank_review055l.py'))
        self.assertIn('validate_batch',src('cwic/entitlement_reconcile056.py'))
        self.assertIn('require_campaign(data)',src('accounts/campaigns_r64.py'))
        self.assertIn('Recruitment release not enabled',src('accounts/campaign_checkout_r66.py'))
        self.assertIn('settle_group',src('accounts/netted_cases_r73.py'))
        self.assertIn('state=\'Reconciled — validated batch\'',src('accounts/settlement_exception_r73.py'))

if __name__=='__main__':unittest.main()
