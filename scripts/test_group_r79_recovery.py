"""Portable R79 rules and wiring regression; not native acceptance."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from campus_gigs.queue047 import ordered_recovery
from campus_gigs.semantics047 import assess
from cwic.career_pipeline_m04 import verification_quota
from cwic.career_rules056 import funding
from accounts.zero_clearing_rules_r77 import verify
from accounts.netted_rules_r73 import review_link,parse
from accounts.grouped_reversal_rules_r72 import exact_parts
class R79(unittest.TestCase):
    def test_recovery_order(self):
        rows=[{'source_id':i} for i in 'abcd']
        self.assertEqual([r['source_id'] for r in ordered_recovery(rows,['d','b','absent'])],['d','b'])
        self.assertEqual(ordered_recovery(rows,{'b'}),rows[1:2])
    def test_beginner_evidence(self):
        r={'title':'Customer service representative'}
        self.assertEqual(assess(r,'Applicants with 0 to 2 years of work experience are welcome.')['beginner'],'supported')
        self.assertEqual(assess(r,'Recent graduates encouraged to apply. Minimum 5 years of experience required.')['beginner'],'excluded')
    def test_quota(self):
        self.assertEqual(verification_quota(10),(6,4));self.assertEqual(verification_quota(1),(1,0))
        for x in (0,11,True):
            with self.assertRaises(ValueError):verification_quota(x)
    def test_funding(self):
        self.assertEqual(funding(['Tuition fees and living expenses are fully covered.'])[0],'fully_funded')
        self.assertEqual(funding(['Tuition fees and living expenses may be fully covered.'])[0],'unknown')
    def test_zero_m15_reviewed_portion(self):
        row=parse('21,m15,'+'a'*64+',51:350;52:150,500')[0]
        self.assertTrue(exact_parts(500,row['parts'],{51:400,52:200}))
        with self.assertRaises(ValueError):exact_parts(500,row['parts'],{51:300,52:200})
        snapshot={'id':81,'gross':510,'fee':10,'net':0,'deducted':500,'transactions':{'direct':510}}
        self.assertTrue(verify(snapshot,[{'reference':'direct','gross_kobo':510,'fee_kobo':10}],[review_link('refund',21,81,500)]))
    def test_source_wiring(self):
        read=lambda p:(ROOT/p).read_text()
        service=read('mobile/lib/services/play_recovery_r79.dart')
        self.assertIn('purchaseStream.listen',service);self.assertIn('AppLifecycleState.resumed',service);self.assertIn('sessionGeneration',service);self.assertNotIn('completePurchase(',service)
        self.assertNotIn('purchaseStream.listen',read('mobile/lib/widgets/play_billing_m01.dart'))
        self.assertIn('PlayRecoveryR79.instance.start()',read('mobile/lib/main.dart'))
        self.assertIn('except WorkerStop',read('backend/campus_gigs/recovery044.py'))
        self.assertIn('No current matching publisher grant',read('backend/cwic/autonomous_opportunities056.py'))
        s=read('backend/accounts/zero_m15_r79.py');self.assertNotIn('BankMovement055m.objects.create',s);self.assertIn('provider_clearing',s);self.assertIn('zero_batch',s)
        self.assertIn('Orphan zero M15 return',read('backend/accounts/zero_clearing_r77.py'))
if __name__=='__main__':unittest.main()
