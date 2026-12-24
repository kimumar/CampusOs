from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model
from .models import JobSource,JobOpportunity,JobReport055j,SourceEvidence037,MaintenanceRun
from .reporting055j import review
from .employer_expansion055j import expand
from .worker_progress055j import worker_progress
from .lifecycle045 import run as sanitation
from accounts.complimentary055j import active_legacy,set_pass

@override_settings(CW_TRUST_ENABLED=False,CW_OWNER_MFA_REQUIRED=False,CWIC_CANDIDATE_ENABLED=True)
class Gigs055jTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_superuser(email='owner055j@example.test',password='SyntheticOwner!055j')
        self.student=get_user_model().objects.create_user(email='student055j@example.test',email_verified=True,complimentary_lifetime=True)
        self.api=APIClient();self.api.force_authenticate(self.student)
        self.src=JobSource.objects.create(name='055J Source',base_url='https://jobs.lever.co/example',access_method='lever',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        self.job=JobOpportunity.objects.create(source=self.src,external_job_id='one',title='Junior assistant',employer='Example',arrangement='remote',nigeria_eligibility_status='confirmed',undergraduate_eligible=True,paid_confirmed=True,active=True,last_verified=timezone.now(),application_url='https://jobs.lever.co/example/one')
        from .test_m17_r133 import verified_fixture
        verified_fixture(self.job)
    def test_trial_only_opportunities_denied(self):
        self.student.complimentary_lifetime=False;self.student.trial_started_at=timezone.now();self.student.trial_expires_at=timezone.now()+timedelta(days=1);self.student.save()
        for path in ('opportunities/','opportunities/applications/','opportunities/1/match/'):
            self.assertEqual(self.api.get('/api/v1/cwic/'+path).status_code,403)
        self.assertEqual(self.api.get('/api/v1/gigs/jobs/').status_code,403)
    def test_complimentary_revocation_and_legacy_conversion(self):
        self.assertEqual(self.api.get('/api/v1/cwic/opportunities/').status_code,200)
        self.assertEqual(self.api.get('/api/v1/gigs/jobs/').status_code,200)
        set_pass(self.owner,self.student.pk,granted=False);self.student.refresh_from_db()
        self.assertEqual(self.api.get('/api/v1/cwic/opportunities/').status_code,403)
        self.student.complimentary_until=timezone.now()+timedelta(days=1);self.student.save()
        self.assertTrue(active_legacy().filter(pk=self.student.pk).exists())
        set_pass(self.owner,self.student.pk,granted=True);self.student.refresh_from_db()
        self.assertTrue(self.student.complimentary_lifetime);self.assertIsNone(self.student.complimentary_until)
        with self.assertRaises(PermissionError):set_pass(self.student,self.student.pk,granted=False)
    def test_report_is_idempotent_and_owner_reviewed(self):
        url=f'/api/v1/gigs/jobs/{self.job.pk}/report/'
        self.assertEqual(self.api.post(url,{}).status_code,200);self.assertEqual(self.api.post(url,{}).status_code,200)
        self.assertEqual(JobReport055j.objects.count(),1);report=JobReport055j.objects.get();self.job.refresh_from_db();self.assertTrue(self.job.active);self.assertFalse(self.job.reported_closed)
        with self.assertRaises(PermissionError):review(report.pk,self.student,closed=True)
        self.assertTrue(review(report.pk,self.owner,closed=True));self.assertFalse(review(report.pk,self.owner,closed=True));self.job.refresh_from_db();self.assertFalse(self.job.active);self.assertTrue(self.job.reported_closed)
    def test_unrelated_state_job_cannot_be_reported(self):
        self.job.arrangement='onsite';self.job.state='Oyo';self.job.save()
        self.assertEqual(self.api.post(f'/api/v1/gigs/jobs/{self.job.pk}/report/',{}).status_code,404)
        self.assertFalse(JobReport055j.objects.exists())
    def test_sanitation_preserves_report_evidence(self):
        self.job.deadline=timezone.now()-timedelta(days=1);self.job.save()
        JobReport055j.objects.create(job=self.job,reporter=self.student)
        self.assertEqual(sanitation(dry_run=True)['jobs_due'],0)
    def test_employer_scan_does_not_grant_permission(self):
        SourceEvidence037.objects.create(source=self.src,official_employer_url='https://employer.example.test/careers',permission_url='https://employer.example.test/terms',permission_note='Synthetic recorded indexing permission',permission_expires=timezone.now()+timedelta(days=5))
        html=b'<a href="https://jobs.lever.co/new-employer">Jobs</a>'
        with patch('campus_gigs.employer_expansion055j.Transport.public_page',return_value=html) as fetch:
            r=expand();self.assertEqual(r['new_leads'],1);self.assertEqual(fetch.call_count,1);expand();self.assertEqual(fetch.call_count,1)
        lead=JobSource.objects.exclude(pk=self.src.pk).get();self.assertFalse(lead.enabled);self.assertFalse(lead.distribution_permitted);self.assertIsNone(lead.terms_checked_at)
    def test_worker_progress_uses_committed_subtask(self):
        now=timezone.now();run=MaintenanceRun.objects.create(task='gigs042_worker',started_at=now-timedelta(minutes=30));MaintenanceRun.objects.create(task='gigs035_source',started_at=now-timedelta(minutes=2),finished_at=now-timedelta(minutes=1),status='success')
        self.assertEqual(worker_progress(run,now)['state'],'progress_recent')

    def test_downgraded_student_can_report_and_remove_own_known_listing_without_read_access(self):
        from .models036 import SavedJob036
        from .models import JobApplication055k
        SavedJob036.objects.create(user=self.student,job=self.job)
        JobApplication055k.objects.create(user=self.student,job=self.job,status='preparing')
        self.student.complimentary_lifetime=False;self.student.save()
        url=f'/api/v1/gigs/jobs/{self.job.pk}/'
        self.assertEqual(self.api.get(url).status_code,403)
        self.assertEqual(self.api.post(url+'report/',{}).status_code,200)
        self.assertEqual(self.api.delete(url+'saved/').status_code,200)
        self.assertEqual(self.api.delete(url+'application/').status_code,200)
        self.assertFalse(SavedJob036.objects.filter(user=self.student).exists())
        self.assertFalse(JobApplication055k.objects.filter(user=self.student).exists())
        self.assertEqual(self.api.post(url+'report/',{}).status_code,404)
