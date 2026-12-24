"""Django acceptance tests: not run in packaging environment without Django."""
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from cwic.models import University,Department,AcademicUnit,AcademicMembership
from accounts.business_m09 import current,publish,appoint,respond,end,submit_lead,review_lead,appointment_payload
from accounts.business_rules_m09 import defaults
from accounts.models import BusinessPolicyM09,AmbassadorAppointmentM12,CommercialLeadM15
from cwic.collaboration import quota_config

class BusinessM09Runtime(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model();cls.owner=User.objects.create_user(email='m09-owner@example.test',password='SyntheticOnly!23',is_staff=True,is_superuser=True,email_verified=True)
        cls.student=User.objects.create_user(email='m09-student@example.test',password='SyntheticOnly!23',email_verified=True)
        cls.other=User.objects.create_user(email='m09-other@example.test',password='SyntheticOnly!23',email_verified=True)
        u=University.objects.create(code='m09-test',name='M09 Synthetic University');d=Department.objects.create(code='m09-test',name='M09 Synthetic Department');unit=AcademicUnit.objects.create(university=u,department=d,faculty='Synthetic')
        AcademicMembership.objects.create(user=cls.student,unit=unit,level='100',verified=True)
        AcademicMembership.objects.create(user=cls.other,unit=unit,level='100',verified=True)
    def test_policy_publication_and_stale_writer(self):
        p=defaults();p['free_session_limit']=3;p['apply_session_quota']=True
        row=publish(self.owner,p,'Synthetic review',0);self.assertEqual(current()[0].pk,row.pk)
        # APPROVED_FREEMIUM_M24.md supersedes the legacy M09 quota. The
        # approved 2/week default may change only via the independent M24
        # owner policy, never through a legacy finance configuration.
        self.assertEqual(quota_config(),(2,7))
        from .academic_quota_m24 import current as quota_current, publish as publish_quota
        revision,limits=quota_current();limits['collaboration']=3
        with self.assertRaises(PermissionError):publish_quota(self.student,revision,limits,'Denied')
        quota_policy=publish_quota(self.owner,revision,limits,'Synthetic quota review')
        self.assertEqual(quota_config(),(3,7));self.assertEqual(quota_current()[0],quota_policy.pk)
        with self.assertRaises(ValueError):publish_quota(self.owner,revision,limits,'Stale quota edit')
        with self.assertRaises(ValueError):publish(self.owner,p,'Stale update',0)
        self.assertEqual(BusinessPolicyM09.objects.count(),1)
        with self.assertRaises(PermissionError):publish(self.student,p,'Denied',row.pk)
    def test_scheduled_revision(self):
        p=defaults();p['campus_share_bps']=1200
        row=publish(self.owner,p,'Future revision',0,timezone.now()+timedelta(days=1));self.assertIsNone(current()[0]);self.assertEqual(current(timezone.now()+timedelta(days=2))[0].pk,row.pk)
    def test_appointment_consent_and_lead(self):
        p=defaults();p['founding_university_ids']=[AcademicMembership.objects.get(user=self.student).unit.university_id];publish(self.owner,p,'Founding registry mapping',0)
        a=appoint(self.owner,self.student.pk,'lead','Synthetic non-paying invitation')
        with self.assertRaises(ValueError):appoint(self.owner,self.other.pk,'lead','Duplicate slot')
        with self.assertRaises(AmbassadorAppointmentM12.DoesNotExist):respond(self.other,a.pk,a.agreement_digest)
        with self.assertRaises(ValueError):respond(self.student,a.pk,'wrong')
        respond(self.student,a.pk,a.agreement_digest)
        lead=submit_lead(self.student,a.pk,'Synthetic lead','sponsorship','Synthetic proposal',100000)
        self.assertEqual(lead.rate_bps,1500);review_lead(self.owner,lead.pk,'reviewed','Reviewed, not signed')
        self.assertFalse(appointment_payload(self.student)['financial_activation']);self.assertEqual(appointment_payload(self.other)['commercial_leads'],[])
        self.assertFalse('planning_policy' in appointment_payload(self.other))
        end(self.owner,a.pk);self.assertEqual(AmbassadorAppointmentM12.objects.get(pk=a.pk).state,'ended')
        with self.assertRaises(AmbassadorAppointmentM12.DoesNotExist):submit_lead(self.student,a.pk,'Second','sponsorship','Denied',100)
