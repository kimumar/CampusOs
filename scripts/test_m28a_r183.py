import sys, unittest, json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'handoff'))
from cwic.course_context_r183 import requested_code, context_label, checked_context
from cwic.academic_generation_r90 import generate_general
from cwic.model_identity_r180 import MODEL
from verify_fast_build_protocol import validate_policy

class CourseContext(unittest.TestCase):
    def test_explicit_reference(self):
        self.assertEqual(requested_code('Explain energy for course PHY 101'), 'PHY 101')
        self.assertEqual(requested_code('Practice in my course mth201'), 'MTH201')
        self.assertIsNone(requested_code('Explain PHY101'))
        self.assertIsNone(requested_code('For course PHY101 and in course MTH201'))
    def test_metadata_only(self):
        label=context_label('PHY101','Introductory Physics')
        self.assertEqual(checked_context(label),label)
        for bad in (dict(label,student_id='secret'),dict(label,source='verified_syllabus'),dict(label,title='<script>'),dict(label,title='abc@example.com'),dict(label,title='bad\nline')):
            with self.assertRaises(ValueError):checked_context(bad)
    def test_no_free_context_or_other_model(self):
        context=context_label('PHY101','Physics')
        with self.assertRaises(PermissionError):generate_general(MODEL,'For course PHY101 explain force','explain',plus=False,course_context=context)
        with self.assertRaises(ValueError):generate_general('qwen2.5','Explain force','explain',plus=True,course_context=context)
    def test_model_payload_only_contains_allowed_metadata(self):
        from cwic import academic_generation_r90 as gen
        class Fake:
            requests=[]
            def __init__(self,*a,**kw):pass
            def request(self,*a,**kw):self.requests.append(json.loads(kw['body']))
            def getresponse(self):return type('Resp',(),{'status':200})()
            def close(self):pass
        context=context_label('PHY101','Physics')
        with patch.object(gen,'require_safe'),patch.object(gen,'bounded_model_body',return_value=json.dumps({'done':True,'done_reason':'stop','response':json.dumps({'answer':'Force is a vector.'})})):
            result=generate_general(MODEL,'For course PHY101 explain force','explain',plus=True,course_context=context,connection=Fake)
        self.assertEqual(json.loads(Fake.requests[0]['prompt'])['course_context'],context)
        self.assertFalse(result['verified']);self.assertEqual(result['source_kind'],'general_knowledge')
        self.assertIn('not a verified syllabus',Fake.requests[0]['system'])

class Governance(unittest.TestCase):
    def test_all_workstream_guards_required(self):
        policy=json.loads((ROOT/'BUILD_POLICY.json').read_text());self.assertTrue(validate_policy(policy))
        required=('mandatory','reuse_existing_frozen_matrix','no_workstream_packages','implementation_and_repair_first','separate_assigned_source_from_later_acceptance','retain_historical_failures_and_test_current_policy','maintain_outstanding_workstream_ledger','one_cumulative_package_after_justified_closure','same_unit_safe_checkpoint_if_blocked')
        for k in required:
            changed=json.loads(json.dumps(policy));changed['workstream_execution'][k]=False
            with self.assertRaises(ValueError):validate_policy(changed)
        del policy['workstream_execution']
        with self.assertRaises(ValueError):validate_policy(policy)

class ReminderPolicy(unittest.TestCase):
    def test_two_independent_reminders(self):
        from cwic.academic_reminders_r183 import DEFAULTS,preview,validate_leads
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,12,12,8,tzinfo=timezone.utc);event=now+timedelta(hours=2)
        self.assertEqual(dict(DEFAULTS),{'class':(60,15),'exam':(1440,120),'assignment':(1440,120),'study':(30,5)})
        rows=preview('class',event,now)
        self.assertEqual([r['at'] for r in rows],[now+timedelta(hours=1),now+timedelta(minutes=105)])
        self.assertEqual(len(preview('class',event,now+timedelta(minutes=61))),1)
        self.assertEqual(preview('class',event,now,leads=[]),[])
        for bad in ([1,1],[0],[True],[10081],[1,2,3,4,5]):
            with self.assertRaises(ValueError):validate_leads('class',bad)
        with self.assertRaises(ValueError):preview('class',event,datetime(2026,12,12))

if __name__=='__main__':unittest.main()
