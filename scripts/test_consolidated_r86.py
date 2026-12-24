"""Portable R86 contract regressions, not a substitute for ORM or Flutter acceptance."""
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.dashboard_layout_rules_r86 import DEFAULT,validate_layout,validate_write
from accounts.commercial_collection_rules_m15 import refund_lines
from accounts.grouped_reversal_rules_r72 import clearing
from campus_gigs.beginner_rules_r82 import requirements_without_experience
from campus_gigs.semantics047 import assess
class ConsolidatedR86(unittest.TestCase):
 def test_layout(self):
    self.assertEqual(validate_write({'expected_revision':0,'layout':DEFAULT}),(0,DEFAULT))
    for pins in ([],['start'],['quick','quick'],['unknown'],['quick']*7,[1]):
        with self.assertRaises(ValueError):validate_layout(dict(DEFAULT,pinned_tools=pins))
    for revision in (-1,True,'0',2**63):
        with self.assertRaises(ValueError):validate_write({'expected_revision':revision,'layout':DEFAULT})
 def test_clearing_refund(self):
    for paid in (0,300,600):
        n,lines=refund_lines(10000,1500,0,0,4000,paid);self.assertEqual(n,600)
        entries=clearing(lines);self.assertFalse(any(a=='bank' for a,d,c in entries));self.assertEqual(sum(d for a,d,c in entries),sum(c for a,d,c in entries));self.assertIn(('provider_clearing',0,4000),entries)
        self.assertEqual(sum(d for a,d,c in entries if a=='ambassador_receivable'),paid)
    with self.assertRaises(ValueError):refund_lines(10000,1500,4000,600,7000)
 def test_beginner_headers(self):
    row={'title':'Support specialist','application_url':'https://example.org/jobs/1','_screening_description':''}
    for heading in ('Your profile','What you bring','Candidate profile'):
        text='About the role\nWe provide support to customers and respond to requests throughout the working day.\n'+heading+'\nGood communication skills\nBasic computer literacy\nAbility to work in a team\nBenefits\nHealth coverage.'
        self.assertTrue(requirements_without_experience(text));self.assertEqual(assess(row,text)['beginner'],'experience_not_stated')
        self.assertEqual(assess(row,text+'\nMinimum five years of experience required.')['beginner'],'excluded')
 def test_wiring(self):
    read=lambda p:(ROOT/p).read_text()
    self.assertIn('select_for_update()',read('backend/accounts/dashboard_layout_r86.py'))
    self.assertIn('expected_revision',read('mobile/lib/services/auth_api.dart'))
    self.assertIn('offline_reservation',read('backend/accounts/academic_quota_views_m24.py'))
    self.assertIn('visible(now)',read('backend/cwic/views.py'))
    self.assertIn('preserve_existing',read('mobile/lib/screens/opportunity_detail_r86.dart'))
    self.assertIn('zero_batch=batch,provider_case=case',read('backend/accounts/zero_m15_r79.py'))
    self.assertIn('min(5,limit)',read('backend/cwic/autonomous_opportunities056.py'))
    self.assertIn('recent_weighted_minutes',read('mobile/lib/services/academic_autopilot_m02.dart'))
if __name__=='__main__':unittest.main()
