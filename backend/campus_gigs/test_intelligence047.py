"""Real Django integration regressions, exercised by the local installer."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from .models import JobSource, SourceEvidence037, JobCandidate
from .automation035 import board_config
from .engine036 import screen, refresh
from .holds043b import stored_reason
from .recovery044 import attempt_history, ATTEMPT
from .models import MaintenanceRun
from .semantics047 import VERSION

class SemanticScreen047(SimpleTestCase):
    def setUp(self):
        self.cfg=board_config(JobSource(name='047',base_url='https://jobs.lever.co/example',access_method='lever'))
        self.row={'source_id':'a','title':'Support Specialist','employer':'Example','location':'Remote - Nigeria','workplace_type':'remote','application_url':'https://jobs.lever.co/example/a','_screening_description':'No prior experience required.'}
    def test_implicit_entry_path(self):
        for text in ('Minimum 18 months in a similar role.','Training provided. Basic knowledge of Excel.','Recent graduates welcome.'):
            with self.subTest(text=text):self.assertEqual(screen(dict(self.row,_screening_description=text),self.cfg,True)[0],'publish')
    def test_mandatory_overrides_positive(self):
        for text in ('Fresh graduates welcome. Minimum 36 months of experience required.','No experience required. At least three years of experience required.'):
            with self.subTest(text=text):self.assertEqual(screen(dict(self.row,_screening_description=text),self.cfg,True)[0],'reject')
    def test_structured_high_requirement(self):
        self.assertEqual(screen(dict(self.row,_structured_experience_months=36),self.cfg,True)[0],'reject')
    def test_french_and_chinese(self):
        for text in ('Aucune expérience requise. Poste en télétravail. Candidats du monde entier acceptés.','无需工作经验。全远程工作。接受全球申请者。'):
            with self.subTest(text=text):self.assertEqual(screen(dict(self.row,location='Remote',_screening_description=text),self.cfg,True)[0::3],('publish','confirmed'))
    def test_foreign_restriction_wins(self):
        row=dict(self.row,location='Remote',_screening_description='无需工作经验。全远程工作。接受全球申请者。仅限中国。')
        self.assertNotEqual(screen(row,self.cfg,True)[0],'publish')
    def test_r81_explicit_locations_and_arrangements(self):
        for location in ('Worldwide Remote','Remote - Africa','Remote: Nigeria'):
            self.assertEqual(screen(dict(self.row,location=location),self.cfg,True)[0::3],('publish','confirmed'))
        row=dict(self.row,location='Lagos, Nigeria',workplace_type='',_screening_description='Required experience: none.\nWork arrangement: On-site')
        self.assertEqual(screen(row,self.cfg,True)[0],'publish')
        self.assertNotEqual(screen(dict(row,location='London, UK'),self.cfg,True)[0],'publish')
        self.assertNotEqual(screen(dict(self.row,_screening_description='No experience required. Must reside in the UK.'),self.cfg,True)[0],'publish')
    def test_unknown_compensation_still_qualifies(self):
        result=screen(self.row,self.cfg,True);self.assertEqual(result[0],'publish');self.assertFalse(result[2]['paid_confirmed'])
    def test_unpaid_supplementary_only(self):
        row=dict(self.row,_screening_description='Unpaid role. No experience required.')
        result=screen(row,self.cfg,True);self.assertEqual(result[0],'publish');self.assertEqual(result[2]['pay'],'Unpaid')
        self.assertNotEqual(screen(dict(row,location='Remote'),self.cfg,True)[0],'publish')
        self.assertNotEqual(screen(dict(row,location='Lagos, Nigeria',workplace_type='hybrid'),self.cfg,True)[0],'publish')

class EvidencePersistence047(TestCase):
    def setUp(self):
        self.s=JobSource.objects.create(name='047 Integration',base_url='https://jobs.lever.co/example',access_method='lever',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        SourceEvidence037.objects.create(source=self.s,permission_expires=timezone.now()+timedelta(days=7),status='connected')
        self.row={'source_id':'a','title':'Support Specialist','employer':'Example','location':'Remote - Nigeria','workplace_type':'remote','application_url':'https://jobs.lever.co/example/a','_screening_description':'Minimum 18 months in a similar role.'}
    def test_committed_recovery_only(self):
        with patch('campus_gigs.engine036.collect',return_value={'candidates':[self.row],'errors':[]}),patch('campus_gigs.engine036.Transport.public_page',return_value=b'<html>Apply</html>'):
            result=refresh(self.s,20,recovery_ids={'a','absent'})
        self.assertEqual(result['assessed_ids047'],['a']);self.assertEqual(result['published'],1)
        evidence=self.s.jobs.get().verification036.evidence['assessment047'];self.assertEqual(evidence['version'],VERSION);self.assertEqual(evidence['dimensions']['availability'],'verified')
    def test_old_selected_ids_are_not_assessment(self):
        now=timezone.now();MaintenanceRun.objects.create(task=ATTEMPT,status='success',finished_at=now,details={'source_id':self.s.pk,'candidate_ids':[1,2,3]})
        MaintenanceRun.objects.create(task=ATTEMPT,status='success',finished_at=now,details={'source_id':self.s.pk,'candidate_ids':[4,5],'assessed_candidate_ids047':[4],'policy047':VERSION})
        self.assertEqual(attempt_history(now)[0],{4})
    def test_hold_keeps_derived_evidence(self):
        row=dict(self.row,_screening_description='Support customers.');
        with patch('campus_gigs.engine036.collect',return_value={'candidates':[row],'errors':[]}),patch('campus_gigs.engine036.Transport.public_page',return_value=b'<html>Apply</html>'):
            result=refresh(self.s,20)
        self.assertEqual(result['published'],0);c=JobCandidate.objects.get(source_id='a');self.assertEqual(stored_reason(c.description),'beginner_evidence_missing');self.assertIn('CW047:',c.description);self.assertNotIn('Support customers.',c.description)
