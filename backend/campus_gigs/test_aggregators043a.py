"""Django integration tests using documented API response shapes; no external calls."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from . import aggregators043a as agg
from .engine036 import refresh, audit
from .models import JobSource, SourceEvidence037, JobOpportunity
from .views import serialize
from .policy import eligible_jobs
from .safety036 import FetchError

class FakeTransport:
    def __init__(self, *args, **kwargs):
        self.requests=0;self.budget=kwargs.get('budget',50)
    def public_page(self,*args,**kwargs):
        raise AssertionError('Partner HTML must not be scraped')

class PartnerTests(TestCase):
    def setUp(self):
        agg.PROBE_CACHE.clear();self.addCleanup(agg.PROBE_CACHE.clear)
    def source(self,p):
        c=agg.PROVIDERS[p]
        s=JobSource.objects.create(name=c['name']+' public API',access_method=p,base_url=c['url'],enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        SourceEvidence037.objects.create(source=s,permission_expires=timezone.now()+timedelta(days=7),status='connected')
        return s
    def jobicy(self,**overrides):
        return dict({'id':123456,'jobTitle':'Junior customer support agent','companyName':'Example Test Employer','url':'https://jobicy.com/jobs/123456-assistant?source=original','jobGeo':'Anywhere','jobLevel':'Entry-Level','jobDescription':'Paid role. No experience required.','salaryMin':1000,'salaryCurrency':'USD','salaryPeriod':'monthly'},**overrides)
    def himalayas(self,**overrides):
        return dict({'guid':'test-id','title':'Junior customer support agent','companyName':'Example Test Employer','applicationLink':'https://himalayas.app/companies/example/jobs/assistant?ref=original','locationRestrictions':['NG'],'timezoneRestrictions':[1],'expiryDate':int((timezone.now()+timedelta(days=5)).timestamp()),'seniority':'Junior','description':'Paid role. No experience required.','minSalary':1000,'currency':'USD','salaryPeriod':'monthly'},**overrides)
    def run_jobicy(self,s,jobs,status='active'):
        class T(FakeTransport):
            def json(self,url):
                self.requests+=1
                if '/status?' in url:return {'success':True,'jobs':[{'id':123456,'status':status}]}
                return {'success':True,'jobs':jobs,'nextCursor':None}
        with patch('campus_gigs.engine036.Transport',T):return refresh(s,50)
    def test_jobicy_publishes_with_original_link_and_credit(self):
        s=self.source('jobicy');r=self.run_jobicy(s,[self.jobicy()]);self.assertEqual(r['published'],1)
        job=s.jobs.get();self.assertEqual(job.application_url,self.jobicy()['url']);self.assertTrue(job.active);self.assertEqual(job.verification036.evidence['verification_method'],'provider_status_api');self.assertIn('Jobicy',serialize(job)['employer']);self.assertFalse(serialize(job)['engine_verified']);self.assertTrue(eligible_jobs('').filter(pk=job.pk).exists());self.assertEqual(audit()['partner_verified'],1)
    def test_jobicy_explicit_closure_not_absence(self):
        s=self.source('jobicy');self.run_jobicy(s,[self.jobicy()]);self.run_jobicy(s,[],status='active');self.assertTrue(s.jobs.get().active);self.run_jobicy(s,[],status='closed');self.assertFalse(s.jobs.get().active)
    def test_unpaid_remote_and_experience_exclusions(self):
        s=self.source('jobicy');self.run_jobicy(s,[self.jobicy(jobDescription='Unpaid role. No experience required.'),self.jobicy(id=123457,jobDescription='Paid role. 5 years of experience required.')]);self.assertEqual(s.jobs.count(),1);job=s.jobs.get();self.assertFalse(job.paid_confirmed);self.assertEqual(job.compensation,'Unpaid');self.assertFalse(eligible_jobs('').filter(pk=job.pk).exists());self.assertTrue(eligible_jobs('',include_experience=True).filter(pk=job.pk).exists());self.assertEqual(audit()['active_qualifying_distinct'],0);self.assertEqual(audit()['active_unpaid_remote'],1)
    def test_himalayas_status_api(self):
        s=self.source('himalayas');raw=self.himalayas()
        class T(FakeTransport):
            def json(self,url):
                self.requests+=1
                if '/api/companies/' in url:return {'job':raw}
                return {'jobs':[raw],'totalCount':1}
        with patch('campus_gigs.engine036.Transport',T):r=refresh(s,50)
        self.assertEqual(r['published'],1);job=s.jobs.get();self.assertEqual(job.application_url,raw['applicationLink']);self.assertEqual(job.nigeria_eligibility_status,'confirmed');self.assertIn('Himalayas',serialize(job)['source'])
    def test_automatic_scope_missing_or_revoked_grant_is_denied(self):
        from .autonomous_feeds056 import MODE
        s=self.source('jobicy'); self.run_jobicy(s,[self.jobicy()]); job=s.jobs.get()
        ev=s.evidence037
        for details in ({}, {'approval_mode':'manual'}, {'approval_mode':MODE}, {'approval_mode':MODE,'publisher_digest':'revoked'}, {'approval_mode':MODE,'publisher_digest':'valid'}):
            ev.details=details; ev.save(update_fields=['details'])
            expected=details.get('approval_mode')!=MODE or details.get('publisher_digest')=='valid'
            with patch('campus_gigs.autonomous_feeds056.allowed_digests',return_value=['valid']):
                self.assertEqual(eligible_jobs('').filter(pk=job.pk).exists(),expected)
                self.assertEqual(audit()['partner_verified'],int(expected))

    def test_jobicy_unknown_is_not_published(self):
        s=self.source('jobicy');self.run_jobicy(s,[self.jobicy()],status='unknown');self.assertEqual(s.jobs.count(),0)
