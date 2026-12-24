"""Portable behavioral checks for R71, not native ORM acceptance."""
import base64,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.campaign_settlement_rules_r67 import allocation
from accounts.ambassador_prize_rules_r68 import advance_lines
from accounts.group_d_rules_r70 import proof,checked_proof,score_chain
from cwic.policy import balanced_posting

class GroupCD71(unittest.TestCase):
    def test_partial_receipt_exact_cumulative_rounding(self):
        prior=fees=net=0
        for n in (10001,29999,60000):
            f=allocation(100000,1001,prior,n);fees+=f;prior+=n;net+=n-f
            balanced_posting(advance_lines(n,f))
        self.assertEqual((prior,fees,net),(100000,1001,98999))
        for args in ((100000,1001,40000,60001),(100,100,0,50),(100,10,False,50)):
            with self.assertRaises(ValueError):allocation(*args)
    def test_all_valid_splits_equal_full_receipt_fee(self):
        for n in range(1,100):
            if (100-n)==17-17*n//100:
                with self.assertRaises(ValueError):allocation(100,17,n,100-n)
                continue
            a=allocation(100,17,0,n);b=allocation(100,17,n,100-n)
            self.assertEqual(a+b,17)
    def test_proof_recompute_tamper(self):
        raw=base64.b64encode(b'%PDF-synthetic').decode();p=proof('Test proof',raw)
        s={**p,'campaign':'c','entrant':'u','identity':'i'};a={**s,'encoded':raw}
        self.assertEqual(checked_proof(s,a)['digest'],s['digest'])
        for change in ({'entrant':'other'},{'digest':'wrong'},{'encoded':base64.b64encode(b'%PDF-other').decode()}):
            with self.assertRaises(ValueError):checked_proof(s,{**a,**change})
        with self.assertRaises(ValueError):checked_proof({**s,'size':1},a)
        with self.assertRaises(ValueError):checked_proof(s)
    def test_text_proof_integrity(self):
        s=proof('Example');self.assertEqual(checked_proof(s)['digest'],s['digest'])
        with self.assertRaises(ValueError):checked_proof({**s,'description':'Changed'})
        with self.assertRaises(ValueError):checked_proof(s,{'encoded':''})
    def fixtures(self):
        s={1:{'campaign':'c','entrant':'u','day':'2026-12-01','digest':'submission'},2:{'campaign':'c','entrant':'u','day':'2026-12-01','digest':'other'}}
        r={**s[1],'submission':1,'points':5,'review_digest':'review','supersedes':0}
        return s,r
    def test_exact_score_revision_chain(self):
        s,r=self.fixtures();latest=score_chain(s,[(10,r),(11,{**r,'points':7,'supersedes':10})],30)
        self.assertEqual(latest[1][1]['points'],7)
        for change in ({'submission':99},{'entrant':'wrong'},{'campaign':'wrong'},{'day':'wrong'},{'supersedes':11},{'points':True},{'review_digest':'submission'}):
            with self.assertRaises(ValueError):score_chain(s,[(10,{**r,**change})],30)
        with self.assertRaises(ValueError):score_chain(s,[(10,r),(11,r)],30)
    def test_total_and_daily_caps(self):
        s,r=self.fixtures();second={**r,'submission':2,'points':5}
        with self.assertRaises(ValueError):score_chain(s,[(10,r),(11,second)],9)
        with self.assertRaises(ValueError):score_chain(s,[(10,r),(11,second)],300,True)
        with self.assertRaises(ValueError):score_chain(s,[(10,{**r,'points':11})],300,True)
    def test_downstream_binding(self):
        read=lambda p:(ROOT/'backend/accounts'/p).read_text()
        self.assertIn('provider_prior',read('commercial_advance_r66.py'))
        self.assertIn('provider_gross',read('campaign_views_r64.py'))
        self.assertIn('advance_id',read('commercial_reversal_r68.py'))
        self.assertIn('final=checked_final(cid)',read('group_d_r70.py'))
        self.assertIn('d.checked_final(cid)',read('group_d_views_r70.py'))
        self.assertIn('weekly_snapshot_state',read('commercial_audit_r67.py'))
        self.assertIn('commercial_week_projection(ids,start,end)',read('performance_m12_r12.py'))

if __name__=='__main__':unittest.main()
