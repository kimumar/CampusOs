import unittest,json,subprocess,sys
from datetime import datetime,timezone,timedelta
from pathlib import Path
from types import SimpleNamespace,ModuleType
from unittest.mock import patch,Mock
from accounts.academic_workspace_rules_r141 import build_payload,fresh_base,projection,parse_object
from accounts.academic_sync_rules_r98 import payload_digest,validate_batch,decision
from cwic.assistant_contract_r136 import Authority,ContractDenied,validate_tool,deterministic
from cwic.academic_assistant_r141 import execute_confirmed
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,17,0,tzinfo=timezone.utc)

def src(p):return (ROOT/p).read_text()

class MetadataRules(unittest.TestCase):
    def course(self):return build_payload('course','c',{'code':' m1 ','title':'Mechanics','units':3},None,NOW)
    def test_course_contract(self):
        p=self.course();self.assertEqual(p['code'],'M1');self.assertEqual(p['units'],3)
        c={'kind':'course','id':'c','expected_revision':0,'expected_digest':None,'deleted':False,'payload':p}
        self.assertEqual(validate_batch([c],NOW)[0][-1],p)
        self.assertEqual(decision(0,False,None,0,None,False,p),'write')
    def test_revision_replay_and_deleted(self):
        p=self.course();d=payload_digest(p);row={'revision':3,'digest':d,'payload':p,'deleted':False}
        self.assertTrue(fresh_base(None,0,None));self.assertTrue(fresh_base(row,3,d))
        for r,rev,digest in [(row,0,None),(row,2,d),(row,3,'0'*64),({**row,'deleted':True},3,d),({**row,'review_required':True},3,d),(None,3,d),(None,False,None)]:
            self.assertFalse(fresh_base(r,rev,digest))
        self.assertFalse(fresh_base({**row,'revision':4},3,d))
    def test_edit_preserves_creation(self):
        p=self.course();nextp=build_payload('course','c',{'code':'M2','title':'Updated','units':4},p,NOW+timedelta(minutes=1))
        self.assertEqual(nextp['created_at'],p['created_at']);self.assertNotEqual(nextp['updated_at'],p['updated_at'])
    def test_delete_minimal(self):
        p=build_payload('course','c',{},self.course(),NOW,delete=True);self.assertEqual(set(p),{'id','updated_at','is_deleted'});self.assertTrue(p['is_deleted'])
        with self.assertRaises(ValueError):build_payload('course','c',{},None,NOW,delete=True)
    def lecture(self,**kw):return {**{'course_id':'c','manual_course_code':'','manual_course_title':'','day':1,'start_minute':480,'end_minute':540,'venue':'A','lecturer':'B'},**kw}
    def test_lecture_course_reference(self):
        p=build_payload('lecture','l',self.lecture(),None,NOW,course=self.course());self.assertEqual(p['course_id'],'c')
        with self.assertRaises(ValueError):build_payload('lecture','l',self.lecture(),None,NOW,course={**self.course(),'id':'foreign'})
        with self.assertRaises(ValueError):build_payload('lecture','l',self.lecture(),None,NOW)
    def test_manual_lecture_and_boundaries(self):
        p=build_payload('lecture','l',self.lecture(course_id='',manual_course_code='M2',start_minute=1439,end_minute=1440),None,NOW);self.assertEqual(p['end_minute'],1440)
        for kw in ({'day':8},{'end_minute':480},{'start_minute':-1},{'course_id':'','manual_course_code':''}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):build_payload('lecture','l',self.lecture(**kw),None,NOW,course=self.course())
    def test_task_completion_and_lagos_due(self):
        f={'title':'Exam','kind':'exam','course_id':'c','due_at':'2026-12-11T08:00:00+01:00','done':False}
        p=build_payload('task','t',f,None,NOW,course=self.course());self.assertEqual(p['due_at'],'2026-12-11T07:00:00+00:00');self.assertEqual(p['course_code'],'M1');self.assertEqual(p['completed_at'],'')
        q=build_payload('task','t',{**f,'done':True},p,NOW+timedelta(minutes=1),course=self.course());self.assertTrue(q['done']);self.assertNotEqual(q['completed_at'],'')
        r=build_payload('task','t',{**f,'done':True},q,NOW+timedelta(minutes=2),course=self.course());self.assertEqual(r['completed_at'],q['completed_at'])
        self.assertEqual(build_payload('task','t',f,q,NOW+timedelta(minutes=3),course=self.course())['completed_at'],'')
    def test_unapproved_fields_and_types(self):
        for f in ({'code':'A','title':'X','units':True},{'code':'A','title':'X','units':101},{'code':'A','title':'X','units':1,'grade':'A'},{'code':'A','title':'X','units':1,'file':'x'},{'code':' ','title':'X','units':1}):
            with self.subTest(f=f),self.assertRaises(ValueError):build_payload('course','c',f,None,NOW)
        for raw in ('{"a":1,"a":2}','[]','x',' '*8200):
            with self.assertRaises(ValueError):parse_object(raw)

