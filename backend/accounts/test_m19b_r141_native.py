"""Native ORM/session acceptance for M19B; run with the existing Django suite."""
import json,uuid
from types import SimpleNamespace
from unittest.mock import patch
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from .models import StudentUser, AcademicRecord, AcademicUsageM24
from .academic_workspace_r141 import preview, apply, list_records, grade_projection, Conflict
from .academic_sync_r98 import metadata_sync_service
from .academic_quota_m24 import QuotaExceeded
from cwic.assistant_contract_r136 import Authority, ContractDenied, deterministic
from cwic.academic_assistant_r141 import execute_confirmed

@override_settings(DEBUG=True,CW_MANUAL_BACKUP_ONLY=False)
class AcademicWorkspaceR141(TestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user('r141-a@example.test',email_verified=True)
        self.b=StudentUser.objects.create_user('r141-b@example.test',email_verified=True)
        for path,result in [('accounts.academic_workspace_r141.permits_feature_content',True),('cwic.access056.allowed',True),('accounts.student_web_r133.UserRateThrottle.allow_request',True),('accounts.remote_enforcement_m11_r36.pending_required',False)]:
            p=patch(path,return_value=result);p.start();self.addCleanup(p.stop)
        self.state=patch('cwic.access056.decisions',return_value={'features':{'academics':True,'account':True},'paid_access':False});self.state.start();self.addCleanup(self.state.stop)
    def new(self,kind,fields,user=None,scope='s'):
        return preview(user or self.a,kind,{'action':'create','id':'','revision':0,'digest':None,'fields':fields},scope)
    def course(self,code='M1',user=None):
        user=user or self.a; p=self.new('course',{'code':code,'title':'Mechanics','units':3},user);return apply(user,'course',p['token'],'s')
    def change(self,row,fields,action='edit',user=None):
        return preview(user or self.a,row['kind'],{'action':action,'id':row['id'],'revision':row['revision'],'digest':row['digest'],'fields':fields},'s')
    def test_browser_crud_and_replay(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.a);url=reverse('cw_student_academic_r141',kwargs={'kind':'course'})
        self.assertEqual(c.get(url,secure=True).status_code,200);csrf=c.cookies['csrftoken'].value
        marker=salted_hmac('cw.student.web.form.r133',f'{c.session.session_key}:{self.a.pk}',algorithm='sha256').hexdigest()
        data={'phase':'preview','action':'create','record_id':'','revision':'0','digest':'','code':'M1','title':'Mechanics','units':'3','account_marker':marker}
        self.assertEqual(c.post(url,data,secure=True,HTTP_ORIGIN='https://testserver').status_code,403)
        response=c.post(url,data,secure=True,HTTP_ORIGIN='https://testserver',HTTP_X_CSRFTOKEN=csrf);self.assertEqual(response.status_code,200);self.assertContains(response,'Confirm change');self.assertEqual(AcademicRecord.objects.filter(user=self.a).count(),0)
        token=response.context['reviewed']['token'];submit={'phase':'apply','account_marker':marker,'token':token}
        self.assertEqual(c.post(url,submit,secure=True,HTTP_ORIGIN='https://testserver',HTTP_X_CSRFTOKEN=csrf).status_code,302)
        self.assertEqual(c.post(url,submit,secure=True,HTTP_ORIGIN='https://testserver',HTTP_X_CSRFTOKEN=csrf).status_code,409)
        self.assertEqual(AcademicRecord.objects.filter(user=self.a).count(),1)
        c.force_login(self.b);self.assertNotContains(c.get(url,secure=True),'Mechanics')
    def test_cross_account_revision_and_tombstone(self):
        row=self.course();draft=self.change(row,{'code':'M2','title':'New','units':4})
        with self.assertRaises(PermissionError):apply(self.b,'course',draft['token'],'s')
        updated=apply(self.a,'course',draft['token'],'s');self.assertGreater(updated['revision'],row['revision'])
        with self.assertRaises(Conflict):apply(self.a,'course',draft['token'],'s')
        tomb=self.change(updated,{},'delete');deleted=apply(self.a,'course',tomb['token'],'s');self.assertTrue(deleted['deleted']);self.assertEqual(list_records(self.a,'course')['records'],[])
        with self.assertRaises(Conflict):self.change(updated,{'code':'M2','title':'New','units':4})
    def test_android_sync_conflict_and_tombstone(self):
        row=self.course();draft=self.change(row,{'code':'M2','title':'Browser','units':4});change={'kind':'course','id':row['id'],'expected_revision':row['revision'],'expected_digest':row['digest'],'deleted':False,'payload':{**row['payload'],'title':'Android','updated_at':timezone.now().isoformat()}}
        r=metadata_sync_service(SimpleNamespace(user=self.a,data={'action':'push','metadata_version':3,'consent':True,'changes':[change]}));self.assertEqual(r.data['results'][0]['state'],'accepted')
        with self.assertRaises(Conflict):apply(self.a,'course',draft['token'],'s')
        self.assertEqual(list_records(self.a,'course')['records'][0]['payload']['title'],'Android')
    def test_linked_course_overlap_and_task(self):
        row=self.course();other=self.course('B1',self.b)
        with self.assertRaises(Conflict):self.new('task',{'title':'Foreign','kind':'exam','due_at':'2026-12-11T08:00:00+01:00','course_id':other['id'],'done':False})
        f={'course_id':row['id'],'manual_course_code':'','manual_course_title':'','day':1,'start_minute':480,'end_minute':540,'venue':'A','lecturer':'B'}
        p=self.new('lecture',f);apply(self.a,'lecture',p['token'],'s')
        with self.assertRaises(Conflict):self.new('lecture',{**f,'start_minute':500,'end_minute':560})
        with self.assertRaises(Conflict):self.new('course',{'code':'m1','title':'Duplicate','units':3})
        p=self.new('task',{'title':'Exam','kind':'exam','due_at':'2026-12-11T08:00:00+01:00','course_id':row['id'],'done':True});out=apply(self.a,'task',p['token'],'s');self.assertEqual(out['payload']['course_code'],'M1');self.assertTrue(out['payload']['done'])
        p=self.new('lecture',{**f,'start_minute':600,'end_minute':660});updated=self.change(row,{'code':'M2','title':'Changed','units':3});apply(self.a,'course',updated['token'],'s')
        with self.assertRaises(Conflict):apply(self.a,'lecture',p['token'],'s')
    def test_shared_cgpa_quota_and_no_foreign_course(self):
        row=self.course();foreign=self.course('B1',self.b);payload={'scale':5,'previous':3.3,'previous_units':90,'grades':{row['id']:'A'},'operation':str(uuid.uuid4())}
        a=grade_projection(self.a,payload);self.assertAlmostEqual(a['cgpa'],(3.3*90+15)/93);self.assertEqual(grade_projection(self.a,payload),a)
        self.assertEqual(AcademicUsageM24.objects.filter(user=self.a,feature='cgpa_simulator').count(),1)
        with self.assertRaises(Conflict):grade_projection(self.a,{**payload,'grades':{foreign['id']:'A'}})
        grade_projection(self.a,{**payload,'operation':str(uuid.uuid4())})
        with self.assertRaises(QuotaExceeded):grade_projection(self.a,{**payload,'operation':str(uuid.uuid4())})
    def test_assistant_fresh_gate_and_confirmation(self):
        auth=Authority(str(self.a.pk),'r1',frozenset({'courses'}));draft={'action':'create','id':'','revision':0,'digest':None,'fields':{'code':'M1','title':'Mechanics','units':3}}
        p=deterministic('academic.courses.preview',{'draft':json.dumps(draft)},auth,auth,user=self.a);args={'token':p['token']}
        with self.assertRaises(ContractDenied):execute_confirmed('academic.courses.apply',args,auth,auth,user=self.a)
        with patch('accounts.academic_workspace_r141.permits_feature_content',return_value=False):
            with self.assertRaises(ContractDenied):execute_confirmed('academic.courses.apply',args,auth,auth,user=self.a,explicit_confirmation=True)
        execute_confirmed('academic.courses.apply',args,auth,auth,user=self.a,explicit_confirmation=True)
        with self.assertRaises(ContractDenied):execute_confirmed('academic.courses.apply',args,auth,auth,user=self.a,explicit_confirmation=True)
        self.assertEqual(len(deterministic('academic.courses.read',{'limit':10},auth,auth,user=self.a)['records']),1)
