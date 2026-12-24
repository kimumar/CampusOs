import unittest,hashlib,json
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from .source_cache_rules056 import scope_key,cache_key,conditional_headers,SLOTS
from .curriculum_csv056 import canonical_curriculum
from .registry_rules055n import reviewed_rows
from campus_gigs.adapters036 import normalize_feed

class SourceRules056(unittest.TestCase):
    def test_permission_partition(self):
        keys=[scope_key('institution','1',['allowed']),scope_key('institution','2',['allowed']),scope_key('institution','1',['changed']),scope_key('opportunities','1',['allowed'])]
        self.assertEqual(len(set(keys)),4)
        with self.assertRaises(ValueError):scope_key('identity','1',[])
        results=[cache_key(k,'https://example.test/feed','feed','8.8.8.8',{'example.test'}) for k in keys]
        self.assertEqual(len({k for _,k in results}),4)
        self.assertTrue(all(0<=i<SLOTS for i,_ in results))
    def test_conditional_requires_current_valid_body(self):
        now=datetime.now(timezone.utc); body=b'public evidence'; row=SimpleNamespace(key='key',body=body,digest=hashlib.sha256(body).hexdigest(),checked_at=now,etag='"one"',last_modified='')
        self.assertEqual(conditional_headers(row,'key',now),{'If-None-Match':'"one"'})
        self.assertEqual(conditional_headers(row,'other',now),{})
        row.checked_at=now-timedelta(days=2); self.assertEqual(conditional_headers(row,'key',now),{})
        row.checked_at=now;row.body=b'changed';self.assertEqual(conditional_headers(row,'key',now),{})
        row.body=body;row.etag='invalid\r\nheader';self.assertEqual(conditional_headers(row,'key',now),{})
    def test_curriculum_csv(self):
        raw=b'department_code,department_name,faculty,course_code,title,session\neng,Engineering,Engineering,ENG101,Mechanics,2026/27\n'
        result=canonical_curriculum(raw,'uni','University');self.assertEqual(reviewed_rows(result)[1][0][3],'ENG101')
        with self.assertRaises(ValueError):canonical_curriculum(raw+b'eng,Engineering,Engineering,ENG101,Mechanics,2026/27\n','uni','University')
        with self.assertRaises(ValueError):canonical_curriculum(b'code,title\nA,B\n','uni','University')
    def test_authorized_csv_jsonl_adapters(self):
        csv=b'id,title,application_url,location,description,workplace_type,deadline\n1,Intern,https://example.test/jobs/1,Remote,Entry role,remote,\n2,Intern,https://other.test/jobs/2,Remote,Entry role,remote,\n'
        self.assertEqual(len(normalize_feed(csv,'csv','Example','example.test')),1)
        row={'id':'1','title':'Intern','application_url':'https://example.test/jobs/1'}
        self.assertEqual(normalize_feed(json.dumps(row).encode(),'jsonl','Example','example.test')[0]['source_id'],'1')
        with self.assertRaises(ValueError):normalize_feed(b'[]','jsonl','Example','example.test')
        with self.assertRaises(ValueError):normalize_feed(b'id,title\n1,Job','csv','Example','example.test')
