import json,unittest
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from .knowledge_rules056 import policy,parse,eligible,visible_rows

class KnowledgeRules(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,4,10,tzinfo=timezone.utc)
        self.config=dict(publisher='Synthetic publisher',feed='https://example.test/feed',permission_url='https://example.test/terms',permission_until='2026-12-10T00:00:00Z',kind='json',redistribute_short_text=True)
        self.grant=policy(json.dumps([self.config]),self.now)[0]
    def row(self,**kw):
        row=dict(title='Research update',body='Publisher reports a new measurement.',source_url='https://example.test/report',published_at='2026-12-04T09:00:00Z');row.update(kw);return row
    def parsed(self,*rows):return parse(json.dumps({'insights':rows}).encode(),self.grant,self.now)
    def test_permission_required(self):
        for patch in ({'redistribute_short_text':False},{'permission_url':'https://else.test/terms'},{'feed':'http://example.test/feed'}):
            with self.assertRaises(ValueError):policy(json.dumps([dict(self.config,**patch)]),self.now)
        self.assertEqual(policy(json.dumps([dict(self.config,permission_until='2026-12-03T00:00:00Z')]),self.now),[])
    def test_feed_bound_and_duplicates(self):
        for entries in ([self.config]*2,[self.config]*5):
            with self.assertRaises(ValueError):policy(json.dumps(entries),self.now)
    def test_isolate_malformed_and_stale(self):
        rows,bad=self.parsed(self.row(),None,self.row(published_at='2026-12-01T00:00:00Z'),self.row(source_url='https://evil.test/a'),self.row(published_at='2026-12-04T11:00:00Z'),self.row(published_at='2026-12-04'))
        self.assertEqual((len(rows),bad),(1,5));self.assertEqual(rows[0]['kind'],'publisher_report')
    def test_duplicate_tracking_and_text(self):
        rows,bad=self.parsed(self.row(),self.row(source_url='https://example.test/report?utm_source=x'),self.row(source_url='https://example.test/duplicate'),self.row(source_url='https://example.test/other',body='Another observation.'))
        self.assertEqual((len(rows),bad),(2,0))
    def test_rss_dates_and_xml(self):
        grant=dict(self.grant,kind='feed')
        raw=b'<rss><channel><item><title>Fresh finding</title><link>https://example.test/finding</link><pubDate>Fri, 04 Dec 2026 09:00:00 GMT</pubDate></item><item><title>No date</title><link>https://example.test/other</link></item></channel></rss>'
        rows,bad=parse(raw,grant,self.now);self.assertEqual((len(rows),bad),(1,1));self.assertEqual(rows[0]['body'],'Fresh finding')
        with self.assertRaises(ValueError):parse(b'<!DOCTYPE rss [<!ENTITY x "a">]><rss/>',grant,self.now)
    def test_atom_requires_publication_not_update(self):
        raw=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Only edited</title><link href="https://example.test/x"/><updated>2026-12-04T09:00:00Z</updated></entry></feed>'
        self.assertEqual(parse(raw,dict(self.grant,kind='feed'),self.now),([],1))
    def test_grant_fence_and_snapshot_age(self):
        snap=SimpleNamespace(grant=self.grant['grant'],status='ok',checked_at=self.now)
        self.assertTrue(eligible(snap,self.grant,self.now))
        self.assertFalse(eligible(snap,dict(self.grant,grant='changed'),self.now))
        self.assertFalse(eligible(snap,self.grant,self.now+timedelta(hours=7)))
        snap.status='error';self.assertFalse(eligible(snap,self.grant,self.now))
    def test_global_deduplication_and_invalid_snapshot(self):
        rows,_=self.parsed(self.row());self.assertEqual(visible_rows(rows+rows+[None,{}],self.now),rows)
        self.assertEqual(visible_rows(rows,self.now+timedelta(days=3)),[])
