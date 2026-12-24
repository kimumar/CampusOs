import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(path):return (ROOT/path).read_text(encoding='utf-8')
class CareerContractsM04(unittest.TestCase):
    def test_discovery_stays_review_only(self):
        s=read('backend/cwic/discovery_service053.py')
        self.assertIn('same_source(source,current)',s)
        self.assertIn('prioritize_candidates(rows,known,permitted)',s)
        self.assertIn("'status':'review'",s)
        self.assertNotIn('published=True',s)
        self.assertIn('in_scope(url,p)',s)
        self.assertIn('limit=1000',s)
    def test_filters_after_access_and_visibility_before_pagination(self):
        s=read('backend/cwic/views.py').split('def opportunity_catalogue(request):',1)[1].split('@api_view',1)[0]
        self.assertLess(s.index("opportunity_access(request)"),s.index('visible(now,user=request.user)'))
        self.assertLess(s.index('visible(now,user=request.user)'),s.index('catalogue_filters'))
        self.assertLess(s.index('q.filter(category=category)'),s.index('page(q,request)'))
    def test_student_filters_guidance_and_session_checks(self):
        s=read('mobile/lib/screens/campus_network050.dart')
        self.assertIn('FeatureHelpM01(feature: widget.title',s);self.assertEqual(s.count('FeatureHelpM01('),1)
        self.assertIn("params['category']=opportunityCategory",s)
        self.assertIn("params['cursor']=previousCursor.toString()",s)
        self.assertIn('Uri(queryParameters:params).query',s)
        self.assertIn('if (!mounted || !sameAccount) return;',s)
    def test_cooperative_stop_releases_claim(self):
        for path in ('backend/cwic/discovery_service053.py','backend/cwic/autonomous_opportunities056.py','backend/cwic/opportunity_service054.py','backend/cwic/autopilot052.py'):
            s=read(path);self.assertIn('except WorkerStop:',s);self.assertIn('checkpoint()',s)
        self.assertIn('release_claim(row,lease',read('backend/cwic/autopilot052.py'))
        self.assertIn("current.lease_until=None;current.lease_id=''",read('backend/cwic/task_control_m07.py'))
    def test_no_publisher_policy_bypass(self):
        s=read('backend/cwic/opportunity_service054.py')
        self.assertIn('source_current(current.source,a.opportunity.source_url)',s)
        self.assertIn("result['status']=='confirmed'",s)
        self.assertIn('robots_allows(a.opportunity.source_url)',s)
