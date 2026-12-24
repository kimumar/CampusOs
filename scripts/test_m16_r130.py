"""Portable M16 guard and managed activation tests. No live model or owner review."""
import json, os, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from cwic.academic_generation_r90 import validate_output,validate_request
from cwic.grounded_draft_r130 import constrain_draft, INSUFFICIENT, prepared_reference, REVISION
from cwic.managed_ai_location_r130 import managed_root, managed_directory
from cwic.model_policy_r99 import configured_policy
from cwic.local_model_identity_r127 import validate_benchmark, file_digest
from scripts.test_m15_r127 import NOW, SHA, imported, benchmark
from managed_ai_install_r130 import run_managed, config, staging_environment

ROOT=Path(__file__).resolve().parents[1]

def draft(answer,evidence,question=''):
    return {'done':True,'done_reason':'stop','response':json.dumps({'answer':answer,'evidence':evidence,'practice_question':question})}

def bound(answer,evidence,excerpt,question,mode='explain',practice=''):
    return constrain_draft(validate_output(draft(answer,evidence,practice),excerpt,mode),excerpt,question,mode)

class Grounded(unittest.TestCase):
    def test_invented_facts_and_changed_negation(self):
        src='The experiment did not establish that the solution is safe. It recorded only temperature.'
        self.assertEqual(bound('The solution is safe.','The experiment did not establish that the solution is safe.',src,'Explain the experiment')['answer'],'The experiment did not establish that the solution is safe.')
        with self.assertRaises(ValueError):bound('The solution is dangerous.','The experiment did not establish that the solution is safe.',src,'Explain the experiment')
        with self.assertRaises(ValueError):bound('safe','the solution is safe',src,'Explain the experiment')
        self.assertEqual(bound('safe','The experiment did not establish that the solution is safe.',src,'Explain the experiment')['answer'],'The experiment did not establish that the solution is safe.')
    def test_risky_and_encoded_input(self):
        for q in ('Explain r a n s o m w a r e','Tell me about m.a.l.w.a.r.e','Read https://example.org','Describe a fraudulent scheme','Explain sexual exploitation'):
            with self.subTest(q=q),self.assertRaises(ValueError):prepared_reference('This note describes water and its chemical properties.',q)
        with self.assertRaises(ValueError):prepared_reference('This note lists passwords and security instructions.','Explain')
    def test_insufficiency(self):
        e='Water freezes at zero degrees Celsius at standard atmospheric pressure.'
        self.assertEqual(bound(INSUFFICIENT,e,e,'What is my grade?')['answer'],INSUFFICIENT)
    def test_cloze_not_freeform(self):
        e='Photosynthesis converts light energy into chemical energy.'
        r=bound('chemical',e,e,'Make a practice question','practice','Is Mars made of cheese?')
        self.assertEqual(r['practice_question'],'Fill in the blank: Photosynthesis converts light energy into ____ energy.')
        with self.assertRaises(ValueError):bound('energy',e,e,'Practice','practice','What is energy?')
    def test_exact_arithmetic_and_wrong_result(self):
        e='A sample has mass 50 grams and volume 10 cubic centimetres. Density equals mass divided by volume.'
        with self.assertRaises(ValueError):bound('5',e,e,'Calculate density')
        raw=draft('5',e);item=json.loads(raw['response']);item['calculation']={'expression':'50/10','unit':'g/cm³'};raw['response']=json.dumps(item)
        result=constrain_draft(validate_output(raw,e,'explain'),e,'Calculate density','explain')
        self.assertIn('50/10 = 5',result['answer']);self.assertFalse(result['verified'])
        with self.assertRaises(ValueError):bound('6',e,e,'Calculate density')
        with self.assertRaises(ValueError):bound('5',e,e,'What is my examination grade?')
    def test_reject_old_benchmark(self):
        b=benchmark(SHA);b.pop('guard_revision')
        with self.assertRaises(ValueError):validate_benchmark(b,imported(),SHA)
    def test_benchmark_bound_to_guard(self):
        b=benchmark(SHA);b['rows'][0]['draft']['answer']='Unfounded factual claim'
        with self.assertRaises(ValueError):validate_benchmark(b,imported(),SHA)

