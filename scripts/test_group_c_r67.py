"""Portable accounting and wiring tests; no Django or real transactions."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.campaign_settlement_rules_r67 import allocation,batch_lines,return_amount
from accounts.campaign_finance_rules_r65 import project,balances
from cwic.policy import balanced_posting

class GroupC67(unittest.TestCase):
    def test_rounding_exact_for_every_partition(self):
        for gross in range(2,100):
            for fee in range(gross):
                for split in range(1,gross):
                    try:a=allocation(gross,fee,0,split);b=allocation(gross,fee,split,gross-split)
                    except ValueError:continue
                    self.assertEqual(a+b,fee)
    def test_partial_and_grouped_net_clearing(self):
        a=allocation(1000,25,0,333);b=allocation(1000,25,333,667);self.assertEqual(a+b,25)
        first=batch_lines(333-a+500-5,[('a',333,a),('b',500,5)])
        second=batch_lines(667-b,[('a',667,b)])
        x=list(project(1000,200,[('provider_allocate',333,a),('provider_allocate',667,b),('recognize',800,''),('prize',200,'')]))
        y=list(project(500,0,[('provider_allocate',500,5)]))
        lines=first+second+sum((j for _,j in x+y),[])
        self.assertEqual(sum(d-c for k,d,c in lines if k=='provider_clearing'),0)
        self.assertEqual(balances(1000,200,[('provider_allocate',333,a),('provider_allocate',667,b)])['deferred'],1000)
        for j in [first,second]+[j for _,j in x+y]:balanced_posting(j)
    def test_invalid_batch(self):
        for rows,net in [([],1),([('a',100,2),('a',100,2)],196),([('a',100,2)],99),([('a',100,100)],1),([('a',True,0)],1)]:
            with self.assertRaises(ValueError):batch_lines(net,rows)
        for args in [(100,10,90,11),(100,100,0,10),(100,10,0,True),(100,99,99,1)]:
            with self.assertRaises(ValueError):allocation(*args)
    def test_refund_cap(self):
        self.assertEqual(return_amount(1000,0,-400),400);self.assertEqual(return_amount(1000,400,-600),600)
        for args in [(1000,400,-601),(1000,1000,-1),(1000,0,0),(1000,0,True),(1000,0,1)]:
            with self.assertRaises(ValueError):return_amount(*args)
    def test_partial_funding_not_earned(self):
        with self.assertRaises(ValueError):balances(1000,0,[('provider_allocate',500,20),('recognize',1000,'')])
        with self.assertRaises(ValueError):balances(1000,0,[('provider_allocate',500,20),('provider_receive',1000,25)])
        for ops in [[('receive',500,''),('provider_allocate',500,20)],[('provider_allocate',500,20),('receive',500,'')]]:
            with self.assertRaises(ValueError):balances(1000,0,ops)
    def test_commercial_case_reference_is_separate(self):
        import hashlib,hmac,json
        from cwic.provider_rules055l import signed_event,normalize_provider
        ref='cwc_'+'a'*32;secret='fixture';body=json.dumps({'event':'refund.processed','data':{'transaction_reference':ref}}).encode();sig=hmac.new(secret.encode(),body,hashlib.sha512).hexdigest()
        self.assertIsNone(signed_event(body,sig,secret))
        self.assertEqual(signed_event(body,sig,secret,commercial=True)[:2],('refund_lookup',ref))
        with self.assertRaises(PermissionError):signed_event(body,'0'*128,secret,commercial=True)
        tx={'id':7,'domain':'live','currency':'NGN','reference':ref,'amount':1000}
        case={'id':8,'domain':'live','transaction':7,'currency':'NGN','status':'processed','amount':100,'refunded_at':'2026-12-09T12:00:00Z'}
        with self.assertRaises(ValueError):normalize_provider('refund',8,case,tx)
        self.assertTrue(normalize_provider('refund',8,case,tx,commercial=True)['final_review'])
        with self.assertRaises(ValueError):normalize_provider('refund',8,{**case,'transaction':9},tx,commercial=True)
    def test_provider_reversal_mixed_allocation(self):
        ops=[('provider_receive',1000,25),('recognize',700,''),('provider_refund',350,200)]
        s=balances(1000,300,ops);self.assertEqual((s['fee_refund'],s['prize_refund'],s['net_revenue'],s['deferred']),(200,150,500,150))
        for _,lines in project(1000,300,ops):balanced_posting(lines)
        for event in [('provider_refund',301,0),('provider_refund',701,701),('provider_refund',100,101),('provider_refund',100,True)]:
            with self.assertRaises(ValueError):balances(1000,300,[('provider_receive',1000,25),event])
    def test_wiring(self):
        read=lambda p:(ROOT/p).read_text()
        self.assertIn("action=='provider_batch'",read('backend/accounts/campaign_views_r64.py'))
        self.assertIn('validate_batch(batch)',read('backend/accounts/campaign_finance_r65.py'))
        self.assertIn('return_amount(n,subtotal,-nret)',read('backend/accounts/commercial_advance_r66.py'))
        self.assertIn('audit_summary()',read('backend/accounts/campaign_views_r64.py'))
        self.assertNotIn("or invoice.payload['prize_kobo']",read('backend/accounts/campaign_noncash_r66.py'))

if __name__=='__main__':unittest.main()
