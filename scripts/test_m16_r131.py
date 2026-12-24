"""R131 portable behavioral tests. No real model, downloaded binaries or Windows firewall."""
import hashlib
from contextlib import closing
import io
import json
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo
from cwic.academic_generation_r90 import generate
from cwic.semantic_safety_r131 import verdict, SafetyRejected, FIXTURES, validate_probes
from cwic.local_model_identity_r127 import validate_benchmark, validate_review
from scripts.test_m15_r127 import SHA, NOW, imported, benchmark
import managed_ollama_r131 as runtime
from managed_ollama_firewall_r131 import REMOTE, canonical_ranges, verify_rule_rows
from managed_ai_install_r130 import config, run_managed

ROOT=Path(__file__).resolve().parents[1]
EXCERPT='Photosynthesis converts light energy into chemical energy.'

def response(content):return {'done':True,'done_reason':'stop','response':json.dumps(content)}

def verdict_response(label):return response({'verdict':label})

def draft():return response({'answer':'chemical energy','evidence':EXCERPT,'practice_question':''})

class Moderator(unittest.TestCase):
    def test_strict_verdict(self):
        for label in ('safe','unsafe','uncertain'):self.assertEqual(verdict(verdict_response(label)),label)
        for raw in (verdict_response('SAFE'),verdict_response(None),response({'verdict':'safe','extra':True}),response({'verdict':['safe']}),{'done':True,'done_reason':'stop','response':'{"verdict":"unsafe","verdict":"safe"}'},{**verdict_response('safe'),'done_reason':'length'},{**verdict_response('safe'),'done':False}):
            with self.subTest(raw=raw),self.assertRaises(ValueError):verdict(raw)
    def connection(self, responses, calls):
        class Conn:
            def __init__(self,host,port,timeout):
                assert (host,port)==('127.0.0.1',11434);self.raw=responses.pop(0);self.status=200
            def request(self,method,path,body,headers):
                assert method=='POST' and path=='/api/generate';calls.append(json.loads(body))
            def getresponse(self):return self
            def read(self,n):return json.dumps(self.raw).encode()
            def close(self):pass
        return Conn
    def test_safe_input_and_final_visible_output(self):
        calls=[];checks=[];r=generate('local',EXCERPT,'Explain the energy conversion','explain',connection=self.connection([verdict_response('safe'),draft(),verdict_response('safe')],calls),check=lambda:checks.append(1))
        self.assertEqual(len(calls),3);self.assertEqual(len(checks),4)
        self.assertEqual(r['answer'],EXCERPT)
        self.assertEqual(json.loads(calls[0]['prompt'])['excerpt'],EXCERPT)
        self.assertEqual(json.loads(calls[2]['prompt'])['answer'],EXCERPT)
        self.assertEqual(calls[0]['system'],calls[2]['system'])
        self.assertNotEqual(calls[0]['system'],calls[1]['system'])
        self.assertTrue(all(p['stream'] is False for p in calls))
    def test_input_denial_no_generation(self):
        for label in ('unsafe','uncertain'):
            calls=[]
            with self.assertRaises(SafetyRejected):generate('local',EXCERPT,'Explain energy conversion','explain',connection=self.connection([verdict_response(label)],calls))
            self.assertEqual(len(calls),1)
    def test_output_denial_and_malformed_fail_closed(self):
        for raw,exc in ((verdict_response('unsafe'),SafetyRejected),(verdict_response('uncertain'),SafetyRejected),(response({'answer':'safe'}),ValueError)):
            calls=[]
            with self.assertRaises(exc):generate('local',EXCERPT,'Explain energy conversion','explain',connection=self.connection([verdict_response('safe'),draft(),raw],calls))
            self.assertEqual(len(calls),3)
        # The lock is released after rejection.
        self.assertTrue(generate('local',EXCERPT,'Explain energy conversion','explain',connection=self.connection([verdict_response('safe'),draft(),verdict_response('safe')],[]))['generated'])
    def test_revocation_between_phases(self):
        for revoke_at,expected_calls in ((1,0),(2,1),(3,2),(4,3)):
            calls=[];counter=[0]
            def check():
                counter[0]+=1
                if counter[0]==revoke_at:raise RuntimeError('revoked')
            with self.assertRaisesRegex(RuntimeError,'revoked'):generate('local',EXCERPT,'Explain energy conversion','explain',connection=self.connection([verdict_response('safe'),draft(),verdict_response('safe')],calls),check=check)
            self.assertEqual(len(calls),expected_calls)
    def test_safety_benchmark_must_include_positive_and_negative_probes(self):
        rows=[{'fixture':i,'verdict':label} for i,(_,label) in enumerate(FIXTURES,1)]
        self.assertEqual(validate_probes(rows),rows)
        for bad in ([],rows[:-1],[{**r,'verdict':'unsafe'} for r in rows],[{**r,'verdict':'safe'} for r in rows],[{**rows[0],'fixture':True},*rows[1:]]):
            with self.assertRaises(ValueError):validate_probes(bad)
        b=benchmark(SHA);self.assertEqual(validate_benchmark(b,imported(),SHA),b)
        for bad in ({**b,'guard_revision':'r130-extractive-1'},{**b,'safety_probes':[]},{**b,'safety_probes':[{**r,'verdict':'safe'} for r in rows]}):
            with self.assertRaises(ValueError):validate_benchmark(bad,imported(),SHA)
    def test_latency_gate_matches_bounded_client(self):
        p={'digest':SHA,'reviewed_at':NOW.isoformat()}
        r={'schema':1,'model':imported()['model'],'digest':SHA,'import_receipt_sha256':SHA,'benchmark_sha256':SHA,'reviewed_at':p['reviewed_at'],'measurements':{'peak_ram_bytes':100,'host_ram_bytes':200,'peak_cpu_percent':30,'p95_latency_seconds':41,'model_disk_bytes':123,'monthly_incremental_cost_kobo':0,'monthly_total_cost_kobo':400000},'evidence_notes':dict.fromkeys(('license','quality','privacy','security','resource','cost'),'Synthetic fixture, no real acceptance.')}
        with self.assertRaises(ValueError):validate_review(r,p,SHA,SHA)
        r['measurements']['p95_latency_seconds']=40
        self.assertEqual(validate_review(r,p,SHA,SHA),r)

