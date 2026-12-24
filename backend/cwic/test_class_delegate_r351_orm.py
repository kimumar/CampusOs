from datetime import timedelta
from unittest.mock import patch
from django.test import TransactionTestCase,override_settings
from django.utils import timezone
from accounts.models import StudentUser
from accounts import campaigns_r64
from cwic.models import University,Department,AcademicUnit,AcademicMembership,PublishingGrant,ClassDelegateR351,FeatureSwitch
from cwic.class_delegate_r351 import appoint,respond,manage,state
from cwic.rep_authority_r178 import authorized_ids
from cwic.class_invite_r182 import issue,current

@override_settings(CWIC_CANDIDATE_ENABLED=True)
class ClassDelegateRuntime(TransactionTestCase):
    def setUp(self):
        self.users=[StudentUser.objects.create_user(email=f'cls{i}@example.test',email_verified=True,password='Synthetic-pass-351!') for i in range(5)]
        self.owner=StudentUser.objects.create_superuser(email='own351@example.test',password='Synthetic-pass-351!')
        self.unit=AcademicUnit.objects.create(university=University.objects.create(name='U351 test',code='u351'),department=Department.objects.create(name='D351 test',code='d351'),faculty='Test')
        self.members=[AcademicMembership.objects.create(user=u,unit=self.unit,verified=True,level='100' if i<4 else '200') for i,u in enumerate(self.users)]
        self.p=PublishingGrant.objects.create(user=self.users[0],kind='class',unit=self.unit,university=self.unit.university,level='100',expires_at=timezone.now()+timedelta(days=10))
        campaigns_r64.append('representative_r176',f'{self.unit.pk}:100:{self.users[0].pk}',{'operation':'authorize','role':'principal','grant_id':self.p.pk},self.owner)
        self.policy=patch('accounts.remote_enforcement_m11_r36.permits_feature_content',return_value=True);self.policy.start();self.addCleanup(self.policy.stop)
        self.remote=patch('accounts.remote_m11_r12.current',return_value=(1,{'community_writes_enabled':True}));self.remote.start();self.addCleanup(self.remote.stop)
    def invitation(self,i,permissions=('announcements',)):
        return appoint(self.users[0],self.users[i].email,list(permissions))['id']
    def test_cap_and_acceptance(self):
        one=self.invitation(1);two=self.invitation(2,('invitations',))
        self.assertEqual(authorized_ids(self.unit.pk,'100'),[self.p.pk])
        self.assertEqual(state(self.users[1])['invitations'][0]['id'],one)
        self.assertFalse(state(self.users[3])['invitations'])
        with self.assertRaises(ValueError):self.invitation(3)
        with self.assertRaises(PermissionError):respond(self.users[3],one,True,['announcements'])
        with self.assertRaises(ValueError):respond(self.users[1],one,True,['invitations'])
        respond(self.users[1],one,True,['announcements'])
        gid=ClassDelegateR351.objects.get(pk=one).grant_id
        self.assertIn(gid,authorized_ids(self.unit.pk,'100','announcements'))
        self.assertNotIn(gid,authorized_ids(self.unit.pk,'100','invitations'))
        with self.assertRaises(PermissionError):issue(self.users[1],gid)
        with self.assertRaises(PermissionError):appoint(self.users[1],self.users[3].email,['announcements'])
        with self.assertRaises(ValueError):respond(self.users[1],one,True,['announcements'])
        manage(self.users[0],one,['invitations'])
        self.assertNotIn(gid,authorized_ids(self.unit.pk,'100','announcements'))
        self.assertIn(gid,authorized_ids(self.unit.pk,'100','invitations'))
        self.assertEqual(issue(self.users[1],gid)['level'],'100')
        respond(self.users[2],two,False,['invitations'])
        self.invitation(3)
        manage(self.users[0],one)
        self.assertNotIn(gid,authorized_ids(self.unit.pk,'100'))
    def test_same_scope_and_revocation(self):
        with self.assertRaises(PermissionError):self.invitation(4)
        one=self.invitation(1)
        self.members[1].level='200';self.members[1].save()
        self.members[1].level='100';self.members[1].save()
        with self.assertRaises(PermissionError):respond(self.users[1],one,True,['announcements'])
        one=self.invitation(1);respond(self.users[1],one,True,['announcements'])
        self.p.active=False; self.p.save(update_fields=['active'])
        self.assertEqual(authorized_ids(self.unit.pk,'100'),[])
    def test_owner_review_respects_pending_slots(self):
        from accounts.owner_registry_r176 import configure_rep
        self.invitation(1);self.invitation(2)
        args={'user_id':str(self.users[3].pk),'unit_id':self.unit.pk,'level':'100','operation':'authorize','role':'delegate','expires_at':(timezone.now()+timedelta(days=2)).isoformat()}
        with self.assertRaises(ValueError):configure_rep(self.owner,args,'synthetic review')
