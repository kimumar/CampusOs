"""Legacy mutation commands must no longer bypass verified paid-only ingestion."""
from unittest.mock import patch
from django.test import TestCase
from django.core.management import call_command
from campus_gigs.models import JobOpportunity, JobSource
from campus_gigs.engine036 import screen
class AutoPublishIntegrationTests(TestCase):
    @patch('django.core.management.call_command')
    @patch('campus_gigs.management.commands.gigs_refresh_live.collect')
    def test_legacy_command_routes_to_strict_worker(self,mock_collect,worker):
        call_command('gigs_refresh_live')
        worker.assert_called_once();self.assertEqual(worker.call_args.args[0],'gigs_intelligence037')
        mock_collect.assert_not_called();self.assertEqual(JobOpportunity.objects.count(),0)
    @patch('django.core.management.call_command')
    def test_legacy_aggregator_routes_to_strict_worker(self,worker):
        call_command('gigs_expand_remote');self.assertEqual(worker.call_args.args[0],'gigs_intelligence037')
        self.assertEqual(JobOpportunity.objects.count(),0)
    def test_qualified_unconfirmed_pay_publishes(self):
        cfg={'provider':'greenhouse','board':'example'}
        row={'title':'Research Intern','employer':'Example','location':'Remote - Nigeria','application_url':'https://job-boards.greenhouse.io/example/jobs/abc','_screening_description':'Undergraduate research internship; Nigerian applicants welcome'}
        self.assertEqual(screen(row,cfg,True)[0],'publish')
    def test_foreign_hybrid_and_unsupported_url_never_publish(self):
        cfg={'provider':'lever','board':'example'}
        row={'title':'Research Intern','employer':'Example','location':'Hybrid London','_screening_description':'Paid internship. No prior experience required.','application_url':'https://jobs.lever.co/example/xyz'}
        self.assertNotEqual(screen(row,cfg,True)[0],'publish')
        row.update(location='Remote - Nigeria',application_url='https://evil.example/example/xyz')
        self.assertNotEqual(screen(row,cfg,True)[0],'publish')