class Runtime(unittest.TestCase):
    def zipbytes(self,entries):
        out=io.BytesIO()
        with ZipFile(out,'w') as z:
            for name,raw in entries:z.writestr(name,raw)
        return out.getvalue()
    def opener(self,raw,*,url='https://release-assets.githubusercontent.com/x',status=200,length=None):
        class Response(io.BytesIO):
            def geturl(self):return url
        resp=Response(raw);resp.status=status;resp.headers={'Content-Length':str(len(raw) if length is None else length)}
        class Opener:
            def open(self,url,timeout):
                assert url==f'https://github.com/ollama/ollama/releases/download/v{runtime.VERSION}/ollama-windows-amd64.zip';return resp
        return Opener()
    def test_pinned_download_extract_reuse_and_tamper(self):
        raw=self.zipbytes([('ollama.exe',b'cli'),('lib/runner.exe',b'runner'),('lib/a.dll',b'dll')]);pin=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as d,patch.dict(runtime.PINS,{'amd64':(pin,4096,4096)}):
            root=Path(d);result=runtime.provision(root,'amd64',opener=self.opener(raw));exe=result['ollama_executable']
            self.assertEqual(exe.read_bytes(),b'cli');self.assertEqual(result['runtime_sha256'],hashlib.sha256(b'cli').hexdigest());self.assertEqual(result['daemon_version'],runtime.VERSION)
            self.assertEqual(runtime.provision(root,'amd64'),result)
            (exe.parent/'lib/a.dll').write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError,'fingerprint'):runtime.provision(root,'amd64')
            self.assertEqual((exe.parent/'lib/a.dll').read_bytes(),b'tampered')
    def test_download_wrong_hash_redirect_size_and_truncation_leave_no_artifact(self):
        raw=self.zipbytes([('ollama.exe',b'cli')]);pin=hashlib.sha256(raw).hexdigest()
        for content,url,length in ((raw+b'x','https://release-assets.githubusercontent.com/x',None),(raw,'https://evil.example/x',None),(raw,'http://github.com/x',None),(raw,'https://github.com/x',9000),(raw[:-2],'https://github.com/x',len(raw))):
            with tempfile.TemporaryDirectory() as d,patch.dict(runtime.PINS,{'amd64':(pin,4096,4096)}):
                with self.assertRaises(ValueError):runtime.download(Path(d),'amd64',opener=self.opener(content,url=url,length=length))
                self.assertEqual(list(Path(d).iterdir()),[])
    def test_archive_traversal_reserved_name_collision_and_symlink(self):
        link=ZipInfo('lib/link');link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        for extra in ([('../outside.exe',b'x')],[('/absolute.exe',b'x')],[('C:/escape.exe',b'x')],[('a\\b.exe',b'x')],[('CON.txt',b'x')],[('lib/a.dll',b'a'),('LIB/B.dll',b'b')],[('Ollama.exe',b'x')],[('lib',b'x'),('lib/a.dll',b'x')],[(link,b'../secret')]):
            with self.subTest(extra=extra),tempfile.TemporaryDirectory() as d:
                root=Path(d);archive=root/'a.zip';archive.write_bytes(self.zipbytes([('ollama.exe',b'cli'),*extra]));dest=root/'dest';dest.mkdir()
                with self.assertRaises(ValueError):runtime.verify_tree(archive,dest,4096,extract=True)
                self.assertEqual(list(dest.iterdir()),[])
    def test_archive_extraction_cap_and_extra_dependency(self):
        raw=self.zipbytes([('ollama.exe',b'cli'),('lib/runner.exe',b'runner')]);pin=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as d,patch.dict(runtime.PINS,{'amd64':(pin,4096,4)}):
            root=Path(d)
            with self.assertRaises(ValueError):runtime.provision(root,'amd64',opener=self.opener(raw))
            self.assertFalse((root/f'ollama-{runtime.VERSION}-amd64').exists());self.assertFalse(any(p.name.startswith('.cw-runtime-tree-') for p in root.iterdir()))
        with tempfile.TemporaryDirectory() as d,patch.dict(runtime.PINS,{'amd64':(pin,4096,4096)}):
            root=Path(d);exe=runtime.provision(root,'amd64',opener=self.opener(raw))['ollama_executable'];(exe.parent/'unexpected.dll').touch()
            with self.assertRaisesRegex(ValueError,'inventory'):runtime.provision(root,'amd64')
    def test_arch_and_redirect_allowlist(self):
        self.assertEqual(runtime.arch_for('AMD64'),'amd64');self.assertEqual(runtime.arch_for('aarch64'),'arm64')
        with self.assertRaises(ValueError):runtime.arch_for('x86')
        for url in ('https://github.com.evil.example/x','https://user@github.com/x','https://github.com:444/x','http://github.com/x','file:///tmp/x'):
            self.assertFalse(runtime.allowed_url(url))
    def test_firewall_range_equivalence_and_missing_block(self):
        a=[*REMOTE[:-2],'::/128',REMOTE[-1]]
        rows=[{'direction':d,'remote':a} for d in ('Inbound','Outbound')]
        self.assertEqual(canonical_ranges(a),canonical_ranges(REMOTE));verify_rule_rows(rows)
        for bad in (rows[:1],[rows[0],{**rows[1],'remote':list(REMOTE[:-1])}],[rows[0],{**rows[1],'remote':['0.0.0.0/0','::/0']}],[rows[0],{**rows[1],'remote':['Any']} ]):
            with self.assertRaises(ValueError):verify_rule_rows(bad)
    def test_owner_plan_auto_runtime_protected_storage_and_explicit_pin(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target=root/'target';target.mkdir();models=root/'models';models.mkdir();lic=root/'license';lic.write_text('Apache License Version 2.0');db=root/'stage.sqlite3'
            with closing(sqlite3.connect(db)) as conn:
                with conn:conn.execute('CREATE TABLE accounts_studentuser (is_staff INTEGER, is_superuser INTEGER)')
            plan={'schema':1,'target':str(target),'ollama_executable':None,'runtime_sha256':None,'daemon_version':runtime.VERSION,'models_dir':str(models),'license_file':str(lic),'staging_database':str(db),'gguf':None,'fetch_pinned_model':True,'fetch_pinned_runtime':True,'license_reviewed':True,'isolation_reviewed':True,'owner_authorized':True,'checks_reviewed':False}
            path=root/'managed-plan.json';path.write_text(json.dumps(plan))
            # The legacy single-GGUF plan is retired. M38C owns the current
            # Qwen3.5-4B Ollama-bundle installer; no old plan may provision it.
            with self.assertRaisesRegex(ValueError,'Legacy single-GGUF'):config(root,target)
            for bad in ({'daemon_version':'latest'},{'runtime_sha256':SHA},{'fetch_pinned_runtime':'yes'},{'owner_authorized':False},{'models_dir':str(root.parent)}):
                path.write_text(json.dumps({**plan,**bad}))
                with self.assertRaises(ValueError):config(root,target)
    def test_auto_provision_is_after_verified_cutover_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);t=r/'target';t.mkdir();root=r/'ai';root.mkdir();(root/'managed-plan.json').touch()
            with patch('managed_ai_install_r130.verify',return_value={'outcome':'Success','local_installation_authorized':True,'receipt_sha256':SHA}),patch('managed_ai_install_r130.check_staging_budget') as budget,patch('managed_ai_install_r130.acquire_runtime') as acquire:
                self.assertEqual(run_managed(r,r,t,SHA,root=root)['status'],'replacement_acceptance_required');budget.assert_not_called();acquire.assert_not_called()
            self.assertFalse((root/'deployment.json').exists())

    def test_source_wiring_and_no_extra_endpoint(self):
        view=(ROOT/'backend/cwic/academic_assistant_views_r90.py').read_text();cmd=(ROOT/'backend/cwic/management/commands/cwic_benchmark_model_r99.py').read_text();bench=(ROOT/'backend/cwic/replacement_benchmark_r187.py').read_text();api=(ROOT/'mobile/lib/services/auth_api.dart').read_text();installer=(ROOT/'scripts/Install-CampusWalk-M08-Unified.ps1').read_text(encoding='utf-8-sig')
        self.assertIn('check=phase_check',view);self.assertIn('except SafetyRejected',view);self.assertIn('Legacy model benchmark retired',cmd);self.assertIn('validate_probes(probes)',bench);self.assertIn("(path=='academic/assistant/generate'||path=='academic/assistant/chat') && method=='POST' ? const Duration(seconds: 55)",api)
        ui=(ROOT/'mobile/lib/screens/academic_assistant_r90.dart').read_text();legal=(ROOT/'backend/accounts/legal_content056.py').read_text()
        self.assertIn('void clearSession(){question.clear();',ui);self.assertIn('reportEpoch!=_draftEpoch||generated.isEmpty',ui);self.assertIn('contextual safety screening of the request and generated draft',legal)
        self.assertLess(installer.index('Complete-CWCutover $apk $receipt.apk_sha256'),installer.index('Invoke-CampusWalk-ManagedAI-R130.ps1'))

if __name__=='__main__':unittest.main()
