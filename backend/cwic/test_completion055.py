from datetime import timedelta
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from .models import (University,Department,AcademicUnit,AcademicMembership,Circle,CircleMembership,CircleObjective,Opportunity,OpportunityCriteria,OpportunityApplication,DomainEvent)
from .deadline_events055 import schedule_deadlines

class Completion055(TestCase):
    def setUp(self):
        U=get_user_model();now=timezone.now()
        self.a=U.objects.create_user(email='a-completion@example.test',email_verified=True,paid_until=now+timedelta(days=3))
        self.b=U.objects.create_user(email='b-completion@example.test',email_verified=True,paid_until=now+timedelta(days=3))
        self.out=U.objects.create_user(email='out-completion@example.test',email_verified=True,paid_until=now+timedelta(days=3))
        uni=University.objects.create(name='Example Uni',code='comp-uni');dep=Department.objects.create(name='Engineering',code='comp-dep');self.dep=dep
        unit=AcademicUnit.objects.create(university=uni,department=dep,faculty='Engineering')
        for user in (self.a,self.b):AcademicMembership.objects.create(user=user,unit=unit,level='300',verified=True)
        self.circle=Circle.objects.create(creator=self.a,title='Example',department=dep,university=uni)
        for user in (self.a,self.b):CircleMembership.objects.create(user=user,circle=self.circle)
        self.obj=CircleObjective.objects.create(circle=self.circle,title='Read chapter')
        self.client=APIClient();self.client.force_authenticate(self.a)
    def test_preferences_isolation(self):
        path='/api/v1/cwic/notifications/preferences/'
        data={'categories':['connect'],'remote_enabled':False,'quiet_start_utc':1260,'quiet_end_utc':300}
        self.assertEqual(self.client.put(path,data,format='json').status_code,200)
        self.assertEqual(self.client.get(path).data,data)
        self.assertEqual(self.client.put(path,data|{'quiet_end_utc':1260},format='json').status_code,400)
        self.client.force_authenticate(self.b);self.assertTrue(self.client.get(path).data['remote_enabled'])
    def test_personal_progress_is_private(self):
        base=f'/api/v1/cwic/circles/{self.circle.pk}/';data={'id':self.obj.pk,'completed':True}
        self.assertEqual(self.client.post(base+'personal-progress/',data,format='json').status_code,200)
        self.assertTrue(self.client.get(base+'objectives/').data['results'][0]['my_completed'])
        self.assertFalse(self.client.get(base+'objectives/').data['results'][0]['completed'])
        self.client.force_authenticate(self.b);self.assertFalse(self.client.get(base+'objectives/').data['results'][0]['my_completed'])
        self.client.force_authenticate(self.out);self.assertEqual(self.client.post(base+'personal-progress/',data,format='json').status_code,404)
    def test_match_and_deadline_events(self):
        now=timezone.now();opp=Opportunity.objects.create(title='Student award',source_url='https://example.test/award',evidence='Synthetic',deadline=now+timedelta(days=2),verified_at=now,published=True,category='scholarship')
        criteria=OpportunityCriteria.objects.create(opportunity=opp,levels=['300'],evidence_excerpt='Synthetic',verified_by=self.a);criteria.departments.add(self.dep)
        path=f'/api/v1/cwic/opportunities/{opp.pk}/match/'
        self.assertEqual(self.client.get(path).data['status'],'academic_match')
        self.client.force_authenticate(self.out);self.assertEqual(self.client.get(path).data['status'],'profile_unverified')
        OpportunityApplication.objects.create(user=self.a,opportunity=opp)
        self.assertEqual(schedule_deadlines()['shared_deadline_events'],1)
        self.assertEqual(schedule_deadlines()['shared_deadline_events'],0)
        self.assertEqual(DomainEvent.objects.filter(kind='opportunity.deadline.approaching').count(),1)
        opp.deadline+=timedelta(days=1);opp.save(update_fields=['deadline'])
        self.assertEqual(schedule_deadlines()['shared_deadline_events'],1)
        self.assertEqual(schedule_deadlines()['shared_deadline_events'],0)
        opp.published=False;opp.save();self.assertEqual(self.client.get(path).status_code,404)
    def test_account_export_is_owned(self):
        from accounts.models import StudentProfile
        StudentProfile.objects.create(user=self.a,preferred_name='My own')
        StudentProfile.objects.create(user=self.b,preferred_name='Other student')
        root='/api/v1/cwic/privacy/export/'
        data=self.client.get(root).data;self.assertEqual(data['account']['email'],self.a.email);self.assertNotIn('password',data['account'])
        rows=self.client.get(root+'?collection=profile').data['results'];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['preferred_name'],'My own')
        self.assertEqual(self.client.get(root+'?collection=trusted_sessions').status_code,400)

    def test_deleted_brain_export_does_not_reveal_payload(self):
        from accounts.models import AcademicRecord
        AcademicRecord.objects.create(user=self.a,kind='brain_state',record_id='deleted-test',payload={'private':'stale private evidence'},modified_at=timezone.now(),is_deleted=True)
        AcademicRecord.objects.create(user=self.b,kind='brain_state',record_id='other-test',payload={'private':'foreign evidence'},modified_at=timezone.now(),is_deleted=False)
        response=self.client.get('/api/v1/cwic/privacy/export/?collection=academic_brain_metadata')
        self.assertEqual(response.status_code,200)
        self.assertEqual(len(response.data['results']),1)
        row=response.data['results'][0]
        self.assertTrue(row['is_deleted']);self.assertTrue(row['payload']['deleted'])
        self.assertNotIn('private',row['payload'])
