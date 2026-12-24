import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(path):return (ROOT/path).read_text(encoding='utf-8')
class ExpandedDiscoveryContract(unittest.TestCase):
    def test_scheduler_and_pause(self):
        s=read('backend/cwic/autopilot052.py');self.assertIn("items['career_broad_search_discovery']=(3600,discover_career_sources)",s)
        self.assertIn("'career_broad_search_discovery'",read('backend/cwic/operations055n.py'))
        s=read('backend/cwic/career_search_m04.py');self.assertIn("settings_now()['paused']",s);self.assertIn('checkpoint()',s)
    def test_source_never_approved_by_search(self):
        s=read('backend/cwic/career_search_m04.py');self.assertIn("'approved':False",s);self.assertIn('qualification_due__isnull=True',s);self.assertIn('matching(url,grants)',s);self.assertIn('register_leads(boards,False)',s)
        self.assertNotIn('published=True',s);self.assertNotIn("'approved':True",s)
    def test_reservation_and_cross_lane_backoff(self):
        s=read('backend/cwic/career_search_m04.py');self.assertLess(s.index('MaintenanceRun.objects.create(task=TASK'),s.index("hits=search('tavily'"));self.assertIn('ROLLING_LIMIT-attempts.filter',s);self.assertIn('gigs038_search_attempt',s);self.assertIn('career_m04_search_attempt',read('backend/campus_gigs/discover036.py'))
    def test_pagination_preserves_verification(self):
        s=read('backend/cwic/discovery_service053.py');self.assertIn('pagination(raw,source.feed_url,lambda url:in_scope(url,p))',s);self.assertIn("'status':'review'",s);self.assertIn('same_source(source,current)',s);self.assertNotIn('published=True',s)
