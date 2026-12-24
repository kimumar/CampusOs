from django.test import TestCase
from django.utils import timezone
from .models import JobSource,JobOpportunity
from .policy import eligible_jobs

class StudentFeedEligibilityTests(TestCase):
    def setUp(self):
        self.source=JobSource.objects.create(name='AI Tests',base_url='https://example.org',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
    def make(self,ident,status):
        job=JobOpportunity.objects.create(source=self.source,external_job_id=ident,title='Entry AI Annotation',employer='Test',arrangement='remote',
            nigeria_eligible=(status=='confirmed'),nigeria_eligibility_status=status,paid_confirmed=True,undergraduate_eligible=True,
            application_url='https://example.org/'+ident,active=True,last_verified=timezone.now())
        from .test_m17_r133 import verified_fixture
        verified_fixture(job);return job
    def test_eligible_or_potential_but_never_excluded(self):
        a=self.make('confirmed','confirmed');b=self.make('potential','potential');c=self.make('excluded','excluded');d=self.make('unknown','unknown')
        ids=set(eligible_jobs().values_list('id',flat=True))
        self.assertEqual(ids,{a.pk,b.pk})

    def test_state_feed_retains_same_remote_eligibility_gate(self):
        a=self.make('confirmed','confirmed');b=self.make('potential','potential');self.make('excluded','excluded');self.make('unknown','unknown')
        self.assertEqual(set(eligible_jobs('Lagos').values_list('id',flat=True)),{a.pk,b.pk})
