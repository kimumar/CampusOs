from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from .automation035 import board_config, canonical, screen, refresh_source
from .models import JobSource, JobOpportunity
class AutomationSafetyTests(SimpleTestCase):
    def test_board_allowlist(self):
        s=JobSource(name='Example',base_url='https://jobs.lever.co/example',access_method='lever')
        self.assertEqual(board_config(s)['board'],'example')
        s.base_url='https://jobs.lever.co.attacker.example/example'
        with self.assertRaises(ValueError):board_config(s)
    def test_tracking_dedup(self):
        self.assertEqual(canonical('https://jobs.lever.co/a/b?utm_source=x'), 'https://jobs.lever.co/a/b')
    def test_unapproved_never_publishes(self):
        job={'title':'Junior Developer','employer':'Example','location':'Remote','application_url':'https://jobs.lever.co/example/123','_screening_description':'Applicants from Nigeria are welcome. No prior experience required.'}
        self.assertNotEqual(screen(job,'lever',False)[0],'publish')
    def test_ambiguous_never_confirmed(self):
        job={'title':'Junior Developer','employer':'Example','location':'Remote','application_url':'https://jobs.lever.co/example/123','_screening_description':'No country restriction listed. No prior experience required.'}
        self.assertEqual(screen(job,'lever',True)[0],'hold')
class AutomationDatabaseTests(TestCase):
    def test_failed_source_keeps_inventory(self):
        s=JobSource.objects.create(name='Example',base_url='https://jobs.lever.co/example',access_method='lever',terms_checked_at=timezone.now(),enabled=True)
        j=JobOpportunity.objects.create(source=s,external_job_id='1',title='Junior Developer',employer='Example',arrangement='remote',application_url='https://jobs.lever.co/example/1',active=True)
        with self.assertRaises(RuntimeError):refresh_source(s,lambda cfg:{'errors':[{'reason':'timeout'}],'candidates':[]})
        j.refresh_from_db();self.assertTrue(j.active)
