import json, unittest
from datetime import datetime,timezone,timedelta
from .career_discovery_rules_m04 import plan,search_lead,pagination,direct_candidate,DAILY_LIMIT,ROLLING_LIMIT
from .autonomous_source_rules056 import grants,in_scope
from campus_gigs.search038 import request_for,PROVIDERS
from .opportunity_rules054 import assess

class CareerDiscoveryRules(unittest.TestCase):
    def test_budget_and_rotation(self):
        self.assertLessEqual(PROVIDERS['tavily'][1]+DAILY_LIMIT,32)
        self.assertLessEqual(PROVIDERS['tavily'][2]+ROLLING_LIMIT,1000)
        self.assertEqual([plan(i)[0] for i in range(8)].count('opportunities'),8)
        self.assertGreaterEqual(len({plan(i)[1] for i in range(48)}),28)
    def test_search_is_basic_and_optional_domain(self):
        r=request_for('tavily','fixture','test search',None)
        data=json.loads(r.data);self.assertNotIn('include_domains',data);self.assertEqual(data['search_depth'],'basic');self.assertFalse(data['auto_parameters'])
        self.assertEqual(json.loads(request_for('tavily','fixture','test search','school.example').data)['include_domains'],['school.example'])
    def test_leads_are_canonical_and_scoped_later(self):
        self.assertEqual(search_lead('https://school.example/awards/1?utm_source=search&id=2','University Student Scholarship'),('https://school.example/awards/1?id=2','University Student Scholarship','school.example'))
        for url in ['http://school.example/awards/1','https://127.0.0.1/awards/1','https://school.example@evil.example/awards/1','https://school.example/awards/../1','https://school.example/file.pdf','https://school.example/awards/1?token=secret','https://school.example/awards/1#section']:
            self.assertIsNone(search_lead(url,'University Student Scholarship'),url)
        self.assertIsNone(search_lead('https://school.example/awards/1','Home page'))
    def policy(self):
        now=datetime(2026,12,6,tzinfo=timezone.utc)
        return grants(json.dumps([dict(domain='opportunities',publisher='Synthetic University',host='school.example',path_prefix='/awards/',permission_url='https://school.example/terms',basis='Synthetic test permission for automated retrieval and listing redistribution.',expires_at=(now+timedelta(days=30)).isoformat(),seeds=[{'url':'https://school.example/awards/','format':'hub'}])]),now)[0]
    def test_explicit_pagination(self):
        raw=b'<link rel="next" href="?page=2"><a rel="next" href="https://evil.example/awards/?page=3">next</a><a rel="next" href="?page=51">next</a><a href="?page=3">3</a>'
        p=self.policy();self.assertEqual(pagination(raw,'https://school.example/awards/',lambda u:in_scope(u,p)),['https://school.example/awards/?page=2'])
        self.assertEqual(pagination(b'<a rel="next" href="?page=1">next</a>','https://school.example/awards/?page=2',lambda u:in_scope(u,p)),[])
        self.assertEqual(pagination(b'<a rel="next" href="/awards/page/3/">next</a>','https://school.example/awards/page/2/',lambda u:in_scope(u,p)),['https://school.example/awards/page/3/'])
    def test_pagination_grant_limits(self):
        p=self.policy();self.assertTrue(in_scope('https://school.example/awards/?page=50',p))
        for q in ('page=51','page=0','page=2&page=3','page=2&session=abc','page=-2'):
            self.assertFalse(in_scope('https://school.example/awards/?'+q,p))
        self.assertFalse(in_scope('https://school.example/awards/?page=2',dict(p,domain='recruitment')))
    def test_direct_heading_not_publication(self):
        title='Student Research Fellowship';url='https://school.example/awards/1';raw=f'<h1>{title}</h1><p>University students</p>'.encode()
        rows=direct_candidate(raw,url);self.assertEqual(rows[0]['title'],title);self.assertIsNone(rows[0]['deadline']);self.assertEqual(assess(raw,title,datetime(2026,12,6,tzinfo=timezone.utc))['status'],'review')
        self.assertEqual(direct_candidate(b'<h1>Current Scholarships</h1>',url),[])
        self.assertEqual(direct_candidate(b'<script><h1>Student Scholarship</h1></script>',url),[])
