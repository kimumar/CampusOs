from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from .models import JobSource, SourceEvidence037, JobOpportunity
from .intelligence037 import probe, summary, weak_categories
from .engine036 import screen
from .automation035 import board_config
from .policy import eligible_jobs

class SourceLifecycle(TestCase):
    def source(self, **kw):
        return JobSource.objects.create(name='Example',base_url='https://jobs.lever.co/example',access_method='lever',**kw)
    @patch('campus_gigs.intelligence037.Transport')
    def test_unknown_permission_no_fetch(self, transport):
        s=self.source();e=SourceEvidence037.objects.create(source=s);probe(s,e);e.refresh_from_db();self.assertEqual(e.status,'review_required');transport.assert_not_called()
    @patch('campus_gigs.intelligence037.Transport')
    def test_disabled_no_fetch(self, transport):
        s=self.source(distribution_permitted=True,terms_checked_at=timezone.now());e=SourceEvidence037.objects.create(source=s,status='disabled');probe(s,e);transport.assert_not_called()
    @patch('campus_gigs.intelligence037.Transport')
    def test_expired_permission_disables(self,transport):
        s=self.source(enabled=True,distribution_permitted=True,terms_checked_at=timezone.now());e=SourceEvidence037.objects.create(source=s,permission_expires=timezone.now()-timedelta(days=1));probe(s,e);s.refresh_from_db();self.assertFalse(s.enabled);transport.assert_not_called()
    @patch('campus_gigs.intelligence037.collect',return_value={'errors':[],'candidates':[]})
    @patch('campus_gigs.intelligence037.Transport')
    def test_permission_and_board_match_enable(self,transport,collect):
        s=self.source(distribution_permitted=True,terms_checked_at=timezone.now());e=SourceEvidence037.objects.create(source=s,status='approved_pending_probe',official_employer_url='https://example.com/careers',permission_url='https://example.com/terms',permission_note='Explicit reuse grant for factual indexing',permission_expires=timezone.now()+timedelta(days=10));transport.return_value.public_page.return_value=b'<a href="https://jobs.lever.co/example">Jobs</a>';transport.return_value.requests=1;probe(s,e);s.refresh_from_db();e.refresh_from_db();self.assertTrue(s.enabled);self.assertEqual(e.status,'connected')
    @patch('campus_gigs.intelligence037.Transport')
    def test_wrong_board_stays_disabled(self,transport):
        s=self.source(distribution_permitted=True,terms_checked_at=timezone.now());e=SourceEvidence037.objects.create(source=s,status='approved_pending_probe',official_employer_url='https://example.com/careers',permission_url='https://example.com/terms',permission_note='Explicit reuse grant',permission_expires=timezone.now()+timedelta(days=10));transport.return_value.public_page.return_value=b'<a href="https://jobs.lever.co/other">Jobs</a>';probe(s,e);s.refresh_from_db();self.assertFalse(s.enabled)
    def test_empty_summary(self):
        s=self.source();SourceEvidence037.objects.create(source=s);a=summary();self.assertEqual(a['active_paid_distinct'],0);self.assertTrue(a['recovery']['blocked_no_sources']);self.assertEqual(a['source_lifecycle']['discovered'],1)

class Screening(SimpleTestCase):
    def row(self,desc):
        return {'source_id':'1','title':'Junior Assistant','employer':'Example','application_url':'https://jobs.lever.co/example/1','location':'Remote - Nigeria','workplace_type':'remote','_screening_description':desc}
    def test_generic_description(self):
        cfg=board_config(JobSource(name='Example',base_url='https://jobs.lever.co/example',access_method='lever'))
        self.assertEqual(screen(self.row('Paid role. This is not an active job opening.'),cfg,True)[1],'generic_registration')
    def test_upfront_fee(self):
        cfg=board_config(JobSource(name='Example',base_url='https://jobs.lever.co/example',access_method='lever'))
        self.assertEqual(screen(self.row('Paid role. Application fee required.'),cfg,True)[1],'upfront_fee')
