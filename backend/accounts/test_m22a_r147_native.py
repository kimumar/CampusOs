"""Disposable Django fixtures; no live provider, production or model calls."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from django.urls import reverse
from cwic.models import University,Department,AcademicUnit,AcademicCourse,AcademicMembership,CourseEnrollment,DomainEvent
from .models import StudentUser,InstitutionalQuestionM02,AcademicUsageM24
from . import question_catalogue_m02 as bank,campaigns_r64 as svc
from .assessment_guard_r147 import active

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False,DEBUG=True)
class M22ANative(TestCase):
    def setUp(self):
        self.u=StudentUser.objects.create_user(email='m22a@example.invalid',email_verified=True)
        self.other=StudentUser.objects.create_user(email='m22a-other@example.invalid',email_verified=True)
        university=University.objects.create(code='m22a-u',name='Fixture University')
        dept=Department.objects.create(code='m22a-d',name='Fixture department')
        unit=AcademicUnit.objects.create(university=university,department=dept,faculty='Fixture')
        self.course=AcademicCourse.objects.create(unit=unit,code='M22A101',title='Fixture course',session='2026')
        m=AcademicMembership.objects.create(user=self.u,unit=unit,level='100',verified=True)
        self.enrollment=CourseEnrollment.objects.create(member=m,course=self.course,active=True)
        self.q=InstitutionalQuestionM02.objects.create(course=self.course,topic='Fixture',question='Fixture question?',options=['A','B','C','D'],correct_index=1,explanation='Fixture explanation',source='Fixture',permission_evidence_sha256='a'*64,permission_note='Fixture',state='published',created_by=self.other)
        p=patch('accounts.student_web_r133.UserRateThrottle.allow_request',return_value=True);p.start();self.addCleanup(p.stop)
        for target in ('accounts.question_catalogue_m02.pending_required','accounts.remote_enforcement_m11_r36.pending_required'):
            p=patch(target,return_value=False);p.start();self.addCleanup(p.stop)

    def test_practice_shared_quota_stale_and_revocation(self):
        payload,rows=bank.page(self.u,limit=3,mode='sample');self.assertEqual(len(rows),1)
        self.assertNotIn('correct_index',payload['questions'][0]);w=bank.fingerprint(rows)
        answer={str(self.q.pk):1}
        first=bank.score_shared(self.u,[self.q.pk],answer,witness=w);self.assertEqual(first['correct'],1)
        again=bank.score_shared(self.u,[self.q.pk],answer);self.assertEqual(first['quota'],again['quota'])
        self.assertEqual(AcademicUsageM24.objects.filter(user=self.u,feature='past_questions').count(),1)
        self.q.explanation='Changed';self.q.save(update_fields=['explanation'])
        with self.assertRaises(ValueError):bank.score_shared(self.u,[self.q.pk],answer,witness=w)
        self.q.state='revoked';self.q.save(update_fields=['state'])
        with self.assertRaises(ValueError):bank.score_shared(self.u,[self.q.pk],answer)
        self.assertEqual(bank.page(self.other)[0]['questions'],[])

    def test_active_assessment_isolated(self):
        now=timezone.now()
        svc.append('timed_attempt','fixture',{'campaign':'fixture','entrant':str(self.u.pk),'started_at':now.isoformat(),'deadline':(now+timedelta(minutes=1)).isoformat()},self.u)
        self.assertTrue(active(self.u));self.assertFalse(active(self.other))
        with self.assertRaises(PermissionError):bank.page(self.u)
        with self.assertRaises(PermissionError):bank.score_shared(self.u,[self.q.pk],{})
        self.assertFalse(active(self.u,now+timedelta(minutes=1)))

    def test_browser_session_and_signed_selection(self):
        self.client.force_login(self.u)
        url=reverse('cw_student_practice_r147')
        r=self.client.get(url,secure=True);self.assertEqual(r.status_code,200)
        self.assertNotContains(r,'Fixture explanation');token=r.context['token'];marker=r.context['form_marker']
        p={'action':'score','confirm':'yes','token':token,'account_marker':marker,'answer_'+str(self.q.pk):'1'}
        self.assertEqual(self.client.post(url,p,secure=True).status_code,200)
        self.assertEqual(self.client.post(url,{**p,'token':token+'x'},secure=True).status_code,400)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url,p,secure=True).status_code,403)


from . import test_group_d_r70_native as fixtures
from . import championship_r101 as timed,group_d_r70 as d,integrity_r151 as integrity

@override_settings(DEBUG=True,CW_TRUST_ENABLED=False)
class M22ATimedBrowserNative(TestCase):
    evidence=fixtures.GroupD70Native.evidence
    competition=fixtures.GroupD70Native.competition
    def setUp(self):
        fixtures.GroupD70Native.setUp(self)
        for target in ('accounts.group_d_r70.enabled','accounts.campaigns_r64.delivery_ready','accounts.academic_workspace_r141.permits_feature_content','accounts.student_web_r133.UserRateThrottle.allow_request'):
            p=patch(target,return_value=True);p.start();self.addCleanup(p.stop)
        p=patch('accounts.group_d_r70.funding',return_value=10000);p.start();self.addCleanup(p.stop)
        self.cid,self.start,self.end=self.competition()
        questions=[{'id':'a','prompt':'First fixture','options':['A','B','C','D'],'correct':1,'points':5},{'id':'b','prompt':'Second fixture','options':['1','2','3','4'],'correct':2,'points':5}]
        integrity.configure(self.owner,self.cid,review_digest=self.evidence('Reviewed integrity policy'))
        alternate=[{'id':'c','prompt':'Alternative first fixture','options':['E','F','G','H'],'correct':1,'points':5},{'id':'d','prompt':'Alternative second fixture','options':['5','6','7','8'],'correct':2,'points':5}]
        timed.configure(self.owner,self.cid,0,questions,900,24,0,self.evidence('Reviewed timed fixture'),alternatives=[alternate],variant_review_digest=self.evidence('Reviewed equivalent form'))
        ack=integrity.enrollment(self.cid)['digest']
        with self.assertRaises(ValueError):d.join(self.student,self.cid)
        with self.assertRaises(ValueError):d.join(self.student,self.cid,integrity_ack='0'*64)
        d.join(self.student,self.cid,integrity_ack=ack);d.join(self.other,self.cid,integrity_ack=ack)

    def test_browser_resume_opaque_transport_and_deadline(self):
        self.client.force_login(self.student)
        url=reverse('cw_student_timed_r147',args=[self.cid]);start=self.start+timedelta(minutes=1)
        with patch('accounts.group_d_r70.timezone.now',return_value=start):
            page=self.client.get(url,secure=True);self.assertEqual(page.status_code,200);marker=page.context['form_marker']
            self.assertEqual(d.events('timed_attempt',self.cid).count(),0)
            payload={'account_marker':marker,'action':'start','confirm':'yes'}
            r=self.client.post(url,payload,secure=True);self.assertEqual(r.status_code,200);a=r.context['assessment']
            b=self.client.post(url,payload,secure=True).context['assessment'];self.assertEqual(a,b)
            self.assertEqual(d.events('timed_attempt',self.cid).count(),1)
            self.assertTrue(a['protected']);self.assertEqual(a['total'],2)
            expected={'First fixture':'B','Second fixture':'3','Alternative first fixture':'F','Alternative second fixture':'7'}
            for i in range(2):
                self.assertEqual(a['index'],i);self.assertEqual(len(a['questions']),1)
                q=a['questions'][0];self.assertNotIn('correct',q)
                correct=next(o['id'] for o in q['options'] if o['text']==expected[q['prompt']])
                data={'account_marker':marker,'action':'submit','confirm':'yes','attempt':a['attempt'],'question':q['id'],'answer_'+q['id']:str(correct)}
                result=self.client.post(url,data,secure=True);self.assertEqual(result.status_code,200)
                self.assertEqual(result.context['submitted'],i==1);self.assertNotContains(result,'Correct answer')
                again=self.client.post(url,data,secure=True);self.assertEqual(again.status_code,200)
                wrong=next(o['id'] for o in q['options'] if o['id']!=correct)
                self.assertEqual(self.client.post(url,{**data,'answer_'+q['id']:str(wrong)},secure=True).status_code,400)
                if i==0:
                    a=result.context['assessment'];self.assertEqual(a,again.context['assessment'])
            self.assertEqual(d.events('timed_result',self.cid).count(),1)
            self.assertEqual(timed.points(self.cid)[str(self.student.pk)],10)
            other=timed.start(self.other,self.cid,'b'*64)
            with self.assertRaises(PermissionError):timed.start(self.other,self.cid,'c'*64)
            with self.assertRaises(ValueError):timed.submit(self.student,self.cid,other['attempt'],{},'b'*64)
        with patch('accounts.group_d_r70.timezone.now',return_value=start+timedelta(seconds=900)):
            q=other['questions'][0]
            with self.assertRaises(ValueError):timed.submit(self.other,self.cid,other['attempt'],{q['id']:q['options'][0]['id']},'b'*64)
