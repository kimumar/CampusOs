import unittest
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from .career_rules056 import hub_candidates,funding,recommendation_order
from .opportunity_rules054 import assess
from .source_cache_rules056 import scope_key,public_cacheable,validators_match
from campus_gigs.credentials044 import provider_key
from unittest.mock import patch

class CareerRules056(unittest.TestCase):
    def test_hub_review_only_and_host_bounds(self):
        raw=b'''<a href="/award?id=1">Undergraduate Scholarship 2027</a><a href="/award?id=1">Same Scholarship</a><a href="/award?id=2">Different Scholarship</a><a href="https://evil.test/award">Foreign Scholarship</a><script><a href="/bad">Script Scholarship</a></script><link rel="alternate" type="application/rss+xml" href="/feed"><link rel="alternate" type="application/rss+xml" href="https://evil.test/feed">'''
        rows,leads=hub_candidates(raw,'https://example.test/hub',{'example.test'})
        self.assertEqual([r['source_url'] for r in rows],['https://example.test/award?id=1','https://example.test/award?id=2'])
        self.assertTrue(all(r['deadline'] is None for r in rows));self.assertEqual(leads,['https://example.test/feed'])
    def test_funding_conservative(self):
        self.assertEqual(funding(['This scholarship is fully funded.','Monthly stipend of 100'])[0],'fully_funded')
        for lines in [[],['May be fully funded'],['Not fully funded'],['Fully funded','Partial funding'],['Self-funded','Monthly stipend']]:self.assertEqual(funding(lines),('unknown',''))
    def test_official_verification(self):
        now=datetime(2026,12,4,tzinfo=timezone.utc);title='University Undergraduate Scholarship'
        raw=f'<h1>{title}</h1><p>Open to Nigerian students</p><p>Application deadline: 2027-02-01T12:00:00Z</p><p>Fully funded scholarship.</p>'.encode()
        self.assertEqual(assess(raw,title,now)['funding_status'],'fully_funded')
        self.assertEqual(assess(raw+b'<p>Applications closed</p>',title,now)['funding_status'],'unknown')
    def test_rank(self):
        now=datetime.now(timezone.utc)
        self.assertLess(recommendation_order('academic_match',now+timedelta(days=10),1),recommendation_order('cgpa_review_required',now,2))
        self.assertLess(recommendation_order('academic_match',now,2),recommendation_order('academic_match',None,1))
    def test_cache_and_provider_credentials(self):
        self.assertNotEqual(scope_key('opportunities','1',['x']),scope_key('recruitment','1',['x']))
        class Response:
            def __init__(self,headers):self.headers=headers
            def getheader(self,k,d=None):return self.headers.get(k,d)
        for h in [{'Cache-Control':'private'},{'Set-Cookie':'x'},{'Vary':'Authorization'}]:self.assertFalse(public_cacheable(Response(h)))
        self.assertTrue(public_cacheable(Response({'Vary':'Accept'})))
        self.assertFalse(validators_match(Response({'ETag':'two'}),SimpleNamespace(etag='one',last_modified='')))
        with patch.dict('os.environ',{'HIMALAYAS_API_KEY':'synthetic'},clear=True):self.assertEqual(provider_key('HIMALAYAS_API_KEY'),'synthetic');self.assertEqual(provider_key('CAREERJET_API_KEY'),'')
        with self.assertRaises(ValueError):provider_key('OTHER_SECRET')
