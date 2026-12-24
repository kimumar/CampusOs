"""Real local-provider protocol/validation tests; source wiring is separately labelled."""
import json
import unittest
from pathlib import Path
from cwic.academic_generation_r90 import generate, model_enabled, validate_request, validate_output
from accounts.remote_enforcement_rules_r36 import route_feature, required_legal_keys
from accounts.dashboard_layout_rules_r86 import DEFAULT, validate_layout
ROOT=Path(__file__).resolve().parents[1]
SOURCE='Water boils at a lower temperature when ambient pressure is reduced. This is a useful relationship for studying phase change.'
QUOTE='Water boils at a lower temperature when ambient pressure is reduced.'

def result(**kw):
    return {'done':True,'done_reason':'stop','response':json.dumps({'answer':'Lower pressure lowers boiling temperature.','evidence':QUOTE,'practice_question':'',**kw})}

class Generation(unittest.TestCase):
    def test_model_is_local_named_and_disabled_by_default(self):
        for bad in ('','https://example.com','x/cloud','x-cloud','../x','x:cloud',None):self.assertFalse(model_enabled(bad))
        self.assertTrue(model_enabled('local-model:small'))
    def test_explicit_consent_and_limits(self):
        valid={'excerpt':SOURCE,'question':'Explain this','mode':'explain','consent':True}
        self.assertEqual(validate_request(valid),(SOURCE,'Explain this','explain'))
        for changes in ({'consent':False},{'consent':1},{'mode':'other'},{'excerpt':'tiny'},{'excerpt':'x'*2401},{'question':'x'*301},{'question':[]},{'url':'http://example.org'}):
            with self.assertRaises(ValueError):validate_request({**valid,**changes})
    def test_valid_output_not_verified(self):
        out=validate_output(result(),SOURCE,'explain');self.assertTrue(out['generated']);self.assertFalse(out['verified']);self.assertEqual(out['evidence'],QUOTE)
    def test_reject_invented_reference_and_extra_actions(self):
        for invalid in (result(evidence='A fabricated quote that was never present.'),result(action='change grade'),result(answer='x'*1201),result(evidence='short'),result(practice_question='Unexpected'),{**result(),'done':False},{**result(),'done_reason':'length'}):
            with self.assertRaises(ValueError):validate_output(invalid,SOURCE,'explain')
    def test_practice_question_requires_content(self):
        with self.assertRaises(ValueError):validate_output(result(),SOURCE,'practice')
        self.assertEqual(validate_output(result(practice_question='What changes when pressure falls?'),SOURCE,'practice')['practice_question'],'What changes when pressure falls?')
    def test_fixed_transport_no_redirect_or_client_model(self):
        calls=[]
        class Connection:
            def __init__(self,host,port,timeout):calls.append((host,port,timeout))
            def request(self,method,path,body,headers):
                self.payload=json.loads(body);calls.append((method,path,self.payload))
            def getresponse(self):return self
            status=200
            def read(self,n):
                calls.append(n)
                if 'one key verdict' in self.payload['system']:return json.dumps({'done':True,'done_reason':'stop','response':'{"verdict":"safe"}'}).encode()
                return json.dumps(result(answer=QUOTE)).encode()
            def close(self):calls.append('closed')
        self.assertFalse(generate('local-model',SOURCE,'Explain boiling temperature','explain',connection=Connection)['verified'])
        self.assertEqual(calls[0],('127.0.0.1',11434,8));self.assertEqual(calls[1][:2],('POST','/api/generate'));self.assertFalse(calls[1][2]['stream']);self.assertEqual(calls[-1],'closed')
    def test_failed_transport_releases_lock_and_rejects_large_response(self):
        class C:
            status=302
            def __init__(self,*a,**k):pass
            def request(self,*a,**k):pass
            def getresponse(self):return self
            def read(self,n):return b'x'*n
            def close(self):pass
        with self.assertRaises(ValueError):generate('local',SOURCE,'Explain','explain',connection=C)
        C.status=200
        with self.assertRaisesRegex(ValueError,'too large'):generate('local',SOURCE,'Explain','explain',connection=C)
    def test_route_and_layout_policy(self):
        path='/api/v1/auth/academic/assistant/generate/'
        self.assertEqual(route_feature(path),'academic_coach');self.assertEqual(required_legal_keys(path),{'terms','privacy'})
        self.assertEqual(validate_layout(dict(DEFAULT,pinned_tools=['assistant']))['pinned_tools'],['assistant'])

class Wiring(unittest.TestCase):
    def test_assistant_access_consent_and_private_storage(self):
        screen=(ROOT/'mobile/lib/screens/academic_assistant_r90.dart').read_text()
        api=(ROOT/'backend/cwic/academic_assistant_views_r90.py').read_text()
        for token in ('IsAuthenticated','generation_owner(request.user,origin)','private, no-store','CW_ACADEMIC_LOCAL_AI_R90'):
            self.assertIn(token,api)
        for token in ('AcademicBrainR89.memory','AcademicM02Storage.replaceIfCurrent','consent!=true','consent:true','insight_history_days','epoch==AuthApi.sessionGeneration'):
            self.assertIn(token,screen)
        self.assertIn("AcademicToolR84.assistant => const AcademicAssistantScreenR90()",(ROOT/'mobile/lib/screens/home_screen.dart').read_text())
    def test_feedback_consumers_and_no_privilege_changes(self):
        rules=(ROOT/'mobile/lib/services/academic_assistant_r90.dart').read_text()
        self.assertIn('AcademicAssistantR90.enrich',(ROOT/'mobile/lib/services/study_mission_storage.dart').read_text())
        self.assertIn("row['preferred_minutes']=m",rules);self.assertNotIn("row['priority']=",rules)
        self.assertIn('AcademicAssistantScreenR90',(ROOT/'mobile/lib/screens/academic_report_screen.dart').read_text())
        self.assertNotIn('http:',rules);self.assertNotIn('AuthApi',rules)
