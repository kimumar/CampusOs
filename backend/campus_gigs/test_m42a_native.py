"""Staged isolated Django acceptance. No live publisher or model access."""
from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from .models import JobSource, JobOpportunity, JobCandidate
from .models036 import JobVerification036
from .automation035 import board_config
from .engine036 import screen
from .policy import publication_catalogue
from .views import serialize
from .legacy055k import prepare
from .ai_review_import034 import queue_items

class QualificationM42A(SimpleTestCase):
    def test_screen_and_model_independence(self):
        cfg=board_config(JobSource(name='M42A',base_url='https://jobs.lever.co/example',access_method='lever'))
        row={'source_id':'a','title':'Paid Part-time Support Internship','employer':'Example','location':'Remote - Nigeria','workplace_type':'remote','application_url':'https://jobs.lever.co/example/a','_screening_description':'No experience required. 20 hours per week.'}
        with patch('cwic.career_ai_r139.recover',side_effect=AssertionError('Routine model call')):
            self.assertEqual(screen(row,cfg,True)[0],'publish')
            self.assertEqual(screen(dict(row,_screening_description='No experience required. Unpaid role.'),cfg,True)[0:2],('hold','compensation_conflict'))
            self.assertEqual(screen(dict(row,_screening_description='No experience required. Applicants from Nigeria cannot apply.'),cfg,True)[0],'reject')
            self.assertEqual(screen(dict(row,_screening_description='No experience required. Processing fee is mandatory.'),cfg,True)[0],'reject')
            self.assertNotEqual(screen(row,cfg,False)[0],'publish')

class CatalogueM42A(TestCase):
    def setUp(self):
        self.now=timezone.now();self.source=JobSource.objects.create(name='M42A',base_url='https://example.test/feed',access_method='json',enabled=True,distribution_permitted=True,terms_checked_at=self.now)
    def job(self,ident,**fields):
        j=JobOpportunity.objects.create(source=self.source,external_job_id=ident,title='Support internship',employer='Example',application_url='https://example.test/job/'+ident,arrangement='remote',active=True,undergraduate_eligible=True,paid_confirmed=True,nigeria_eligible=True,last_verified=self.now,**fields)
        JobVerification036.objects.create(job=j,canonical_hash=sha256(ident.encode()).hexdigest(),fingerprint=sha256(('fp'+ident).encode()).hexdigest(),observed_at=self.now,evidence={'http_verified':True,'compensation_status':'paid'})
        return j
    def test_expiry_revocation_unknown_and_owner_rejection(self):
        valid=self.job('valid',nigeria_eligibility_status='unknown',deadline=self.now+timedelta(days=1))
        expired=self.job('expired',nigeria_eligibility_status='confirmed',deadline=self.now)
        excluded=self.job('excluded',nigeria_eligibility_status='excluded')
        self.assertEqual(serialize(valid)['nigeria_eligibility_status'],'unknown')
        self.assertEqual(set(publication_catalogue(self.now).values_list('pk',flat=True)),{valid.pk})
        JobCandidate.objects.create(source_name=self.source.name,source_id='valid',employer='Example',title='Support internship',application_url=valid.application_url,review_status='rejected')
        self.assertFalse(publication_catalogue(self.now).exists())
        self.source.enabled=False;self.source.save(update_fields=['enabled']);self.assertFalse(publication_catalogue(self.now).exists())
    def test_bounded_legacy_replay_and_rejection_preservation(self):
        for i in range(5):
            JobOpportunity.objects.create(source=self.source,external_job_id=str(i),title='Support internship',employer='Example',application_url=f'https://example.test/job/{i}',arrangement='remote',active=True)
        first=prepare(limit=2);second=prepare(limit=2);third=prepare(limit=2)
        self.assertEqual([first['queued'],second['queued'],third['queued']],[2,2,1]);self.assertEqual(prepare(limit=2)['queued'],0)
        item={'platform':'micro1','title':'Support internship','external_id':'reject','application_url':'https://micro1.ai/jobs/reject','location':'Remote','source_evidence':'No experience required.'}
        queue_items([item],dry_run=False);JobCandidate.objects.filter(source_name='micro1',source_id='reject').update(review_status='rejected');queue_items([item],dry_run=False)
        self.assertEqual(JobCandidate.objects.get(source_name='micro1',source_id='reject').review_status,'rejected')
