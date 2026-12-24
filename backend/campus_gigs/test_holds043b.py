from django.test import TestCase
from .models import JobCandidate
from .holds043b import record_outcome, summarize
from .expansion043 import enrich_from_page
from django.db.models import Count

class HoldTests(TestCase):
    def setUp(self):
        self.row={'source_id':'job1','title':'Support specialist','employer':'Example','application_url':'https://example.org/job/1','location':'Remote'}
    def put(self,decision,reason):
        return record_outcome(JobCandidate,'Example',self.row,self.row['application_url'],decision,reason,'potential')
    def counts(self):
        return summarize(JobCandidate.objects.values('review_status','description').annotate(n=Count('pk')).values_list('review_status','description','n'))
    def test_reject_not_pending(self):
        self.put('reject','unpaid');self.assertEqual(JobCandidate.objects.get().review_status,'auto_excluded');self.assertEqual(self.counts()['excluded'],1)
    def test_latest_reason_and_no_duplicate(self):
        self.put('hold','pay_unconfirmed');self.put('hold','beginner_evidence_missing');self.assertEqual(JobCandidate.objects.count(),1);self.assertEqual(self.counts()['reasons'][0]['reason'],'beginner_evidence_missing')
    def test_exclusion_can_be_rechecked(self):
        self.put('reject','unpaid');self.put('hold','pay_unconfirmed');self.assertEqual(self.counts()['evidence_hold'],1)
    def test_owner_rejection_retained(self):
        c=self.put('hold','pay_unconfirmed');JobCandidate.objects.filter(pk=c.pk).update(review_status='rejected');self.put('hold','beginner_evidence_missing');self.assertEqual(JobCandidate.objects.get().review_status,'rejected')

from django.test import SimpleTestCase
from .models import JobSource
from .automation035 import board_config
from .engine036 import screen

class StructuredRecoveryTests(SimpleTestCase):
    def setUp(self):
        self.cfg=board_config(JobSource(name='Example',base_url='https://jobs.lever.co/example',access_method='lever'))
        self.row={'source_id':'1','title':'Support specialist','employer':'Example','application_url':'https://jobs.lever.co/example/1','location':'Remote','workplace_type':'remote','_screening_description':'Support customers.'}
    def evidence(self):
        return {'title':'Support specialist','baseSalary':{'currency':'NGN','value':{'minValue':100000,'unitText':'MONTH'}},'experienceRequirements':{'monthsOfExperience':12},'jobLocationType':'TELECOMMUTE','applicantLocationRequirements':{'@type':'Country','name':'Nigeria'}}
    def test_hold_can_pass_with_explicit_evidence(self):
        self.assertEqual(screen(self.row,self.cfg,True)[:2],('hold','beginner_evidence_missing'))
        self.assertEqual(screen(enrich_from_page(self.row,[self.evidence()]),self.cfg,True)[0::3],('publish','confirmed'))
    def test_evidence_does_not_override_unpaid(self):
        row=dict(self.row,_screening_description='Unpaid role.')
        result=screen(enrich_from_page(row,[self.evidence()]),self.cfg,True)
        self.assertEqual(result[0],'publish');self.assertFalse(result[2]['paid_confirmed']);self.assertEqual(result[2]['pay'],'Unpaid')
    def test_evidence_does_not_override_foreign_location(self):
        row=dict(self.row,location='Remote - US only')
        self.assertNotEqual(screen(enrich_from_page(row,[self.evidence()]),self.cfg,True)[0],'publish')
