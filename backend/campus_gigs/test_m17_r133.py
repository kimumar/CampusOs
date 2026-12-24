"""Native Django acceptance fixtures: real session, ORM, catalogue and recovery."""
from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from .models import JobSource, JobOpportunity, JobCandidate, StudentJobPreference
from .models036 import JobVerification036, SavedJob036
from .policy import eligible_jobs
from .legacy055k import prepare
from .engine036 import audit


def verified_fixture(job, *, observed=None, evidence=True):
    """Native tests explicitly model reviewed publisher evidence, not legacy visibility."""
    stamp=observed or timezone.now()
    job.last_verified=stamp;job.save(update_fields=['last_verified'])
    digest=sha256(job.application_url.encode()).hexdigest()
    return JobVerification036.objects.create(job=job,canonical_hash=digest,fingerprint=digest,observed_at=stamp,evidence={'http_verified':evidence})


@override_settings(DEBUG=False, SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True, CW_TRUST_ENABLED=False, CW_OWNER_MFA_REQUIRED=False, ALLOWED_HOSTS=['testserver'])
class M17Browser(TestCase):
    def setUp(self):
        U=get_user_model()
        self.free=U.objects.create_user(email='r133free@example.test',password='M17-Test-password-123',email_verified=True)
        self.plus=U.objects.create_user(email='r133plus@example.test',password='M17-Test-password-456',email_verified=True,complimentary_lifetime=True)
        self.source=JobSource.objects.create(name='M17 fixture',base_url='https://example.test',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        self.job=self.make('fixture')
        self.client=Client(enforce_csrf_checks=True)
        self.legal=patch('accounts.student_web_r133.pending_required',return_value=False);self.legal.start();self.addCleanup(self.legal.stop)

    def make(self,key,verify=True,**overrides):
        values=dict(source=self.source,external_job_id=key,title='Distinct M17 '+key,employer='Test employer',arrangement='remote',nigeria_eligible=True,nigeria_eligibility_status='confirmed',paid_confirmed=True,undergraduate_eligible=True,active=True,application_url='https://example.test/jobs/'+key,last_verified=timezone.now())
        values.update(overrides);job=JobOpportunity.objects.create(**values)
        if verify:verified_fixture(job)
        return job

    def test_anonymous_and_free_direct_routes_denied(self):
        self.assertEqual(self.client.get('/app/gigs/',secure=True).status_code,302)
        self.client.force_login(self.free)
        with patch('accounts.student_web_r133.catalogue') as listing, patch('accounts.student_web_r133.catalogue_detail') as detail:
            for path in ('/app/gigs/',f'/app/gigs/{self.job.pk}/','/app/gigs/?section=platforms'):
                response=self.client.get(path,secure=True);self.assertEqual(response.status_code,403);self.assertNotContains(response,self.job.title,status_code=403);self.assertIn('no-store',response['Cache-Control'])
            listing.assert_not_called();detail.assert_not_called()
        api=APIClient();api.force_authenticate(self.free)
        self.assertEqual(api.get('/api/v1/gigs/jobs/').status_code,403)
        self.assertEqual(api.get(f'/api/v1/gigs/jobs/{self.job.pk}/').status_code,403)

    def test_plus_matches_api_and_no_discovery(self):
        self.client.force_login(self.plus);api=APIClient();api.force_authenticate(self.plus)
        with patch('campus_gigs.engine036.refresh') as refresh:
            response=self.client.get('/app/gigs/?section=general&eligibility=confirmed',secure=True)
            self.assertEqual(response.status_code,200)
            native=api.get('/api/v1/gigs/jobs/?section=general&eligibility=confirmed').data
            self.assertEqual([j['id'] for j in response.context['results']],[j['id'] for j in native['results']])
            self.assertContains(self.client.get(f'/app/gigs/{self.job.pk}/',secure=True),self.job.title)
            refresh.assert_not_called()
        self.assertIn('no-store',response['Cache-Control'])
        self.assertIn('noindex',response['X-Robots-Tag'])

    def test_downgrade_and_policy_reacceptance(self):
        self.client.force_login(self.plus)
        self.assertEqual(self.client.get('/app/gigs/',secure=True).status_code,200)
        with patch('accounts.student_web_r133.pending_required',return_value=True):
            self.assertContains(self.client.get('/app/gigs/',secure=True),'Review the current policies',status_code=403)
        self.plus.complimentary_lifetime=False;self.plus.save(update_fields=['complimentary_lifetime'])
        self.assertEqual(self.client.get(f'/app/gigs/{self.job.pk}/',secure=True).status_code,403)
        self.plus.trial_started_at=timezone.now();self.plus.trial_expires_at=timezone.now()+timedelta(days=2);self.plus.save()
        self.assertEqual(self.client.get('/app/gigs/',secure=True).status_code,403)

    def test_account_switch_csrf_and_old_form(self):
        self.client.force_login(self.plus)
        page=self.client.get(f'/app/gigs/{self.job.pk}/',secure=True)
        marker=page.context['form_marker'];token=self.client.cookies['csrftoken'].value
        url=f'/app/gigs/{self.job.pk}/save/'
        self.assertEqual(self.client.post(url,{'action':'save','account_marker':marker},secure=True).status_code,403)
        self.assertEqual(self.client.post(url,{'action':'save','account_marker':marker,'csrfmiddlewaretoken':token},secure=True,HTTP_REFERER='https://testserver/app/gigs/').status_code,302)
        self.assertTrue(SavedJob036.objects.filter(user=self.plus,job=self.job).exists())
        self.assertEqual(self.client.post('/app/logout/',{'account_marker':marker,'csrfmiddlewaretoken':token},secure=True,HTTP_REFERER='https://testserver/app/gigs/').status_code,200)
        self.assertEqual(self.client.get('/app/gigs/',secure=True).status_code,302)
        self.free.complimentary_lifetime=True;self.free.save(update_fields=['complimentary_lifetime']);self.client.force_login(self.free)
        page2=self.client.get(f'/app/gigs/{self.job.pk}/',secure=True)
        self.assertFalse(page2.context['saved']);self.assertNotEqual(marker,page2.context['form_marker'])
        token2=self.client.cookies['csrftoken'].value
        self.assertEqual(self.client.post(url,{'action':'save','account_marker':marker,'csrfmiddlewaretoken':token2},secure=True,HTTP_REFERER='https://testserver/app/gigs/').status_code,403)
        self.assertFalse(SavedJob036.objects.filter(user=self.free,job=self.job).exists())

    def test_existing_login_enters_student_workspace(self):
        login=self.client.get('/app/sign-in/',secure=True)
        self.assertEqual(login.status_code,200)
        token=self.client.cookies['csrftoken'].value
        result=self.client.post('/app/sign-in/',{'email':self.plus.email,'password':'M17-Test-password-456','csrfmiddlewaretoken':token},secure=True,HTTP_REFERER='https://testserver/app/sign-in/')
        self.assertEqual(result.status_code,302)
        self.assertEqual(self.client.get('/app/',secure=True).status_code,200)

    def test_http_and_invalid_filters(self):
        self.client.force_login(self.plus)
        self.assertIn(self.client.get('/app/gigs/',secure=False).status_code,(301,403))
        for query in ('section=forged','offset=100001','offset=-1','arrangement=unknown'):
            self.assertEqual(self.client.get('/app/gigs/?'+query,secure=True).status_code,400)

    def test_unverified_stale_revoked_and_owner_rejected_inventory(self):
        self.make('legacy',verify=False)
        stale=self.make('stale',verify=False);verified_fixture(stale,observed=timezone.now()-timedelta(days=15))
        rejected=self.make('rejected');JobCandidate.objects.create(source_name=self.source.name,source_id=rejected.external_job_id,title=rejected.title,employer=rejected.employer,application_url=rejected.application_url,review_status='rejected')
        self.assertEqual(set(eligible_jobs().values_list('pk',flat=True)),{self.job.pk})
        self.assertEqual(audit()['active_qualifying_distinct'],1)
        self.source.distribution_permitted=False;self.source.save(update_fields=['distribution_permitted'])
        self.assertFalse(eligible_jobs().exists());self.assertEqual(audit()['active_qualifying_distinct'],0)

    def test_legacy_recovery_reopens_published_only(self):
        legacy=self.make('legacy',verify=False);rejected=self.make('rejected',verify=False)
        for row,status in ((legacy,'published'),(rejected,'rejected')):
            JobCandidate.objects.create(source_name=self.source.name,source_id=row.external_job_id,title=row.title,employer=row.employer,application_url=row.application_url,review_status=status)
        first=prepare();self.assertEqual(first['reopened'],1)
        self.assertEqual(JobCandidate.objects.get(source_id='legacy').review_status,'pending')
        self.assertEqual(JobCandidate.objects.get(source_id='rejected').review_status,'rejected')
        self.assertEqual(prepare()['reopened'],0)
