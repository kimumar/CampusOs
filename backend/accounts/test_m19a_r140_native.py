"""Staged disposable Django ORM tests; no external calls."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import DomainEvent
from campus_gigs.models import JobSource,JobOpportunity,JobCandidate
from campus_gigs.models036 import JobVerification036
from campus_gigs.policy import publication_catalogue
from .models import StudentUser
from .campaigns_r64 import PREFIX
from .employer_publication_r74 import SOURCE,source_name,active_vacancy
from hashlib import sha256

@override_settings(CW_GROUP_E_RELEASE_ACCEPTED=True)
class M19ANative(TestCase):
    def setUp(self):
        self.stamp=timezone.now();self.employer=StudentUser.objects.create_user(email='r140-employer@example.invalid',email_verified=True);self.pid=str(self.employer.pk)
        gate=patch('accounts.group_f_r75.activation_ready',return_value=True);gate.start();self.addCleanup(gate.stop)
        self.partner=self.event('partner',self.pid,{'state':'approved'})
        self.source=JobSource.objects.create(name=source_name(self.pid),base_url='https://example.com',access_method=SOURCE,enabled=True,distribution_permitted=True,terms_checked_at=self.stamp)
        self.job=JobOpportunity.objects.create(source=self.source,external_job_id='r140-vacancy',title='Graduate Technical Associate',employer='Synthetic employer',arrangement='remote',nigeria_eligible=True,nigeria_eligibility_status='confirmed',paid_confirmed=True,undergraduate_eligible=True,active=True,application_url='https://example.com/jobs/r140',last_verified=self.stamp,deadline=self.stamp+timedelta(days=7))
        digest=sha256(self.job.application_url.encode()).hexdigest();JobVerification036.objects.create(job=self.job,canonical_hash=digest,fingerprint=digest,observed_at=self.stamp,evidence={'http_verified':True,'verification_method':'employer_review'})
        self.vacancy=self.event('employer_vacancy','r140-vacancy',{'state':'published','partner':self.pid,'partner_revision':self.partner.pk,'job':self.job.pk,'title':self.job.title,'url':self.job.application_url})
    def event(self,kind,identity,payload):
        from uuid import uuid4
        return DomainEvent.objects.create(key='r140:'+uuid4().hex,kind=PREFIX+kind,payload={'identity':identity,**payload})
    def visible(self):return publication_catalogue(timezone.now()).filter(pk=self.job.pk).exists()
    def test_current_revision_and_suspension(self):
        self.assertTrue(self.visible());self.assertEqual(active_vacancy('r140-vacancy',self.pid).pk,self.job.pk)
        self.event('partner',self.pid,{'state':'suspended'});self.assertFalse(self.visible());self.assertIsNone(active_vacancy('r140-vacancy',self.pid))
        self.event('partner',self.pid,{'state':'approved'});self.assertFalse(self.visible())
    def test_title_tamper_and_revoke(self):
        self.assertTrue(self.visible());self.job.title='Different vacancy';self.job.save(update_fields=['title']);self.assertFalse(self.visible())
        self.job.title=self.vacancy.payload['title'];self.job.save(update_fields=['title']);self.event('employer_vacancy','r140-vacancy',{**self.vacancy.payload,'state':'revoked'});self.assertFalse(self.visible())
    def test_source_permission_and_expiry(self):
        self.assertTrue(self.visible());self.source.enabled=False;self.source.save(update_fields=['enabled']);self.assertFalse(self.visible());self.source.enabled=True;self.source.save(update_fields=['enabled']);self.job.deadline=self.stamp-timedelta(seconds=1);self.job.save(update_fields=['deadline']);self.assertFalse(self.visible())
    def test_owner_rejection(self):
        self.assertTrue(self.visible());JobCandidate.objects.create(source_name=self.source.name,source_id=self.job.external_job_id,employer=self.job.employer,title=self.job.title,application_url=self.job.application_url,review_status='rejected');self.assertFalse(self.visible())
