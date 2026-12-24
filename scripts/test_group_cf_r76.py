import hashlib, json, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.campaign_settlement_rules_r67 import batch_lines
from accounts.campaign_provider_batch_r68 import normalize,match
from accounts.netted_rules_r73 import parse,review_link
from cwic.policy import balanced_posting
from group_f_acceptance_r75 import strict_json

class GroupCF76(unittest.TestCase):
    def test_signed_batch(self):
        for net,parts,deducted in [(-110,[('a',1000,10)],1100),(-100,[],100)]:
            lines=batch_lines(net,parts,deducted);balanced_posting(lines)
            self.assertEqual(sum(d-c for a,d,c in lines if a=='bank'),net)
        for net in (0,-109,True):
            with self.assertRaises(ValueError):batch_lines(net,[('a',1000,10)],1100)
    def test_negative_provider_exact(self):
        ref='cwc_'+'a'*32
        b={'id':3,'domain':'live','status':'success','currency':'NGN','total_processed':1000,'total_fees':10,'effective_amount':-110,'total_amount':-110,'deductions':[{'amount':1100}]}
        rows=[{'reference':ref,'amount':1000,'currency':'NGN'}]
        receipts=[{'reference':ref,'gross_kobo':1000,'fee_kobo':10}]
        with self.assertRaises(ValueError):normalize(b,rows)
        s=normalize(b,rows,allow_deductions=True)
        self.assertTrue(match(s,receipts,-110,deductions=[review_link('refund',4,3,1100)]))
        for bad in ([],[review_link('refund',4,3,1099)]):
            with self.assertRaises(ValueError):match(s,receipts,-110,deductions=bad)
    def test_deduction_only_negative(self):
        b={'id':3,'domain':'live','status':'success','currency':'NGN','total_processed':0,'total_fees':0,'effective_amount':-200,'total_amount':-200,'deductions':[{'amount':200}]}
        s=normalize(b,[],allow_deductions=True)
        self.assertTrue(match(s,[],-200,deductions=[review_link('refund',4,3,200)]))
    def test_zero_cannot_post_bank(self):
        ref='cwc_'+'a'*32
        b={'id':3,'domain':'live','status':'success','currency':'NGN','total_processed':1000,'total_fees':10,'effective_amount':0,'total_amount':0,'deductions':[{'amount':990}]}
        s=normalize(b,[{'reference':ref,'amount':1000,'currency':'NGN'}],allow_deductions=True)
        self.assertEqual(s['net'],0)
        with self.assertRaises(ValueError):batch_lines(0,[('a',1000,10)],990)
    def test_current_marker(self):
        h='a'*64
        self.assertEqual(parse(f'1,m15,{h},current,300'),[{'case':1,'route':'m15','evidence':h,'parts':[],'current':True,'requested_amount':300}])
        with self.assertRaises(ValueError):parse(f'1,subscription,{h},current')
        with self.assertRaises(ValueError):parse(f'1,m15,{h},current;1:5')
    def test_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'e.json';p.write_text('{"passed":false,"passed":true}')
            with self.assertRaises(ValueError):strict_json(p)
            p.write_text('{"passed":true}');self.assertEqual(strict_json(p),{'passed':True})
    def test_same_batch_wiring(self):
        read=lambda n:(ROOT/'backend/accounts'/n).read_text()
        self.assertIn('validate_allocation(batch,movement,alloc,rows0)',read('grouped_reversal_r72.py'))
        self.assertIn('resolved_parts(batch,matches[0])',read('grouped_reversal_r72.py'))
        self.assertIn("state(agreement)['received'] or previous",read('netted_cases_r73.py'))
        self.assertIn("hold_zero(a,",read('campaign_views_r64.py'))
