import unittest,json
from datetime import datetime,timezone
from .research_adapters_m08 import euraxess_rows,eu_topic_request,eu_topic_row
from .eu_funding_rules_m04 import TOPIC
class ResearchAdapters(unittest.TestCase):
    def test_specific_euraxess_listing(self):
        raw=b'<a href="/jobs/477096">Research Grant for doctoral students</a><a href="/jobs/999999">Senior Scientist</a><a href="https://evil.example/jobs/111111">Research Grant</a>'
        self.assertEqual([r['source_url'] for r in euraxess_rows(raw,'https://euraxess.ec.europa.eu/jobs/search',{'euraxess.ec.europa.eu'})],['https://euraxess.ec.europa.eu/jobs/477096'])
    def test_eu_exact_topic_only(self):
        url=TOPIC+'TOPIC-001';now=datetime(2026,12,6,tzinfo=timezone.utc)
        def item(identifier):return {'metadata':{'identifier':[identifier],'title':['Research grant for students'],'type':['1'],'status':['31094502'],'deadlineDate':['2027-01-01T00:00:00Z']}}
        raw=json.dumps({'results':[item('TOPIC-002'),item('TOPIC-001')]}).encode();self.assertEqual(len(eu_topic_row(raw,url,now)),1);self.assertIsNone(eu_topic_row(raw,url,now)[0]['deadline'])
        self.assertEqual(eu_topic_row(json.dumps({'results':[item('TOPIC-002')]}).encode(),url,now),[])
    def test_invalid_topic_url(self):
        for url in ['https://evil.example/topic-details/TOPIC-001',TOPIC+'TOPIC-001?x=y',TOPIC+'../evil']:
            with self.assertRaises(ValueError):eu_topic_request(url)
