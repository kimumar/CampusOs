"""Disposable native transaction checks; no external payments or worker dispatch."""
from datetime import timedelta
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import StudentUser,SupportTicket
from accounts.executive_actions_r176 import preview,execute
from accounts.owner_review_r178 import ticket_context
from cwic.models import University,Department,AcademicUnit,AcademicMembership,PublishingGrant,DomainEvent
from cwic.rep_authority_r178 import authorized_ids
from accounts import campaigns_r64 as svc

class R178Native(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner178@example.test',password='NativeTestPass178!')
        self.student=StudentUser.objects.create_user(email='student178@example.test',password='NativeTestPass178!',email_verified=True)
    def commit(self,action,args):
        p=preview(self.owner,'session',action,args,'Reviewed native test')
        return execute(self.owner,'session',p['token'],confirmed=True,fresh_mfa=lambda:True)
    def test_campaign_package_stale_and_replay(self):
        a={'id':'a'*32,'title':'Test listing','kind':'event','placement':'events','amount_kobo':700000,'days':5,'frequency':1,'enabled':False}
        p=preview(self.owner,'session','campaign_package',a,'Review first');self.commit('campaign_package',a)
        with self.assertRaises(ValueError):execute(self.owner,'session',p['token'],confirmed=True,fresh_mfa=lambda:True)
        self.assertFalse(svc.latest('package',a['id']).payload['enabled'])
    def test_staff_api_is_dormant(self):
        a={'user_id':str(self.student.pk),'bundles':['career'],'capabilities':[],'institution_ids':[],'expires_at':(timezone.now()+timedelta(days=7)).isoformat(),'operation':'invite'}
        self.commit('staff',a);c=APIClient();c.force_authenticate(self.student)
        r=c.get('/api/v1/auth/staff-invitation/');self.assertEqual(r.status_code,200);rev=r.data['invitation']['revision']
        self.assertEqual(c.post('/api/v1/auth/staff-invitation/',{'revision':rev,'accept':True},format='json').status_code,200)
        self.student.refresh_from_db();self.assertFalse(self.student.is_staff);self.assertFalse(self.student.is_superuser)
        self.assertEqual(c.post('/api/v1/auth/staff-invitation/',{'revision':rev,'accept':True},format='json').status_code,409)
    def test_legacy_grants_need_review(self):
        u=University.objects.create(name='Synthetic Institution 178',code='s178');d=Department.objects.create(name='Synthetic Department',code='d178');unit=AcademicUnit.objects.create(university=u,department=d,faculty='Science')
        AcademicMembership.objects.create(user=self.student,unit=unit,level='100',verified=True)
        g=PublishingGrant.objects.create(user=self.student,university=u,unit=unit,level='100',kind='class',active=True,expires_at=timezone.now()+timedelta(days=3))
        self.assertEqual(authorized_ids(unit.pk,'100'),[])
        a={'user_id':str(self.student.pk),'unit_id':unit.pk,'level':'100','operation':'authorize','role':'principal','expires_at':(timezone.now()+timedelta(days=3)).isoformat()}
        self.commit('representative',a);self.assertEqual(len(authorized_ids(unit.pk,'100')),1);g.refresh_from_db();self.assertFalse(g.active)
        self.commit('representative',{**a,'operation':'revoke'});self.assertEqual(authorized_ids(unit.pk,'100'),[])
