"""M42C native acceptance with synthetic listings and isolated student accounts."""
from datetime import timedelta
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from accounts.models import StudentProfile
from cwic.assistant_contract_r136 import Authority, ContractDenied
from cwic.career_assistant_r137 import read_career
from .models import JobSource, JobOpportunity, CareerCategory
from .models036 import JobVerification036
from .views import catalogue, catalogue_detail

@override_settings(CWIC_CANDIDATE_ENABLED=True,CW_OPPORTUNITIES_ENABLED=True,CW_TRUST_ENABLED=False)
class StudentMatchingM42C(TestCase):
    def setUp(self):
        self.now=timezone.now();U=get_user_model()
        self.plus=U.objects.create_user(email='m42c-plus@example.test',email_verified=True,paid_until=self.now+timedelta(days=2))
        self.free=U.objects.create_user(email='m42c-free@example.test',email_verified=True)
        self.lifetime=U.objects.create_user(email='m42c-life@example.test',email_verified=True,complimentary_lifetime=True)
        StudentProfile.objects.create(user=self.plus,department='Computer Science')
        StudentProfile.objects.create(user=self.lifetime,department='Computer Science')
        self.source=JobSource.objects.create(name='M42C synthetic',base_url='https://example.test/feed',access_method='json',enabled=True,distribution_permitted=True,terms_checked_at=self.now)
        self.category=CareerCategory.objects.create(slug='software',name='Software')
        self.addCleanup(patch.stopall)
        patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False).start()
    def job(self,key,hours=10,eligibility='confirmed',**kw):
        defaults=dict(source=self.source,external_job_id=key,title='Remote SIWES Internship',employer='Synthetic',application_url='https://example.test/job/'+key,arrangement='remote',active=True,undergraduate_eligible=True,paid_confirmed=True,nigeria_eligibility_status=eligibility,nigeria_eligible=eligibility=='confirmed',last_verified=self.now)
        defaults.update(kw);job=JobOpportunity.objects.create(**defaults);job.categories.add(self.category)
        digest=sha256(key.encode()).hexdigest();JobVerification036.objects.create(job=job,canonical_hash=digest,fingerprint=digest,observed_at=self.now,evidence={'http_verified':True,'compensation_status':'paid','skills046d':[{'skill':'Python','level':'required'}],'assessment047':{'student_work_r242':{'role_types':['internship'],'weekly_hours':[hours,hours],'hours_status':'supported','conflicts':[],'flexibility':'flexible'},'dimensions':{'beginner':'supported'}}})
        return job
    def request(self,user,query='remote internship; skills: Python; hours: 15'):
        return SimpleNamespace(user=user,query_params={'section':'recommended','q':query})
    def test_manual_assistant_parity_and_unknown(self):
        fit=self.job('fit');uncertain=self.job('potential',eligibility='potential');self.job('too-many',hours=40);self.job('excluded',eligibility='excluded');self.job('expired',deadline=self.now-timedelta(days=1))
        request=self.request(self.plus);r=catalogue(request);self.assertEqual(r.status_code,200);self.assertEqual([x['id'] for x in r.data['results']][:2],[fit.pk,uncertain.pk]);self.assertEqual(r.data['results'][1]['nigeria_eligibility_status'],'potential')
        a=Authority(str(self.plus.pk),'r244',frozenset({'gigs'}));out=read_career('career.gigs.read',{'query':request.query_params['q']},a,a,user=self.plus)
        self.assertEqual([x['id'] for x in out['results']],[x['id'] for x in r.data['results']]);self.assertEqual(out['results'][0]['application_url'],fit.application_url);self.assertEqual(out['results'][0]['matched_skills'],['Python']);self.assertFalse(out['generated']);self.assertEqual(catalogue_detail(SimpleNamespace(user=self.plus),fit.pk).data['application_url'],fit.application_url)
    def test_paid_access_downgrade_and_publication_revocation(self):
        j=self.job('visible');self.assertEqual(catalogue(self.request(self.free)).status_code,403);self.assertEqual(catalogue(self.request(self.lifetime)).status_code,200)
        j.active=False;j.save(update_fields=['active']);self.assertEqual(catalogue(self.request(self.plus)).data['results'],[])
        self.plus.paid_until=self.now-timedelta(seconds=1);self.plus.save(update_fields=['paid_until']);self.assertEqual(catalogue(self.request(self.plus)).status_code,403)
        a=Authority(str(self.plus.pk),'r244',frozenset({'gigs'}));with_denied=lambda:read_career('career.gigs.read',{'query':'remote work'},a,a,user=self.plus)
        with self.assertRaises(ContractDenied):with_denied()
    def test_invalid_context_and_no_model(self):
        self.job('fit')
        with patch('cwic.career_ai_r139.recover',side_effect=AssertionError('No inference')):
            self.assertEqual(catalogue(self.request(self.plus,'remote; hours: 999')).status_code,400)
            self.assertEqual(catalogue(self.request(self.plus,'remote work')).status_code,200)
