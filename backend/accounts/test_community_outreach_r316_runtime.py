"""Staged isolated ORM acceptance; never run against production."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from cwic.models import AcademicMembership,AcademicUnit,Department,University
from . import community_ambassador_m48a as community,community_outreach_m48c as outreach
from .community_ambassador_rules_m48a import CONSENT_VERSION,CONSENT_SHA256
from .community_outreach_rules_m48c import CONSENT_DIGEST
from .models import CommunityOutreachEventM48C as Event,CommunityOutreachAttendanceM48C as Attendance,GrowthCampaignM03 as Campaign
@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class OutreachRuntime(TestCase):
    @classmethod
    def setUpTestData(cls):
        U=get_user_model();cls.owner=U.objects.create_superuser(email='outreach-owner@example.test',password='SyntheticOnlyR316!',email_verified=True)
        cls.a=U.objects.create_user(email='outreach-a@example.test',password='SyntheticOnlyR316!',email_verified=True);cls.b=U.objects.create_user(email='outreach-b@example.test',password='SyntheticOnlyR316!',email_verified=True);cls.c=U.objects.create_user(email='outreach-c@example.test',password='SyntheticOnlyR316!',email_verified=True)
        cls.uni=University.objects.create(code='r316-outreach',name='Synthetic university');d=Department.objects.create(code='r316-outreach-a',name='A');d2=Department.objects.create(code='r316-outreach-b',name='B')
        cls.unit=AcademicUnit.objects.create(university=cls.uni,department=d,faculty='Synthetic');cls.unit2=AcademicUnit.objects.create(university=cls.uni,department=d2,faculty='Synthetic')
        for u,unit in ((cls.a,cls.unit),(cls.b,cls.unit),(cls.c,cls.unit2)):AcademicMembership.objects.create(user=u,unit=unit,verified=True,level='100')
    def setUp(self):
        community.configure(self.owner,self.uni.pk,'Synthetic region',3,True,'Reviewed cohort',0);self.ma=community.join(self.a,CONSENT_VERSION,CONSENT_SHA256,True);self.start=timezone.now()+timedelta(hours=1);self.end=self.start+timedelta(hours=1)
    def propose(self,scope='department',capacity=1):return outreach.propose(self.a,'orientation',scope,'Study event','Hall A',self.start,self.end,capacity)
    def approved(self):
        row=self.propose();return outreach.review(self.owner,row.pk,'approve',row.revision,'Reviewed event')
    def test_scope_and_owner_review(self):
        with self.assertRaises(PermissionError):self.propose('campus')
        row=self.propose()
        with self.assertRaises(ValueError):self.propose()
        with self.assertRaises(PermissionError):outreach.review(self.b,row.pk,'approve',row.revision,'Denied')
        with self.assertRaises(ValueError):outreach.review(self.owner,row.pk,'approve',0,'Stale')
        row=outreach.review(self.owner,row.pk,'approve',row.revision,'Reviewed');self.assertEqual(row.state,'approved');self.assertEqual(Campaign.objects.count(),0)
        self.assertIsNone(outreach.student_payload(self.b)['events'][0]['checkin_code']);self.assertEqual(outreach.student_payload(self.c)['events'],[])
    def test_capacity_replay_consent_and_withdrawal(self):
        row=self.approved()
        with self.assertRaises(ValueError):outreach.attend(self.b,row.pk,row.checkin_token,CONSENT_DIGEST,True)
        with patch('accounts.community_outreach_m48c.timezone.now',return_value=self.start):
            with self.assertRaises(ValueError):outreach.attend(self.c,row.pk,row.checkin_token,CONSENT_DIGEST,True)
            with self.assertRaises(ValueError):outreach.attend(self.b,row.pk,row.checkin_token,'bad',True)
            first=outreach.attend(self.b,row.pk,row.checkin_token,CONSENT_DIGEST,True);self.assertEqual(first.pk,outreach.attend(self.b,row.pk,row.checkin_token,CONSENT_DIGEST,True).pk)
            with self.assertRaises(ValueError):outreach.attend(self.a,row.pk,row.checkin_token,CONSENT_DIGEST,True)
            outreach.withdraw(self.c,row.pk);self.assertEqual(Attendance.objects.count(),1);outreach.withdraw(self.b,row.pk);self.assertEqual(Attendance.objects.count(),0)
    def test_campus_scope_and_suspended_organizer(self):
        community.lifecycle(self.owner,self.ma.pk,'assign',self.ma.revision,'Reviewed role','lead','campus');row=self.propose('campus');row=outreach.review(self.owner,row.pk,'approve',row.revision,'Reviewed')
        self.assertEqual(len(outreach.student_payload(self.c)['events']),1);community.suspend(self.owner,self.ma.pk,'Review')
        with patch('accounts.community_outreach_m48c.timezone.now',return_value=self.start):
            with self.assertRaises(ValueError):outreach.attend(self.c,row.pk,row.checkin_token,CONSENT_DIGEST,True)
        self.assertEqual(outreach.student_payload(self.c)['events'],[])
    def test_cancellation_disables_token(self):
        row=self.approved();token=row.checkin_token;row=outreach.review(self.owner,row.pk,'cancel',row.revision,'Cancelled');self.assertEqual(row.checkin_token,'')
        with patch('accounts.community_outreach_m48c.timezone.now',return_value=self.start):
            with self.assertRaises(ValueError):outreach.attend(self.b,row.pk,token,CONSENT_DIGEST,True)
