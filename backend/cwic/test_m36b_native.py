"""Staged native signed action CAS and cross-account acceptance."""
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from accounts.models import AcademicRecord
from accounts.academic_workspace_r141 import Conflict
from cwic.academic_actions_m36b import prepare,execute
from cwic.assistant_contract_r136 import Authority

@override_settings(CW_MANUAL_BACKUP_ONLY=False)
class M36BNative(TestCase):
 def setUp(self):
  self.a=get_user_model().objects.create_user(email='m36b-a@example.test',email_verified=True);self.b=get_user_model().objects.create_user(email='m36b-b@example.test',email_verified=True)
  at=timezone.now();stamp=at.isoformat()
  for u in (self.a,self.b):AcademicRecord.objects.create(user=u,kind='task',record_id='task1',payload=dict(id='task1',title='Mechanics',kind='assignment',due_at=stamp,created_at=stamp,updated_at=stamp,course_id='',course_name='',course_code='',done=False,completed_at='',is_deleted=False),modified_at=at,server_revision=1,sync_managed=True)
  self.auth=Authority(str(self.a.pk),str(self.a.browser_security_epoch),frozenset({'planner','study','guidance'}))
  for p in [patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.chat_service_r161.authority',side_effect=lambda u:Authority(str(u.pk),str(u.browser_security_epoch),self.auth.features)),patch('accounts.academic_workspace_r141.fresh_user',side_effect=lambda u,f:u),patch('accounts.remote_enforcement_m11_r36.fresh_content_state',return_value={'features':{'academics':True}}),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False)]:p.start();self.addCleanup(p.stop)
 def proposal(self):return prepare(self.a,dict(kind='task_complete',title='Mechanics'),self.auth,self.auth,'a'*64)['confirmation']
 def data(self,p):return dict(action='confirm_action',kind=p['kind'],token=p['token'],confirmed=True)
 def test_prepare_no_write_and_cross_session_denied(self):
  p=self.proposal();self.assertFalse(AcademicRecord.objects.get(user=self.a,record_id='task1').payload['done'])
  with self.assertRaises(PermissionError):execute(self.a,self.data(p),lambda:True,'b'*64)
  with self.assertRaises(PermissionError):execute(self.b,self.data(p),lambda:True,'a'*64)
 def test_confirm_and_replay(self):
  p=self.proposal();self.assertTrue(execute(self.a,self.data(p),lambda:True,'a'*64)['saved']);self.assertTrue(AcademicRecord.objects.get(user=self.a,record_id='task1').payload['done']);self.assertFalse(AcademicRecord.objects.get(user=self.b,record_id='task1').payload['done'])
  with self.assertRaises(Conflict):execute(self.a,self.data(p),lambda:True,'a'*64)
 def test_permission_loss_after_apply_rolls_back(self):
  p=self.proposal();checks=iter((True,True,False))
  with self.assertRaises(PermissionError):execute(self.a,self.data(p),lambda:next(checks),'a'*64)
  self.assertFalse(AcademicRecord.objects.get(user=self.a,record_id='task1').payload['done'])
  self.assertTrue(execute(self.a,self.data(p),lambda:True,'a'*64)['saved'])
 def test_financial_injection_never_reaches_workspace(self):
  from cwic.assistant_contract_r136 import ContractDenied
  p=self.proposal()
  for data in (dict(self.data(p),kind='payment'),dict(self.data(p),amount_kobo=30000),dict(self.data(p),confirmed=1)):
   with self.assertRaises(ContractDenied):execute(self.a,data,lambda:True,'a'*64)
  self.assertFalse(AcademicRecord.objects.get(user=self.a,record_id='task1').payload['done'])
