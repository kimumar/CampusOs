import json,unittest
from datetime import datetime,timedelta,timezone
from .publisher_directory_rules056 import directory_urls,directory_rows,manifest_rows,merge_policies,MANIFEST_PATH
from .autonomous_source_rules056 import grants
from .source_fetch051 import candidate_opportunity_rows,opportunity_rows
from .discovery053 import parse_feed
from .opportunity_rules054 import assess
from campus_gigs.semantics047 import assess as job_assess

class PublisherDirectoryRules056(unittest.TestCase):
    now=datetime(2026,12,4,tzinfo=timezone.utc)
    identity={'publisher':'Synthetic University','host':'university.example','manifest_url':'https://university.example'+MANIFEST_PATH}
    def raw(self,value):return json.dumps(value).encode()
    def grant(self,**extra):
        return dict(domain='opportunities',publisher=self.identity['publisher'],host=self.identity['host'],path_prefix='/awards/',permission_url=self.identity['manifest_url'],basis='Synthetic permission evidence for automated retrieval and listing redistribution.',expires_at=(self.now+timedelta(days=30)).isoformat(),seeds=[{'url':'https://university.example/awards/feed','format':'json'}])|extra
    def manifest(self,**extra):return dict(schema=1,publisher=self.identity['publisher'],automated_retrieval=True,listing_redistribution=True,grants=[self.grant()])|extra
    def test_directory_config(self):
        self.assertEqual(directory_urls('["https://directory.example/publishers.json"]'),['https://directory.example/publishers.json'])
        for url in ['http://directory.example/publishers.json','https://127.0.0.1/a','https://directory.example/a?secret=x','https://directory.example/a/../b','https://directory.example@evil.example/a','https://directory.example:444/a']:
            with self.assertRaises(ValueError):directory_urls(json.dumps([url]))
    def test_identity_exact_scope(self):
        self.assertEqual(directory_rows(self.raw({'schema':1,'publishers':[self.identity]})),[self.identity])
        self.assertEqual(directory_rows(self.raw({'schema':1,'publishers':[]})),[])
        for identity in [self.identity|{'manifest_url':'https://evil.example'+MANIFEST_PATH},self.identity|{'host':'localhost'},self.identity|{'host':'university.example','manifest_url':'https://university.example/other'}]:
            with self.assertRaises(ValueError):directory_rows(self.raw({'schema':1,'publishers':[identity]}))
        with self.assertRaises(ValueError):directory_rows(b'{"schema":1,"schema":1,"publishers":[]}')
    def test_explicit_manifest_permission(self):
        self.assertEqual(manifest_rows(self.raw(self.manifest()),self.identity,self.now),[self.grant()])
        for bad in [self.manifest(automated_retrieval=False),self.manifest(listing_redistribution='true'),self.manifest(publisher='Other'),self.manifest(grants=[self.grant(permission_url='https://university.example/terms')]),self.manifest(grants=[self.grant(host='other.example')])]:
            with self.assertRaises(ValueError):manifest_rows(self.raw(bad),self.identity,self.now)
    def test_both_domains_and_conflict(self):
        job=self.grant(domain='recruitment',path_prefix='/',seeds=[{'url':'https://university.example/jobs.json','format':'json'}])
        rows=manifest_rows(self.raw(self.manifest(grants=[self.grant(),job])),self.identity,self.now)
        self.assertEqual(len(rows),2)
        a=grants(json.dumps([self.grant()]),self.now)[0];b=grants(json.dumps([self.grant(basis='Another contradictory declared permission scope.')]),self.now)[0]
        self.assertEqual(merge_policies([], [a,a]),[a]);self.assertEqual(merge_policies([], [a,b]),[]);self.assertEqual(merge_policies([a],[b]),[a])
    def test_candidate_isolation(self):
        valid={'title':'Research fellowship','source_url':'https://university.example/awards/one','deadline':'31/2/2027'}
        bad=valid|{'source_url':'https://evil.example/fake'}
        rows,rejected=candidate_opportunity_rows({'opportunities':[bad,valid,valid,False]}, {'university.example'})
        self.assertEqual((len(rows),rejected),(1,2));self.assertIsNone(rows[0]['deadline']);self.assertIn('Unverified',rows[0]['evidence'])
        with self.assertRaises(ValueError):opportunity_rows({'opportunities':[valid]},{'university.example'})
    def test_title_only_feed_still_candidate(self):
        raw=b'<rss><channel><item><title>Research fellowship</title><link>https://university.example/awards/one</link></item></channel></rss>'
        self.assertEqual(parse_feed(raw,{'university.example'}),[])
        self.assertEqual(len(parse_feed(raw,{'university.example'},allow_title_only=True)),1)
    def test_broader_deadline_and_eligibility(self):
        for phrase in ['Apply no later than 15 February 2027','Applications must be received by 15 February 2027','Closing date for applications: 15 February 2027']:
            html=f'<h1>Research Fellowship</h1><p>Applicants of any nationality are eligible</p><p>University students</p><p>{phrase}</p>'.encode()
            self.assertEqual(assess(html,'Research Fellowship',self.now)['status'],'confirmed',phrase)
            self.assertNotEqual(assess(html+b'<p>Applicants must reside in Canada</p>','Research Fellowship',self.now)['status'],'confirmed')
    def test_job_phrase(self):
        data=job_assess({'title':'Analyst','location':'Remote'},'Previous professional experience is optional. This role is fully home-based. Applications from every country are welcome.')
        self.assertEqual(data['beginner'],'supported');self.assertTrue(data['remote_signal']);self.assertTrue(data['global_signal'])
