from django.test import TransactionTestCase,override_settings
from django.utils import timezone
from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch
from accounts.models import StudentUser,SupportTicket
from accounts.support_chat_r180 import start,reply
from cwic.models import University,Department,AcademicUnit,AcademicMembership,PublishingGrant,Announcement,ClassMembershipR182
from cwic.class_invite_r182 import issue,preview,join,leave,revoke
from cwic.academic_scope052 import user_audience,recipient_ids

@override_settings(CWIC_CANDIDATE_ENABLED=True)
class NativeR182(TransactionTestCase):
 def setUp(self):
  self.a=StudentUser.objects.create_user(email='a182@example.test',password='NativeR182!',email_verified=True)
  self.b=StudentUser.objects.create_user(email='b182@example.test',password='NativeR182!',email_verified=True)
 def test_support_topic_replay_and_closed_case(self):
  key=str(uuid4());p=start(self.a,'subscription','Check my payment status',key)
  with self.assertRaises(ValueError):start(self.a,'billing','Check my payment status',key)
  SupportTicket.objects.filter(pk=p['id']).update(is_resolved=True)
  with self.assertRaises(ValueError):reply(self.a,p['id'],'Please check my case',str(uuid4()))
 def test_invite_scope_and_revocation(self):
  u=University.objects.create(code='r182test',name='Test institution');d=Department.objects.create(code='r182test',name='Test department');unit=AcademicUnit.objects.create(university=u,department=d,faculty='Test');end=timezone.now()+timedelta(days=1)
  AcademicMembership.objects.create(user=self.a,unit=unit,level='100',verified=True)
  g=PublishingGrant.objects.create(user=self.a,university=u,kind='class',unit=unit,level='100',expires_at=end)
  a=Announcement.objects.create(university=u,unit=unit,level='100',publisher=self.a,title='Test',body='Test notice',expires_at=end)
  from accounts.campaigns_r64 import append
  owner=StudentUser.objects.create_superuser(email='owner182@example.test',password='SyntheticOnly!182')
  append('representative_r176',f'{unit.pk}:100:{self.a.pk}',{'operation':'authorize','role':'principal','grant_id':g.pk},owner)
  with patch('accounts.remote_enforcement_m11_r36.permits_feature_content',return_value=True),patch('accounts.remote_m11_r12.current',return_value=(1,{'community_writes_enabled':True})):
   i=issue(self.a,g.pk);self.assertEqual(preview(self.b,i['token'])['level'],'100');self.assertFalse(user_audience(self.b).exists())
   review=preview(self.b,i['token'])['review']
   with self.assertRaises(ValueError):join(self.b,i['token'],False,review)
   with self.assertRaises(ValueError):join(self.b,i['token'],True)
   join(self.b,i['token'],True,review)
   with self.assertRaises(ValueError):join(self.b,i['token'],True,review)
   join(self.b,i['token'],True,preview(self.b,i['token'])['review']);self.assertEqual(ClassMembershipR182.objects.filter(user=self.b).count(),1)
   self.assertFalse(AcademicMembership.objects.filter(user=self.b).exists());self.assertFalse(PublishingGrant.objects.filter(user=self.b).exists());self.assertEqual(list(user_audience(self.b).values_list('pk',flat=True)),[a.pk]);self.assertIn(self.b.pk,list(recipient_ids(a)))
   leave(self.b);self.assertFalse(user_audience(self.b).exists())
   with self.assertRaises(ValueError):join(self.b,i['token'],True,review)
   join(self.b,i['token'],True,preview(self.b,i['token'])['review']);leave(self.b)
   revoke(self.a,i['id'])
   with self.assertRaises(PermissionError):join(self.b,i['token'],True)
 def test_browser_notice_import_rechecks_scope_revision_and_replay(self):
  from accounts.academic_workspace_r141 import notice_preview,preview as review_record,apply,Conflict
  u=University.objects.create(code='r191test',name='Test institution');d=Department.objects.create(code='r191test',name='Test department');unit=AcademicUnit.objects.create(university=u,department=d,faculty='Test');end=timezone.now()+timedelta(days=1)
  AcademicMembership.objects.create(user=self.a,unit=unit,level='100',verified=True)
  a=Announcement.objects.create(university=u,unit=unit,level='100',publisher=self.a,title='Assignment',body='Submit your work',expires_at=end)
  draft={'action':'create','id':'','revision':0,'digest':None,'fields':{'title':'Assignment','kind':'assignment','due_at':end.isoformat(),'course_id':'','done':False}}
  with patch('accounts.academic_workspace_r141.permits_feature_content',return_value=True),patch('cwic.access056.allowed',return_value=True),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('cwic.access056.decisions',return_value={'features':{'academics':True,'account':True},'paid_access':False}):
   with self.assertRaises(Conflict):notice_preview(self.b,a.pk)
   def prepare():return review_record(self.a,'task',draft,'session',source_notice=[a.pk,notice_preview(self.a,a.pk)['revision']])
   p=prepare();self.assertEqual(p['change']['id'],f'connect_task_{a.pk}')
   Announcement.objects.filter(pk=a.pk).update(body='Updated instructions')
   with self.assertRaises(Conflict):apply(self.a,'task',p['token'],'session')
   p=prepare();AcademicMembership.objects.filter(user=self.a).update(verified=False)
   with self.assertRaises(Conflict):apply(self.a,'task',p['token'],'session')
   AcademicMembership.objects.filter(user=self.a).update(verified=True);p=prepare()
   with self.assertRaises(PermissionError):apply(self.b,'task',p['token'],'session')
   saved=apply(self.a,'task',p['token'],'session');self.assertEqual(saved['id'],f'connect_task_{a.pk}')
   with self.assertRaises(Conflict):apply(self.a,'task',p['token'],'session')
   with self.assertRaises(Conflict):prepare()

 def test_career_gate_reloads_expired_account(self):
  from types import SimpleNamespace
  from campus_gigs.policy import premium_eligible
  from cwic.views import opportunity_access
  self.a.complimentary_lifetime=True;self.a.save(update_fields=['complimentary_lifetime'])
  self.assertTrue(premium_eligible(self.a));self.assertTrue(opportunity_access(SimpleNamespace(user=self.a)))
  from cwic.account_changes055g import change_account
  change_account(self.a.pk,{'complimentary_lifetime':False,'paid_until':timezone.now()-timedelta(seconds=1)})
  self.assertFalse(premium_eligible(self.a));self.assertFalse(opportunity_access(SimpleNamespace(user=self.a)))
