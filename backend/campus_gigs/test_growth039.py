import json
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from .structured035 import collect
from .growth039 import import_link_leads
from .models import JobCandidate,JobOpportunity
from pathlib import Path
from tempfile import TemporaryDirectory
class StructuredGrowth(SimpleTestCase):
    def setup_case(self):
        h='jobs.micro1.ai';root='https://'+h+'/';a=root+'post/11111111-1111-1111-1111-111111111111';b=root+'post/22222222-2222-2222-2222-222222222222'
        cfg={'sources':[{'host':h,'name':'micro1','employer':'micro1','discovered_urls':[a,b]}]}
        record={'@type':'JobPosting','title':'Junior evaluator','description':'No prior experience required','jobLocationType':'TELECOMMUTE','applicantLocationRequirements':{'name':'Nigeria'},'url':b,'baseSalary':{'currency':'USD','value':{'value':10,'unitText':'HOUR'}}}
        page=('<script type="application/ld+json">'+json.dumps(record)+'</script>').encode()
        return cfg,root,a,b,page
    def test_denied_directory_independent_allowed_details(self):
        cfg,root,a,b,page=self.setup_case()
        def fetch(url):
            if url.endswith('/robots.txt'):return b'User-agent: *\nDisallow:'
            if url in (root,a):raise ValueError('HTTP 403')
            return page
        r=collect(cfg,fetch);self.assertTrue(r['partial']);self.assertEqual(len(r['candidates']),1);self.assertIn('USD 10',r['candidates'][0]['_screening_description'])
    def test_robots_blocks_all_details(self):
        cfg,root,a,b,page=self.setup_case();calls=[]
        def fetch(url):
            calls.append(url)
            if url.endswith('/robots.txt'):return b'User-agent: *\nDisallow: /'
            raise AssertionError('Disallowed page fetched')
        r=collect(cfg,fetch);self.assertEqual(len(calls),1);self.assertFalse(r['candidates'])
    def test_wrong_declared_url_is_not_published(self):
        cfg,root,a,b,page=self.setup_case();cfg['sources'][0]['discovered_urls']=[a]
        def fetch(url):
            if url.endswith('/robots.txt'):return b'User-agent: *\nDisallow:'
            return page
        self.assertFalse(collect(cfg,fetch)['candidates'])
class LeadQueue(TestCase):
    def test_seed_is_idempotent_and_never_publishes(self):
        # Synthetic fixture: exercise lead import independent of optional live seed data.
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'links.json'
            self.assertEqual(import_link_leads(p)['seed_links_added'],0)
            p.write_text(json.dumps({'links':[{'title':'Synthetic fixture only','url':'https://jobs.micro1.ai/post/11111111-1111-1111-1111-111111111111'}]}),encoding='utf-8')
            self.assertEqual(import_link_leads(p)['seed_links_added'],1)
            self.assertEqual(import_link_leads(p)['seed_links_added'],0)
        self.assertEqual(JobOpportunity.objects.count(),0)
        self.assertEqual(JobCandidate.objects.exclude(review_status='search_lead').count(),0)
