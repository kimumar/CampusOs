"""Disposable DB fixtures. Do not treat these unexecuted native tests as acceptance."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from . import test_group_d_r70_native as fixtures
from .models import StudentUser
from . import group_d_r70 as d,campaigns_r64 as svc,integrity_r151 as integrity,finalist_r153 as f

@override_settings(CW_TRUST_ENABLED=False)
class FinalistNative(TestCase):
    evidence=fixtures.GroupD70Native.evidence
    competition=fixtures.GroupD70Native.competition
    def setUp(self):
        fixtures.GroupD70Native.setUp(self)
        for target in ('accounts.group_d_r70.enabled','accounts.campaigns_r64.delivery_ready','accounts.academic_workspace_r141.permits_feature_content'):
            p=patch(target,return_value=True);p.start();self.addCleanup(p.stop)
        p=patch('accounts.group_d_r70.funding',return_value=10000);p.start();self.addCleanup(p.stop)
        self.cid,self.start_at,self.end=self.competition()
        policy=integrity.configure(self.owner,self.cid,review_digest=self.evidence('integrity policy'))
        d.join(self.student,self.cid,integrity_ack=policy.payload['digest'])
        self.reviewer=StudentUser.objects.create_user(email='finalist-r153-review@example.invalid',email_verified=True,is_staff=True)
        self.appealer=StudentUser.objects.create_user(email='finalist-r153-appeal@example.invalid',email_verified=True,is_staff=True)
        with patch('django.utils.timezone.now',return_value=self.start_at+timedelta(minutes=2)):
            e=d.submit(self.student,self.cid,'Original activity evidence')
            d.review(self.owner,self.cid,e.pk,0,8,'Verified',self.evidence('preliminary review'),True)
            c=d.campaign(self.cid);svc.append('campaign',self.cid,{**c.payload,'state':'closed'},self.owner)
    def test_supervised_workflow_and_verified_final(self):
        with patch('django.utils.timezone.now',return_value=self.end+timedelta(minutes=2)):
            entrant=str(self.student.pk);reviewer=str(self.reviewer.pk);appealer=str(self.appealer.pk)
            tasks={'evidence':'Demonstrate a fresh activity','reasoning':'Explain your method'}
            with self.assertRaises(ValueError):f.assign(self.owner,self.cid,entrant,reviewer,reviewer,tasks,self.evidence('same reviewer'))
            e=f.assign(self.owner,self.cid,entrant,reviewer,appealer,tasks,self.evidence('fresh task review'));case=e.payload['identity']
            with self.assertRaises(PermissionError):f.start(self.appealer,self.cid,case,e.pk)
            s=f.start(self.reviewer,self.cid,case,e.pk)
            with self.assertRaises(PermissionError):f.acknowledge(self.other,self.cid,case,'a'*64)
            ack=f.acknowledge(self.student,self.cid,case,'a'*64)
            self.assertEqual(f.acknowledge(self.student,self.cid,case,'a'*64).pk,ack.pk)
            with self.assertRaises(PermissionError):f.acknowledge(self.student,self.cid,case,'b'*64)
            with self.assertRaises(ValueError):f.decide(self.reviewer,self.cid,case,s.pk,{'evidence':True,'reasoning':True},'Passed',self.evidence('without release'),True)
            f.release(self.reviewer,self.cid,case,ack.pk)
            v=f.decide(self.reviewer,self.cid,case,s.pk,{'evidence':True,'reasoning':True},'Passed',self.evidence('supervision'),True)
            self.assertEqual(v.payload['outcome'],'passed');self.assertNotIn('challenge',f.status(self.cid,entrant))
            appeal=f.appeal(self.student,self.cid,case,'Review feedback')
            with self.assertRaises(PermissionError):f.resolve(self.reviewer,self.cid,case,appeal.pk,'Conflict',self.evidence('conflict'),'uphold')
            f.resolve(self.appealer,self.cid,case,appeal.pk,'Independent review',self.evidence('appeal review'),'uphold')
            with self.assertRaises(ValueError):d.finalize(self.owner,self.cid)
        with patch('django.utils.timezone.now',return_value=self.end+timedelta(hours=49)):
            final=d.finalize(self.owner,self.cid)
            self.assertIn(str(self.student.pk),final.payload['integrity_verification'])
            self.assertEqual(d.checked_final(self.cid).pk,final.pk)
            d.hold_final(self.owner,self.cid,final.pk,'Independent correction required',self.evidence('hold evidence'))
            with self.assertRaises(ValueError):d.checked_final(self.cid)