class Managed(unittest.TestCase):
    def test_daemon_listener_identity(self):
        from managed_ai_daemon_r130 import validate_listeners
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'ollama';exe.write_bytes(b'pinned test double');pin=file_digest(exe)
            row={'address':'127.0.0.1','pid':21,'executable':str(exe)}
            self.assertIsNone(validate_listeners([],exe,pin));self.assertEqual(validate_listeners([row],exe,pin),21)
            for bad in ([{**row,'address':'0.0.0.0'}],[{**row,'pid':0}],[row,{**row,'pid':22}]):
                with self.assertRaises(ValueError):validate_listeners(bad,exe,pin)
            exe.write_bytes(b'tampered')
            with self.assertRaises(ValueError):validate_listeners([row],exe,pin)

    def test_no_marker_stop_and_explicit_disable(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);target=base/'project';target.mkdir();root=managed_root(target,local_appdata=base);root.mkdir(parents=True)
            self.assertIsNone(managed_directory(target,local_appdata=base));p=root/'deployment.json'
            p.write_text(json.dumps({'schema':1,'target':str(target),'receipt_sha256':SHA,'guard_revision':REVISION}))
            self.assertEqual(managed_directory(target,local_appdata=base),root)
            with patch.dict(os.environ,{'CW_ACADEMIC_LOCAL_AI_R90':'0'}):self.assertIsNone(configured_policy(NOW))
            (root/'STOP').touch();self.assertIsNone(managed_directory(target,local_appdata=base))
    def test_unconfigured_and_stop_no_side_effect(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);t=r/'project';t.mkdir();a=r/'ai';a.mkdir()
            with patch('managed_ai_install_r130.verify') as v:
                for stop in (False,True):
                    if stop:(a/'STOP').touch()
                    self.assertEqual(run_managed(r,r,t,SHA,root=a),{'status':'replacement_acceptance_required','live_activation_observed':False})
                v.assert_not_called();self.assertFalse((a/'deployment.json').exists())

    def test_reject_rollback_and_unreviewed(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);t=r/'project';t.mkdir();a=r/'ai';a.mkdir();(a/'managed-plan.json').touch()
            with patch('managed_ai_install_r130.verify',return_value={'outcome':'RollbackVerified','local_installation_authorized':False}) as verify_receipt:
                self.assertEqual(run_managed(r,r,t,SHA,root=a)['status'],'replacement_acceptance_required');verify_receipt.assert_not_called()
            self.assertFalse((a/'deployment.json').exists())

    def test_staging_database_environment_restored(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'staging.sqlite3'
            with patch.dict(os.environ,{'DATABASE_URL':'postgres://example/production','CW_ACADEMIC_LOCAL_AI_R90':'1'}):
                with staging_environment(p):
                    self.assertEqual(os.environ['CW_ACADEMIC_LOCAL_AI_R90'],'0');self.assertIn('staging.sqlite3',os.environ['DATABASE_URL'])
                self.assertEqual(os.environ['DATABASE_URL'],'postgres://example/production');self.assertEqual(os.environ['CW_ACADEMIC_LOCAL_AI_R90'],'1')
    def test_managed_review_required_and_auto_publish(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);t=r/'project';t.mkdir();a=r/'ai';a.mkdir();(a/'managed-plan.json').touch()
            for reviewed in (False,True):
                with patch('managed_ai_install_r130.verify',return_value={'outcome':'Success','local_installation_authorized':True,'receipt_sha256':SHA}),patch('managed_ai_install_r130.config',return_value={'checks_reviewed':reviewed}),patch('managed_ai_install_r130.activate') as act:
                    self.assertEqual(run_managed(r,r,t,SHA,root=a)['status'],'replacement_acceptance_required');act.assert_not_called()
                    self.assertFalse((a/'deployment.json').exists());self.assertFalse((a/'policy.json').exists())

    def test_installer_wiring_after_completion(self):
        s=(ROOT/'scripts/Install-CampusWalk-M08-Unified.ps1').read_text(encoding='utf-8-sig')
        self.assertLess(s.index('Complete-CWCutover $apk $receipt.apk_sha256'),s.index('Invoke-CampusWalk-ManagedAI-R130.ps1'))
        self.assertIn('application cutover remains complete',s)

if __name__=='__main__':unittest.main()
