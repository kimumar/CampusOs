from django.test import SimpleTestCase,TestCase
from django.utils import timezone
from django.db import IntegrityError,transaction
from .engine036 import screen,audit
from .models import JobSource,JobOpportunity
from .models036 import JobVerification036
from .automation035 import board_config

class Screening036(SimpleTestCase):
    def setUp(self):
        self.cfg=board_config(JobSource(name='Example',base_url='https://jobs.lever.co/example',access_method='lever'))
        self.row={'source_id':'1','title':'Junior Assistant','employer':'Example','application_url':'https://jobs.lever.co/example/1','location':'Remote - Nigeria','workplace_type':'remote','_screening_description':'Paid role. No prior experience required. Applicants from Nigeria are welcome.'}
    def test_paid_confirmed(self):self.assertEqual(screen(self.row,self.cfg,True)[0::3],('publish','confirmed'))
    def test_unknown_pay(self):self.row['_screening_description']='No prior experience required. Applicants from Nigeria are welcome.';result=screen(self.row,self.cfg,True);self.assertEqual(result[0],'publish');self.assertFalse(result[2]['paid_confirmed'])
    def test_unapproved(self):self.assertEqual(screen(self.row,self.cfg,False)[0],'hold')
    def test_wrong_board(self):self.row['application_url']='https://jobs.lever.co/another/1';self.assertEqual(screen(self.row,self.cfg,True)[0],'reject')
    def test_excluded(self):self.row['_screening_description']+=' US only.';self.assertEqual(screen(self.row,self.cfg,True)[0],'reject')
    def test_senior(self):self.row['title']='Senior Assistant';self.assertEqual(screen(self.row,self.cfg,True)[0],'reject')
    def test_potential(self):self.row.update(location='Remote',_screening_description='Paid role. No prior experience required.');self.assertEqual(screen(self.row,self.cfg,True)[0::3],('publish','potential'))
    def test_state(self):self.row.update(location='Lagos, Nigeria',workplace_type='hybrid');decision,_,meta,status=screen(self.row,self.cfg,True);self.assertEqual((decision,meta['state'],status),('publish','Lagos','confirmed'))
    def test_expired(self):self.row['deadline']='2000-01-01';self.assertEqual(screen(self.row,self.cfg,True)[0],'reject')

class Audit036(TestCase):
    def test_legacy_not_certified(self):
        s=JobSource.objects.create(name='Example',base_url='https://jobs.lever.co/example',access_method='lever',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        j=JobOpportunity.objects.create(source=s,external_job_id='1',title='Junior Assistant',employer='Example',arrangement='remote',application_url='https://jobs.lever.co/example/1',active=True,undergraduate_eligible=True,paid_confirmed=True,nigeria_eligible=True,nigeria_eligibility_status='confirmed',last_verified=timezone.now())
        self.assertEqual(audit()['active_paid_distinct'],0)
        JobVerification036.objects.create(job=j,canonical_hash='a'*64,fingerprint='b'*64,evidence={'http_verified':True})
        self.assertEqual(audit()['active_paid_distinct'],1)


class SavedJobs036(TestCase):
    def test_saved_isolation_and_unpaid_exclusion(self):
        from datetime import timedelta
        from accounts.models import StudentUser
        from rest_framework.test import APIClient
        a=StudentUser.objects.create_user(email='saved-a@example.test',password='FixturePass123!',email_verified=True,paid_until=timezone.now()+timedelta(days=3))
        b=StudentUser.objects.create_user(email='saved-b@example.test',password='FixturePass123!',email_verified=True,paid_until=timezone.now()+timedelta(days=3))
        s=JobSource.objects.create(name='Saved source',base_url='https://jobs.lever.co/example',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        j=JobOpportunity.objects.create(source=s,external_job_id='a',title='Junior Assistant',employer='Example',arrangement='remote',application_url='https://jobs.lever.co/example/a',active=True,undergraduate_eligible=True,paid_confirmed=True,nigeria_eligible=True,nigeria_eligibility_status='confirmed',last_verified=timezone.now())
        from .test_m17_r133 import verified_fixture
        verified_fixture(j)
        c=APIClient();c.force_authenticate(a);url=f'/api/v1/gigs/jobs/{j.pk}/saved/'
        self.assertTrue(c.post(url).data['saved']);self.assertTrue(c.post(url).data['saved'])
        self.assertEqual(c.get('/api/v1/gigs/jobs/?section=saved').data['total'],1)
        c.force_authenticate(b);self.assertFalse(c.get(url).data['saved']);self.assertEqual(c.get('/api/v1/gigs/jobs/?section=saved').data['total'],0)
        c.force_authenticate(a);self.assertFalse(c.delete(url).data['saved'])
        j.paid_confirmed=False;j.save(update_fields=['paid_confirmed'])
        self.assertEqual(c.post(url).status_code,404)


class Recommendations036(TestCase):
    def test_department_ranking_and_eligibility(self):
        from datetime import timedelta
        from accounts.models import StudentUser, StudentProfile
        from rest_framework.test import APIClient
        from .models import CareerCategory, StudentJobPreference
        now=timezone.now()
        user=StudentUser.objects.create_user(email='recommend@example.test',email_verified=True,paid_until=now+timedelta(days=3))
        StudentProfile.objects.create(user=user,department='Physics')
        StudentJobPreference.objects.create(user=user,residence_state='Oyo')
        source=JobSource.objects.create(name='Recommendation fixture',base_url='https://jobs.lever.co/example',enabled=True,distribution_permitted=True,terms_checked_at=now)
        research=CareerCategory.objects.create(slug='research',name='Research')
        general=CareerCategory.objects.create(slug='general',name='General')
        def make(key, category, **overrides):
            fields=dict(source=source,external_job_id=key,title=key,employer='Example',arrangement='remote',application_url='https://jobs.lever.co/example/'+key,active=True,undergraduate_eligible=True,paid_confirmed=True,nigeria_eligible=True,nigeria_eligibility_status='confirmed',last_verified=now)
            fields.update(overrides)
            job=JobOpportunity.objects.create(**fields)
            from .test_m17_r133 import verified_fixture
            verified_fixture(job,observed=fields['last_verified']);job.categories.add(category);return job
        matched=make('matched',research,last_verified=now-timedelta(days=1))
        potential=make('potential',research,nigeria_eligible=False,nigeria_eligibility_status='potential')
        other=make('other',general)
        make('unpaid',research,paid_confirmed=False)
        make('wrong-state',research,arrangement='hybrid',state='Lagos')
        make('excluded',research,nigeria_eligible=False,nigeria_eligibility_status='excluded')
        make('expired',research,deadline=now-timedelta(days=1))
        client=APIClient();client.force_authenticate(user)
        response=client.get('/api/v1/gigs/jobs/?section=recommended')
        self.assertEqual(response.status_code,200)
        self.assertEqual([row['id'] for row in response.data['results']],[matched.pk,potential.pk,other.pk])
        self.assertIn('Matches your department’s career category (not a qualification check)',response.data['results'][0]['recommendation_reasons'])
        self.assertNotIn('Matches your department’s career category (not a qualification check)',response.data['results'][2]['recommendation_reasons'])
        self.assertEqual(client.get('/api/v1/gigs/jobs/?section=recommended&eligibility=confirmed').data['total'],2)
        user.paid_until=None;user.save(update_fields=['paid_until'])
        self.assertEqual(client.get('/api/v1/gigs/jobs/?section=recommended').status_code,403)
