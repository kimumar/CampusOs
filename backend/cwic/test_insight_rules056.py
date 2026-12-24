import unittest
from datetime import datetime,timedelta,timezone
from .insight_rules056 import valid_brief

class InsightRulesTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,4,10,tzinfo=timezone.utc)
    def valid(self,**changes):
        args=dict(title='Example',body='A concise reviewed factual summary.',publisher='Publisher',url='https://example.org/report',published=self.now-timedelta(hours=1),expires=self.now+timedelta(hours=12),now=self.now);args.update(changes);return valid_brief(**args)
    def test_fresh(self):self.assertTrue(self.valid())
    def test_expiry(self):
        self.assertFalse(self.valid(expires=self.now));self.assertFalse(self.valid(published=self.now-timedelta(hours=49)));self.assertFalse(self.valid(expires=self.now+timedelta(days=3)))
    def test_sources(self):
        for url in ('http://example.org','https://user:pass@example.org','https://example.org:444','file:///tmp/a'):
            self.assertFalse(self.valid(url=url))
    def test_limits(self):
        self.assertFalse(self.valid(body='x'*180));self.assertFalse(self.valid(title=''));self.assertFalse(self.valid(publisher='\nPublisher'))
