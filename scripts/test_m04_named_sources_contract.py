import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text(encoding='utf-8')
class NamedSourcesContract(unittest.TestCase):
    def test_registered_without_approval(self):
        s=read('backend/cwic/career_search_m04.py');self.assertIn('seed_targets(grants,now)',s);self.assertIn('targeted_r80((cursor+i)//2)',s);self.assertIn("'approved':False",s);self.assertIn('qualification_due__isnull=True',s)
    def test_eu_lane_gated_and_bounded(self):
        s=read('backend/cwic/eu_funding_discovery_m04.py');self.assertIn("CW_OPPORTUNITIES_EU_API','0'",s);self.assertIn('robots_allows(ORIGIN)',s);self.assertIn('hours=6',s);self.assertIn('MAX_BYTES+1',s);self.assertIn("'approved':False",s);self.assertNotIn('published=True',s);self.assertIn('opportunity_eu_funding_discovery',read('backend/cwic/autopilot052.py'))
    def test_owner_coverage(self):
        self.assertIn("result['target_coverage']",read('backend/cwic/management/commands/cwic_opportunity_status056.py'));self.assertIn('data.target_coverage',read('backend/cwic/templates/cwic/opportunity_dashboard056y.html'))
