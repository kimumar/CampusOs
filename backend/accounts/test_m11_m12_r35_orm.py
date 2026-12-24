"""Native ORM acceptance fixtures; no live providers or money movement."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from cwic.models import PolicyAcceptance,DomainEvent,University
from .models import StudentUser,AmbassadorAppointmentM12
from .remote_m11_r12 import publish_legal,permits_notification,current,publish
from .legal_acceptance_m11_r35 import status,acknowledge,registration_proof,registration_documents,pending
from .remote_content_m11_r35 import publish as publish_content,notices,revision
from .performance_m12_r12 import refresh_week,private_reports

class LegalRemoteR35(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r35-owner@example.test','Synthetic-R35-Only!')
        self.student=StudentUser.objects.create_user(email='r35-student@example.test',password='Synthetic-R35-Only!',email_verified=True)
    def test_reacceptance_and_exact_registration(self):
        old=publish_legal(self.owner,'terms','Terms','Old text',0)
        digest=status(self.student)[0]['document_sha256']
        with self.assertRaises(RuntimeError):acknowledge(self.student,old.pk,None)
        acknowledge(self.student,old.pk,digest);acknowledge(self.student,old.pk,digest)
        self.assertEqual(PolicyAcceptance.objects.filter(user=self.student).count(),1)
        new=publish_legal(self.owner,'terms','Terms','New text',1)
        self.assertEqual(pending(self.student)[0]['id'],new.pk)
        with self.assertRaises(RuntimeError):acknowledge(self.student,old.pk,digest)
        with self.assertRaises(ValueError):registration_proof({str(old.pk):digest})
        rows=registration_documents();self.assertEqual(registration_proof({str(r['id']):r['document_sha256'] for r in rows}),[new.pk])
        self.assertEqual(PolicyAcceptance.objects.filter(user=self.student).count(),1)
    def test_remote_overlay_revision_and_restriction(self):
        token=revision();row=publish_content(self.owner,0,{'academics':'Reviewed note'},'Synthetic content')
        self.assertNotEqual(token,revision());self.assertTrue(notices()['notices']['academics'].endswith('Reviewed note'))
        with self.assertRaises(ValueError):publish_content(self.owner,0,{},'Stale')
        with self.assertRaises(PermissionError):publish_content(self.student,row.pk,{},'Denied')
        rev,config=current();publish(self.owner,{**config,'disabled_notifications':['insight','ambassador_report']},rev,'Synthetic pause')
        self.assertFalse(permits_notification('insight'));self.assertFalse(permits_notification('ambassador_report'));self.assertTrue(permits_notification('circle'))
    def test_report_replay_and_scope(self):
        uni=University.objects.create(code='r35-university',name='Synthetic University')
        ap=AmbassadorAppointmentM12.objects.create(user=self.student,university=uni,role='lead',agreement_text='Synthetic',agreement_digest='a'*64,appointed_by=self.owner)
        other=StudentUser.objects.create_user(email='r35-other@example.test',password='Synthetic-R35-Only!',email_verified=True)
        day=timezone.now().date();day-=timedelta(days=day.weekday()+7)
        value={'week':day.isoformat(),'end_exclusive':(day+timedelta(days=7)).isoformat(),'individuals':[{'appointment':ap.pk,'score':5}],'ranking_status':'provisional_local_evidence_only','financial_authority':False}
        with patch('accounts.performance_m12_r12.report',return_value=value):
            created,first=refresh_week(day);self.assertTrue(created)
            created,repeat=refresh_week(day);self.assertFalse(created);self.assertEqual(first.pk,repeat.pk)
        with patch('accounts.performance_m12_r12.report',return_value={**value,'individuals':[{'appointment':ap.pk,'score':10}]}):
            created,latest=refresh_week(day);self.assertTrue(created);self.assertEqual(latest.payload['previous'],first.pk)
        self.assertEqual(private_reports(self.student)[0]['individuals'][0]['score'],10)
        self.assertEqual(private_reports(other),[])
