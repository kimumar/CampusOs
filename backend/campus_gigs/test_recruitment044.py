from unittest.mock import patch
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from .models import JobSource, SourceEvidence037, JobCandidate
from .engine036 import refresh, screen
from .automation035 import board_config

class Recovery044Tests(TestCase):
    def setUp(self):
        self.source=JobSource.objects.create(name='Example 044',base_url='https://jobs.lever.co/example',access_method='lever',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        self.ev=SourceEvidence037.objects.create(source=self.source,permission_expires=timezone.now()+timedelta(days=7),status='operational',details={'vacancy_cursor043':'preserved'})
        self.row={'source_id':'r1','title':'Junior assistant','employer':'Example 044','application_url':'https://jobs.lever.co/example/r1','location':'Remote - Worldwide','workplace_type':'remote','_screening_description':'Salary commensurate with experience. No experience required.'}
    def test_contextual_pay(self):
        result=screen(self.row,board_config(self.source),True)
        self.assertEqual(result[0],'publish',msg=str(result))
    def test_mandatory_experience_still_excluded(self):
        row=dict(self.row,_screening_description='Competitive salary. Minimum 5 years of professional experience required.')
        self.assertEqual(screen(row,board_config(self.source),True)[0],'reject')
    def test_owner_reject_still_protected(self):
        JobCandidate.objects.create(source_name=self.source.name,source_id='r1',employer=self.row['employer'],title=self.row['title'],application_url=self.row['application_url'],review_status='rejected')
        with patch('campus_gigs.engine036.collect',return_value={'candidates':[self.row],'errors':[]}),patch('campus_gigs.engine036.Transport.public_page',return_value=b'<html>Apply for this role</html>'):
            result=refresh(self.source,20,recovery_ids={'r1'})
        self.assertEqual(result['published'],0,msg=str(result))
        self.assertEqual(self.source.jobs.count(),0)
    def test_recovery_publishes_only_selected_and_preserves_cursor(self):
        JobCandidate.objects.create(source_name=self.source.name,source_id='r1',employer=self.row['employer'],title=self.row['title'],application_url=self.row['application_url'],review_status='pending',description='pay_unconfirmed; eligibility: potential')
        other=dict(self.row,source_id='r2',title='Junior writer',application_url='https://jobs.lever.co/example/r2')
        with patch('campus_gigs.engine036.collect',return_value={'candidates':[self.row,other],'errors':[]}),patch('campus_gigs.engine036.Transport.public_page',return_value=b'<html>Apply for this role</html>'):
            result=refresh(self.source,20,recovery_ids={'r1'})
        self.assertEqual(result['published'],1,msg=str(result));self.assertEqual(self.source.jobs.count(),1)
        self.ev.refresh_from_db();self.assertEqual(self.ev.details['vacancy_cursor043'],'preserved')
        self.assertEqual(JobCandidate.objects.get(source_id='r1').review_status,'published')

    def test_dashboard_with_untracked_source(self):
        from django.template.loader import render_to_string
        html=render_to_string('campus_gigs/intelligence035.html',{'page':[{'name':'Untracked example','lifecycle':None}], 'audit036':{'hold_breakdown':{'reasons':[]}},'state':{}})
        self.assertIn('Awaiting automated classification',html)
