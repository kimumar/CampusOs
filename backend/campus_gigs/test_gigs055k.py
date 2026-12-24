from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from .models import JobSource,JobOpportunity,JobCandidate,JobApplication055k
from .legacy055k import prepare
from .policy import eligible_jobs
from django.utils import timezone

@override_settings(CW_TRUST_ENABLED=False,CW_OWNER_MFA_REQUIRED=False)
class Gigs055kTests(TestCase):
    def setUp(self):
        self.source=JobSource.objects.create(name='legacy055k',base_url='https://example.test/jobs',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        self.job=JobOpportunity.objects.create(source=self.source,external_job_id='a',title='Junior developer',employer='Employer',arrangement='remote',nigeria_eligible=True,paid_confirmed=True,undergraduate_eligible=True,application_url='https://example.test/job/a',active=True)
    def test_legacy_recovery_and_strict_visibility(self):
        self.assertEqual(prepare()['queued'],1);self.assertEqual(prepare()['queued'],0);self.assertEqual(JobCandidate.objects.count(),1)
        self.assertFalse(eligible_jobs().filter(pk=self.job.pk).exists())
    def test_application_status_private(self):
        U=get_user_model();a=U.objects.create_user(email='a055k@example.test',email_verified=True,complimentary_lifetime=True);b=U.objects.create_user(email='b055k@example.test',email_verified=True,complimentary_lifetime=True)
        client=APIClient();url=f'/api/v1/gigs/jobs/{self.job.pk}/application/'
        from .test_m17_r133 import verified_fixture
        verified_fixture(self.job)
        client.force_authenticate(a);self.assertEqual(client.post(url,{'status':'interview'},format='json').status_code,200)
        client.force_authenticate(b);self.assertIsNone(client.get(url).data['status']);client.delete(url)
        self.assertEqual(JobApplication055k.objects.get(user=a,job=self.job).status,'interview')
