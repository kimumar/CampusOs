import unittest,json
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qs
from .opportunity_targets_m04 import TARGETS,STATES,targeted,families
from .eu_funding_rules_m04 import leads,request_parts,next_cursor,QUERIES,PAGE_SIZE,TOPIC

class NamedPublisherTests(unittest.TestCase):
    def test_all_groups(self):
        self.assertTrue({'UN','NITDA','PTDF','State boards','TEF','EURAXESS','EU','University'}.issubset(families()))
        self.assertEqual(len({t[2] for t in TARGETS}),len(TARGETS));self.assertGreaterEqual(len(TARGETS),50)
        self.assertTrue(all(urlsplit(t[2]).scheme=='https' for t in TARGETS))
    def test_all_state_regions(self):
        self.assertEqual(len(set(STATES)),37)
        for i,state in enumerate(STATES):
            query,domain=targeted(len(TARGETS)+i);self.assertIn(state,query);self.assertIsNone(domain)
    def test_target_domains_and_wrap(self):
        for i,target in enumerate(TARGETS):self.assertEqual(targeted(i)[1],urlsplit(target[2]).hostname)
        self.assertEqual(targeted(len(TARGETS)+len(STATES)),targeted(0))
        with self.assertRaises(ValueError):targeted(-1)

class EUDiscoveryTests(unittest.TestCase):
    now=datetime(2026,12,6,tzinfo=timezone.utc)
    def item(self,**updates):
        return {'metadata':dict({'identifier':['TEST-GRANT-1'],'title':['Synthetic research grant for students'],'type':['1'],'status':['31094502'],'deadlineDate':['2027-01-01T00:00:00Z']},**updates),'url':'https://untrusted.example/' }
    def parse(self,*items):return leads(json.dumps({'results':items}).encode(),self.now)
    def test_fixed_topic_and_duplicate(self):
        rows,more=self.parse(self.item(),self.item());self.assertEqual(rows,[(TOPIC+'TEST-GRANT-1','Synthetic research grant for students')]);self.assertFalse(more)
    def test_reject_tender_closed_expired_bad_identifier(self):
        for row in (self.item(type=['2']),self.item(status=['31094503']),self.item(deadlineDate=['2025-01-01T00:00:00Z']),self.item(deadlineDate=['2027-01-01']),self.item(identifier=['../admin']),self.item(title=['<script>unsafe</script>'])):
            self.assertEqual(self.parse(row)[0],[])
    def test_contract_request(self):
        path,body,headers=request_parts('Nigeria',2);q=parse_qs(urlsplit(path).query)
        self.assertEqual(q['apiKey'],['SEDIA']);self.assertEqual(q['pageNumber'],['2']);self.assertIn(b'"type":["1"]',body);self.assertIn('multipart/form-data',headers['Content-Type'])
        with self.assertRaises(ValueError):request_parts('https://unknown.example',1)
    def test_pagination_and_bounds(self):
        self.assertEqual(next_cursor(QUERIES[0],1,True),(QUERIES[0],2));self.assertEqual(next_cursor(QUERIES[0],10,True),(QUERIES[1],1));self.assertEqual(next_cursor(QUERIES[-1],1,False),(QUERIES[0],1))
        with self.assertRaises(ValueError):self.parse(*([self.item()]*(PAGE_SIZE+1)))
    def test_malformed_schema(self):
        for data in (b'[]',b'{"results":null}',b'not json'):
            with self.assertRaises(ValueError):leads(data,self.now)
