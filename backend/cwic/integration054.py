from datetime import timedelta
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from .models import University,Department,AcademicUnit,AcademicMembership,Announcement,DomainEvent,JournalEntry,FinanceClose,OpportunityEvidence,Opportunity,OpportunitySource
from .services import post_journal,record_event
from .finance054 import close_period,import_statement
from .governance054 import set_feature
from .push054 import targets
from .opportunity_service054 import verify_candidates
from unittest.mock import patch

class Integration054(TestCase):
    def setUp(self):
        self.now=timezone.now();u=get_user_model();self.owner=u.objects.create_user(email='owner054@example.test',password='SyntheticOnly!054',is_superuser=True,is_staff=True,email_verified=True);self.student=u.objects.create_user(email='student054@example.test',email_verified=True);self.other=u.objects.create_user(email='other054@example.test',email_verified=True)
        uni=University.objects.create(code='u054',name='U');other=University.objects.create(code='v054',name='V');dept=Department.objects.create(code='d054',name='Engineering')
        self.unit=AcademicUnit.objects.create(university=uni,department=dept,faculty='Engineering');unit=AcademicUnit.objects.create(university=other,department=dept,faculty='Engineering');AcademicMembership.objects.create(user=self.student,unit=self.unit,level='300',verified=True);AcademicMembership.objects.create(user=self.other,unit=unit,level='300',verified=True)
    def test_feature_restriction(self):
        client=APIClient();client.force_authenticate(self.student);self.assertEqual(client.get('/api/v1/cwic/connect/').status_code,200)
        set_feature(self.owner,'connect',self.unit.university_id,False);self.assertEqual(client.get('/api/v1/cwic/connect/').status_code,403)
        client.force_authenticate(self.other);self.assertEqual(client.get('/api/v1/cwic/connect/').status_code,200)
        # Free accounts may access Study Circles; the weekly session quota is
        # independently enforced by CwicIntegrationTests. Owner switches must
        # still restrict access globally or within a university.
        circles='/api/v1/cwic/circles/'
        set_feature(self.owner,'circles',None,True)
        self.assertEqual(client.get(circles).status_code,200)
        set_feature(self.owner,'circles',self.unit.university_id,False)
        client.force_authenticate(self.student)
        self.assertEqual(client.get(circles).status_code,403)
        client.force_authenticate(self.other)
        self.assertEqual(client.get(circles).status_code,200)
        set_feature(self.owner,'circles',None,False)
        self.assertEqual(client.get(circles).status_code,403)
        set_feature(self.owner,'circles',None,True)
        self.assertEqual(client.get(circles).status_code,200)
        client.force_authenticate(self.student)
        self.assertEqual(client.get(circles).status_code,403)
        set_feature(self.owner,'circles',self.unit.university_id,True)
        self.assertEqual(client.get(circles).status_code,200)
    def test_scoped_push(self):
        a=Announcement.objects.create(university=self.unit.university,unit=self.unit,level='300',title='Correct',body='No content in push',publisher=self.owner,expires_at=self.now+timedelta(days=1));event=record_event(key='test054',kind='connect.announcement.published',payload={'announcement_id':a.pk});self.assertEqual(set(targets(event,self.now).values_list('user_id',flat=True)),{self.student.pk})
    def test_period_lock(self):
        from .models import BankStatementLine
        from .accounting055m import approve_balance,record_bank_movement
        from .evidence053 import capture
        from django.core.files.uploadedfile import SimpleUploadedFile
        digest=capture(self.owner,SimpleUploadedFile('bank.pdf',b'%PDF-1.4\nsynthetic bank statement'))
        t=self.now-timedelta(days=2);boundary=self.now-timedelta(days=1)
        line=BankStatementLine.objects.create(fingerprint='a'*64,bank_reference='capital054',occurred_at=t,signed_kobo=100,imported_by=self.owner)
        a=record_bank_movement(actor=self.owner,statement_id=line.pk,kind='capital_contribution',evidence=digest).journal
        args=dict(reference=a.reference,occurred_at=t,description=a.description,lines=[('bank',100,0),('owner_capital',0,100)])
        approve_balance(actor=self.owner,start=t-timedelta(seconds=1),end=boundary,opening=0,closing=100,evidence=digest)
        close_period(self.owner,boundary,digest);self.assertEqual(post_journal(**args).pk,a.pk)
        with self.assertRaises(ValueError):post_journal(**dict(args,reference='new054'))
    def test_statement_dedupe(self):
        raw=b'reference,occurred_at,amount_ngn\na,2020-01-01T00:00:00Z,200\n';self.assertEqual(import_statement(self.owner,raw)['imported'],1);self.assertEqual(import_statement(self.owner,raw)['duplicates'],1)
    def test_governance_isolation(self):
        c=APIClient();c.force_authenticate(self.student);self.assertEqual(c.post('/api/v1/cwic/privacy/requests/',{'kind':'account_deletion','detail':'Please review'},format='json').status_code,201);self.assertEqual(len(c.get('/api/v1/cwic/privacy/requests/').data['results']),1);c.force_authenticate(self.other);self.assertEqual(c.get('/api/v1/cwic/privacy/requests/').data['results'],[])

    def test_fcm_fid_target(self):
        import json
        from .push054 import send
        with patch('cwic.push054.post',return_value={}) as provider:
            self.assertTrue(send('c'+'a'*21,'test-project','synthetic-access'))
            message=json.loads(provider.call_args.args[1])['message']
            self.assertEqual(message['fid'],'c'+'a'*21)
            self.assertNotIn('token',message)
            self.assertEqual(message['data'],{'action':'refresh_inbox'})