class Calculation(unittest.TestCase):
    def test_five_and_four_point(self):
        self.assertEqual(projection(5,3.3,90,[(3,'A'),(2,'B'),(1,'F')]),{'units':6,'points':23,'gpa':23/6,'cgpa':(3.3*90+23)/96})
        self.assertEqual(projection(4,3,10,[(3,'A'),(2,'B')])['cgpa'],48/15)
        self.assertEqual(projection(5,0,0,[(2,'E')])['gpa'],1)
        self.assertIsNone(projection(5,0,0,[(0,'A')])['cgpa'])
    def test_invalid_numbers_and_grades(self):
        for args in [(4,0,0,[(1,'E')]),(5,float('nan'),0,[(1,'A')]),(5,6,1,[(1,'A')]),(5,0,-1,[(1,'A')]),(5,0,0,[(True,'A')]),(5,0,0,[(101,'A')]),(5,0,0,[(1,'A')]*101),(True,0,0,[])]:
            with self.subTest(args=args),self.assertRaises(ValueError):projection(*args)
    def test_dart_scale_parity(self):
        s=src('mobile/lib/services/grade_calculator.dart');self.assertIn("'A': 5, 'B': 4, 'C': 3, 'D': 2, 'E': 1, 'F': 0",s);self.assertIn("'A': 4, 'B': 3, 'C': 2, 'D': 1, 'F': 0",s);self.assertIn('previousCgpa * previousUnits + currentGradePoints',s)
    def test_browser_js_execution(self):
        code=r'''const fs=require('fs');let change; const opts=[{value:'E',disabled:false}];const grade=(v,n)=>({value:v,dataset:{credit:String(n)},options:opts});const a=grade('A',3),b=grade('E',2);const scale={value:'5'},out={textContent:''};const form={elements:{scale,previous:{}},querySelectorAll:()=>[a,b],addEventListener:(_,f)=>change=f};global.document={getElementById:id=>id==='cw-cgpa-r141'?form:out};eval(fs.readFileSync(process.argv[1],'utf8'));if(!out.textContent.includes('3.40'))throw Error(out.textContent);scale.value='4';change();if(!out.textContent.includes('4.00')||b.value!==''||!opts[0].disabled)throw Error(out.textContent);'''
        subprocess.run(['node','-e',code,str(ROOT/'backend/accounts/static/accounts/academic_workspace_r141.js')],check=True,capture_output=True,timeout=10)

class Assistant(unittest.TestCase):
    def setUp(self):self.a=Authority('a','r1',frozenset({'courses','timetable','planner','cgpa'}))
    def test_typed_and_no_cross_account(self):
        for f in ('courses','timetable','planner'):
            self.assertFalse(validate_tool(f'academic.{f}.read',{'limit':40},self.a,self.a).confirms)
            self.assertTrue(validate_tool(f'academic.{f}.apply',{'token':'signed'},self.a,self.a).confirms)
        for name,args,cur in [('academic.courses.read',{'limit':41},self.a),('academic.courses.read',{'limit':1,'user':'b'},self.a),('academic.timetable.preview',{'draft':'{}'},Authority('a','r1',frozenset({'courses'}))),('academic.courses.read',{'limit':1},Authority('b','r1',self.a.features)),('academic.courses.apply',{'token':'x'},Authority('a','r2',self.a.features))]:
            with self.assertRaises(ContractDenied):validate_tool(name,args,self.a,cur)
    def test_deterministic_cannot_apply(self):
        self.assertEqual(deterministic('academic.courses.apply',{'token':'x'},self.a,self.a)['kind'],'unavailable')
    def test_adapter_routes_and_explicit_confirmation(self):
        module=ModuleType('accounts.academic_workspace_r141');module.fresh_user=Mock(side_effect=lambda u,f:u);module.list_records=Mock(return_value={'records':[{'id':'owned'}],'next':None});module.preview=Mock(return_value={'token':'signed','change':{'id':'owned'}});module.apply=Mock(return_value={'id':'owned','revision':2});module.grade_projection=Mock(return_value={'gpa':4});module.Conflict=ValueError
        user=SimpleNamespace(pk='a',is_authenticated=True)
        with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,{'accounts.academic_workspace_r141':module}):
            self.assertEqual(deterministic('academic.courses.read',{'limit':1},self.a,self.a,user=user)['records'],[{'id':'owned'}]);module.list_records.assert_called_once_with(user,'course',limit=1)
            self.assertEqual(deterministic('academic.courses.preview',{'draft':'{}'},self.a,self.a,user=user)['kind'],'confirmation_required');module.apply.assert_not_called()
            with self.assertRaises(ContractDenied):execute_confirmed('academic.courses.apply',{'token':'signed'},self.a,self.a,user=user)
            module.apply.assert_not_called()
            self.assertEqual(execute_confirmed('academic.courses.apply',{'token':'signed'},self.a,self.a,user=user,explicit_confirmation=True)['record']['revision'],2)
            module.apply.assert_called_once_with(user,'course','signed','assistant:r1')
            self.assertEqual(deterministic('academic.cgpa.project',{'projection':'{}'},self.a,self.a,user=user)['kind'],'projection');module.grade_projection.assert_called_once_with(user,{})
            with self.assertRaises(ContractDenied):deterministic('academic.courses.read',{'limit':1},self.a,self.a,user=SimpleNamespace(pk='b',is_authenticated=True))
    def test_wiring(self):
        w=src('backend/accounts/academic_workspace_r141.py');v=src('backend/accounts/academic_web_r141.py');html=src('backend/accounts/templates/accounts/academic_workspace_r141.html')
        self.assertIn('select_for_update()',w);self.assertLess(w.index('lock_clock(owner)'),w.index("row=own_snapshot(owner,kind,change['id'])"));self.assertIn('metadata_sync_service(SimpleNamespace',w);self.assertIn("consume(owner,'cgpa_simulator'",w);self.assertIn("max_age=300",w);self.assertIn("expected=review['courses']",v);self.assertIn("_check_conflicts(owner,kind,change['payload'],change['deleted'])",w);self.assertIn("browser_security_epoch",w);self.assertIn('@csrf_protect',v);self.assertIn('_marker_valid(request)',v);self.assertIn('Confirm change',html);self.assertIn('How to use',html);self.assertIn('cw_student_academic_r141',src('backend/config/urls.py'))
        self.assertNotIn('api/generate',w+v)
