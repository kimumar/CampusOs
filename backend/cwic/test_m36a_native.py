"""Isolated native ORM acceptance; no model activation or real student data."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from accounts.models import AcademicRecord, GrowthEnrollmentM03
from cwic.academic_assistant_r141 import scoped_record_read
from cwic.forecast_assistant_r150 import enrolled_goals
from cwic.assistant_contract_r136 import Authority

class M36ANative(TestCase):
    def setUp(self):
        self.a=get_user_model().objects.create_user(email='m36a-a@example.test',email_verified=True)
        self.b=get_user_model().objects.create_user(email='m36a-b@example.test',email_verified=True)
        self.at=timezone.now();self.auth=Authority(str(self.a.pk),'1',frozenset({'courses','planner','timetable','academic_report'}))
    def row(self,user,record_kind,rid,**payload):
        at=self.at.isoformat()
        return AcademicRecord.objects.create(user=user,kind=record_kind,record_id=rid,payload={'id':rid,'created_at':at,'updated_at':at,'is_deleted':False,**payload},modified_at=self.at,server_revision=1,sync_managed=True)
    @patch('accounts.academic_workspace_r141.fresh_user',side_effect=lambda u,f:u)
    def test_exact_account_course_and_assessment_scope(self,_fresh):
        self.row(self.a,'course','a',code='PHY101',title='Physics',units=3)
        self.row(self.b,'course','a',code='PHY101',title='Private other',units=3)
        self.row(self.a,'course','b',code='MAT101',title='Mathematics',units=3)
        for user,rid,cid,kind in [(self.a,'exam','a','exam'),(self.a,'assignment','a','assignment'),(self.a,'other','b','exam'),(self.b,'other-student','a','exam')]:
            self.row(user,'task',rid,title=rid,kind=kind,due_at=self.at.isoformat(),course_id=cid,done=False)
        def read(code):return scoped_record_read('academic.planner.read',{'limit':20},self.auth,self.auth,user=self.a,selector=('code',code),assessment_only=True)['records']
        self.assertEqual([r['id'] for r in read('PHY101')],['exam']);self.assertEqual(read('UNKNOWN101'),[])
        self.row(self.a,'course','dup',code='PHY101',title='Duplicate programme',units=3)
        self.assertEqual(read('PHY101'),[])
    @patch('accounts.academic_workspace_r141.fresh_user',side_effect=lambda u,f:u)
    def test_enrolled_goals_only_current_owner(self,_fresh):
        d=timezone.localdate();GrowthEnrollmentM03.objects.create(user=self.a,kind='consistency',start_day=d-timedelta(days=1),end_day=d+timedelta(days=2))
        GrowthEnrollmentM03.objects.create(user=self.b,kind='hours',start_day=d-timedelta(days=1),end_day=d+timedelta(days=2))
        r=enrolled_goals('forecast.activity.read',{},self.auth,self.auth,user=self.a)
        self.assertIn('Consistency',r['text']);self.assertNotIn('Study hours',r['text']);self.assertFalse(r['generated'])
