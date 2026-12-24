"""Regression tests for licensed search, conservative screening, inventory dedupe."""
from django.test import SimpleTestCase
from campus_gigs.discovery_jooble import collect, normalize
from campus_gigs.auto_rules import evaluate
from campus_gigs.management.commands.gigs_inventory_audit import canonical

class JobRelease026Tests(SimpleTestCase):
    def test_jooble_without_key_avoids_network(self):
        result=collect(api_key='')
        self.assertEqual(result['queries'],0)
        self.assertIn('JOOBLE_API_KEY',result['skipped'])
    def test_jooble_deduplicates(self):
        raw={'id':1,'title':'Research Assistant','link':'https://example.com/jobs/1',
             'location':'Lagos, Nigeria','company':'Example','snippet':'On-site work in Lagos; 0-1 years experience'}
        def fake(url,payload):return {'jobs':[raw]}
        result=collect(api_key='12345678',requester=fake,queries=[('research','Nigeria')],max_pages=2)
        self.assertEqual(len(result['candidates']),1)
    def test_reject_ineligible_country_even_when_remote(self):
        item={'title':'Transcription assistant','description':'Job opening exclusive only to Filipino locals',
          'location':'Remote Worldwide','application_url':'https://example.com/x','workplace_type':'remote'}
        self.assertEqual(evaluate(item,reuse_permitted=True)[0],'reject')
    def test_holds_remote_without_nigeria_evidence(self):
        item={'title':'Data assistant','description':'No experience required',
          'location':'Remote, Germany','application_url':'https://example.com/x','workplace_type':'remote'}
        self.assertEqual(evaluate(item,reuse_permitted=True)[0],'hold')
    def test_deduplicate_tracking_only(self):
        a='https://EXAMPLE.com/jobs/4?job=23&utm_source=app'
        b='https://example.com/jobs/4?job=23'
        self.assertEqual(canonical(a),canonical(b))
        self.assertNotEqual(canonical(b),canonical('https://example.com/jobs/4?job=24'))
    def test_reject_non_https_source(self):
        self.assertIsNone(normalize({'title':'Tutor','link':'http://example.com','id':1}))
