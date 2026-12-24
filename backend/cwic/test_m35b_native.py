"""Native database acceptance: actual shared quotas, no model or network."""
import uuid
from datetime import timedelta
from unittest.mock import patch
from django.test import TransactionTestCase
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from cwic.ai_quota_m25b import reserve_core, reserve_generation_locked, issue_reuse_receipt, reuse_core, core_status, generation_status, QuotaReplay

class M35BReuseNative(TransactionTestCase):
    def setUp(self):
        self.u=get_user_model().objects.create_user('m35b@example.test',password='x',email_verified=True)
        self.data={'excerpt':'','question':'Give 1 arithmetic practice question','mode':'practice','consent':True}
        self.policy={'model':'fixture','release_commit':'fixture'}
        self.result={'answer':'1. calculate 2*3\nChecked computation: 6','practice_question':'calculate 2*3','practice_items':[{'kind':'calculation','question':'calculate 2*3','answer':'6','options':[]}],'evidence':'','source_sha256':None,'source_kind':'general_knowledge','generated':True,'verified':False}
        self.now=timezone.now(); self.original=str(uuid.uuid4())
        for target,value in [('cwic.access056.decisions',{'paid_access':True,'state':'paid','features':{'academics':True}}),('cwic.generation_entitlement_r99.eligible',True),('cwic.ai_quota_m25b.timezone.now',self.now)]:
            p=patch(target,return_value=value);p.start();self.addCleanup(p.stop)
        reserve_core(self.u,request_id=self.original,now=self.now,payload=self.data)
        with transaction.atomic():
            locked=get_user_model().objects.select_for_update().get(pk=self.u.pk)
            reserve_generation_locked(locked,'paid_academic',self.original,self.now,self.data)
        self.token=issue_reuse_receipt(self.u.pk,'paid_academic',self.original,self.data,origin='chat',policy=self.policy,result=self.result,check=lambda:None)
        self.assertIsNotNone(self.token)
    def reuse(self,key,token=None,account=None,data=None,check=lambda:None):
        return reuse_core(account or self.u.pk,'paid_academic',key,data or self.data,origin='chat',policy=self.policy,token=token or self.token,check=check)
    def test_reuse_core_only_and_same_id_replay(self):
        self.assertEqual(core_status(self.u,self.now)['used'],1)
        self.assertEqual(self.reuse(self.original),self.token)
        key=str(uuid.uuid4());renewed=self.reuse(key)
        self.assertEqual(core_status(self.u,self.now)['used'],2)
        self.assertEqual(self.reuse(key,renewed),renewed)
        with self.assertRaises(QuotaReplay):self.reuse(key)
        self.assertEqual(core_status(self.u,self.now)['used'],2)
        self.assertEqual(generation_status(self.u,self.now)['daily_used'],1)
        self.assertEqual(generation_status(self.u,self.now)['monthly_used'],1)
    def test_scope_expiry_and_rollback(self):
        other=get_user_model().objects.create_user('m35b-other@example.test',password='x',email_verified=True)
        for kw in ({'account':other.pk},{'data':{**self.data,'question':'Give 2 arithmetic practice questions'}},{'token':self.token[:-1]+('0' if self.token[-1]!='0' else '1')}):
            with self.assertRaises(QuotaReplay):self.reuse(str(uuid.uuid4()),**kw)
        calls=[]
        def revoke():
            calls.append(1)
            if len(calls)>1:raise PermissionError('Changed')
        with self.assertRaises(PermissionError):self.reuse(str(uuid.uuid4()),check=revoke)
        self.assertEqual(core_status(self.u,self.now)['used'],1)
        with patch('cwic.ai_quota_m25b.timezone.now',return_value=self.now+timedelta(seconds=301)),self.assertRaises(QuotaReplay):self.reuse(str(uuid.uuid4()))
        self.assertEqual(generation_status(self.u,self.now)['daily_used'],1)

    def test_confirmed_private_deletion_invalidates_prior_receipt(self):
        from accounts.models import AcademicRecord
        from cwic.ai_quota_m25b import private_deletion_revision
        self.assertEqual(private_deletion_revision(self.u.pk),0)
        AcademicRecord.objects.create(user=self.u,kind='brain_state',record_id='private_deletion_r273',payload={'record_digests':['a'*64]},modified_at=self.now,server_revision=1,sync_managed=True)
        self.assertEqual(private_deletion_revision(self.u.pk),1)
        with self.assertRaises(QuotaReplay):self.reuse(str(uuid.uuid4()))
        self.assertEqual(core_status(self.u,self.now)['used'],1)
