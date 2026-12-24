"""Portable arithmetic and wiring only; native ORM and Flutter are separate."""
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.ambassador_prize_rules_r68 import advance_lines
from accounts.grouped_reversal_rules_r72 import clearing
from accounts.commercial_collection_rules_m15 import collection_lines,refund_lines
from accounts.zero_clearing_rules_r77 import verify
from accounts.netted_rules_r73 import review_link,parse

class R87(unittest.TestCase):
    def test_mixed_offset(self):
        receipts=[{'reference':'m15','gross_kobo':800,'fee_kobo':8},{'reference':'sub','gross_kobo':200,'fee_kobo':2}]
        snap={'id':77,'gross':1000,'fee':10,'net':0,'deducted':990,'transactions':{'m15':800,'sub':200}}
        links=[review_link('refund',1,77,792),review_link('refund',2,77,198)]
        self.assertTrue(verify(snap,receipts,links))
        with self.assertRaises(ValueError):verify(snap,receipts,links[:1])
        for n,f in ((800,8),(200,2),(1000,0)):
            lines=clearing(advance_lines(n,f))
            self.assertFalse(any(a=='bank' for a,d,c in lines));self.assertIn(('provider_clearing',n-f,0),lines)
            self.assertEqual(sum(d-c for a,d,c in lines),0)
    def test_earned_commission_reversal_math(self):
        reward,lines=collection_lines(1000,1500,990)
        self.assertEqual(reward,148)
        earned=[('deferred_revenue' if a=='bank' else a,d,c) for a,d,c in lines]
        self.assertEqual(sum(d-c for a,d,c in earned),0)
        rev,lines=refund_lines(1000,reward,0,0,500,0)
        self.assertEqual(rev,74);self.assertIn(('provider_clearing',0,500),clearing(lines))
    def test_current_case(self):
        p=parse('1,m15,'+'a'*64+',current,792')[0]
        self.assertTrue(p['current']);self.assertEqual(p['parts'],[])
        with self.assertRaises(ValueError):parse('1,subscription,'+'a'*64+',current')
    def test_source_wiring(self):
        read=lambda name:(ROOT/name).read_text()
        self.assertIn('m15_collection_exact_source_r87',read('backend/accounts/migrations/0056_m15_nonbank_receipt_r87.py'))
        self.assertIn('post_zero_allocation(actor,b,a)',read('backend/accounts/zero_clearing_r77.py'))
        self.assertIn('resolved_parts(batch,item)',read('backend/accounts/zero_m15_r79.py'))
        self.assertIn('cash_eligible=not zero_advance',read('backend/accounts/commercial_collection_m15.py'))
        self.assertIn('Non-bank offsets do not establish cash withdrawal eligibility',read('backend/accounts/financial_core_m14.py'))
        self.assertIn('preferred_minutes',read('mobile/lib/screens/academic_coach_m02.dart'))
        self.assertIn('online-completed',read('mobile/lib/services/academic_quota_m24.dart'))
