"""Disposable Django transaction/browser fixtures; no provider or code execution."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.urls import reverse
from . import test_group_d_r70_native as fixtures
from .models import StudentUser
from . import coding_r149 as code,group_d_r70 as d,campaigns_r64 as svc,championship_r101 as timed,integrity_r151 as integrity
from .assessment_guard_r147 import active

@override_settings(DEBUG=True,CW_TRUST_ENABLED=False)
class CodingNative(TestCase):
    evidence=fixtures.GroupD70Native.evidence
    competition=fixtures.GroupD70Native.competition
    def setUp(self):
        fixtures.GroupD70Native.setUp(self)
        for target in ('accounts.group_d_r70.enabled','accounts.campaigns_r64.delivery_ready','accounts.academic_workspace_r141.permits_feature_content','accounts.student_web_r133.UserRateThrottle.allow_request'):
            p=patch(target,return_value=True);p.start();self.addCleanup(p.stop)
        p=patch('accounts.group_d_r70.funding',return_value=10000);p.start();self.addCleanup(p.stop)
        self.cid,self.start_at,self.end=self.competition();previous=d.configured(self.cid)
        d.configure(self.owner,self.cid,previous.pk,kind='digital_skills',mode='individual',maximum=10,minimum=1,limit=5,criteria='Coding fixture',cash=100,noncash='Book',rules_digest=self.evidence('coding rules'),attested=True)
        self.j1,self.j2,self.arbiter,self.unassigned=[StudentUser.objects.create_user(email=f'coding-r149-{i}@example.invalid',email_verified=True,is_staff=True) for i in range(4)]
        integrity.configure(self.owner,self.cid,review_digest=self.evidence("Reviewed coding integrity policy"))
        code.configure(self.owner,self.cid,0,self.evidence('frozen coding plan'),prompt='Write a function',language='python',rubric=[{'label':'Correctness','points':7}],outputs=[{'prompt':'What is 1+1?','answer':'2','points':3}],duration=60,appeal_hours=24,judges=[str(self.j1.pk),str(self.j2.pk)],arbiter=str(self.arbiter.pk))
        ack=integrity.enrollment(self.cid)['digest']
        with self.assertRaises(ValueError):d.join(self.student,self.cid)
        d.join(self.student,self.cid,integrity_ack=ack);d.join(self.other,self.cid,integrity_ack=ack)
    def submit_fixture(self):
        with patch('django.utils.timezone.now',return_value=self.start_at+timedelta(minutes=1)):
            a=code.start(self.student,self.cid,"a"*64);self.assertEqual(a,code.start(self.student,self.cid,"a"*64));self.assertNotIn('answer',a['outputs'][0]);self.assertTrue(active(self.student))
            with self.assertRaises(PermissionError):code.start(self.student,self.cid,'b'*64)
            with self.assertRaises(ValueError):d.submit(self.student,self.cid,'Alternate proof')
            with self.assertRaises(ValueError):timed.start(self.student,self.cid)
            self.assertTrue(code.submit(self.student,self.cid,a['attempt'],'print(2)',['2'],'a'*64)['submitted'])
        return a,code.one('coding_submission',self.cid,self.student.pk)
    def test_timed_replay_and_foreign_submission(self):
        a,s=self.submit_fixture()
        with patch('django.utils.timezone.now',return_value=self.start_at+timedelta(minutes=2)):
            self.assertTrue(code.submit(self.student,self.cid,a['attempt'],'print(2)',['2'],'a'*64)['submitted'])
            with self.assertRaises(ValueError):code.submit(self.student,self.cid,a['attempt'],'print(3)',['2'],'a'*64)
            with self.assertRaises(ValueError):code.submit(self.other,self.cid,a['attempt'],'print(2)',['2'],'a'*64)
            self.assertEqual(d.events('coding_submission',self.cid).count(),1)
    def test_independent_dispute_appeal_and_final_gate(self):
        _,s=self.submit_fixture();digest=s.payload['digest'];review_time=self.end+timedelta(days=2)
        with patch('django.utils.timezone.now',return_value=review_time):
            with self.assertRaises(PermissionError):code.review(self.owner,self.cid,s.pk,digest,[7],'owner bypass',self.evidence('owner bypass'))
            with self.assertRaises(PermissionError):code.review(self.unassigned,self.cid,s.pk,digest,[7],'unassigned',self.evidence('unassigned'))
            code.review(self.j1,self.cid,s.pk,digest,[7],'first',self.evidence('first judge'))
            with self.assertRaises(ValueError):code.review(self.j1,self.cid,s.pk,digest,[7],'duplicate',self.evidence('duplicate judge'))
            code.review(self.j2,self.cid,s.pk,digest,[5],'second',self.evidence('second judge'))
            self.assertEqual(code.points(self.cid),{})
            with self.assertRaises(ValueError):code.points(self.cid,final=True)
            code.review(self.arbiter,self.cid,s.pk,digest,[6],'dispute resolution',self.evidence('arbiter'))
            self.assertEqual(code.points(self.cid),{str(self.student.pk):9})
            self.assertTrue(code.status(self.cid,str(self.student.pk))['can_appeal'])
            a=code.appeal(self.student,self.cid,'Review correctness')
            with self.assertRaises(ValueError):code.points(self.cid,final=True)
            code.resolve_appeal(self.owner,self.cid,a.payload['identity'],'Independent appeal',self.evidence('appeal evidence'),[7])
        with patch('django.utils.timezone.now',return_value=review_time+timedelta(hours=24)):
            self.assertEqual(code.points(self.cid,final=True),{str(self.student.pk):10})
    def test_browser_account_binding_and_review_authority(self):
        self.client.force_login(self.student);url=reverse('cw_student_coding_r149',args=[self.cid]);judge=reverse('cw_coding_judging_r149',args=[self.cid])
        with patch('django.utils.timezone.now',return_value=self.start_at+timedelta(minutes=1)):
            response=self.client.get(url,secure=True);self.assertEqual(response.status_code,200);marker=response.context['form_marker'];self.assertEqual(d.events('coding_attempt',self.cid).count(),0)
            payload={'account_marker':marker,'action':'start','confirm':'yes'};r=self.client.post(url,payload,secure=True);self.assertEqual(r.status_code,200);self.assertNotContains(r,'review_digest')
            self.client.force_login(self.other);self.assertEqual(self.client.post(url,payload,secure=True).status_code,403)
        self.client.force_login(self.unassigned)
        with patch('accounts.coding_web_r149.fresh',return_value=True),patch('django.utils.timezone.now',return_value=self.end+timedelta(minutes=1)):
            self.assertEqual(self.client.get(judge,secure=True).status_code,403)
