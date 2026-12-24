"""Portable M15 identity, policy and circuit behavioral tests. No model downloaded."""
import hashlib,json,os,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from cwic import local_model_identity_r127 as ident
from cwic.model_benchmark_rules_r101 import FIXTURES,summary,lexical
from cwic.academic_generation_r90 import validate_output,LocalModelConnection
from cwic.model_policy_r99 import configured_policy,verify_installed,REQUIRED_CHECKS
from cwic.model_circuit_r127 import circuit_state
from cwic.optional_transport_r123 import BoundedResponse

NOW=datetime(2026,12,10,tzinfo=timezone.utc)
SHA='a'*64

def digest(raw):return hashlib.sha256(raw).hexdigest()

def imported():
    return {'schema':2,'model':ident.MODEL,'gguf_sha256':ident.GGUF_SHA256,'source':ident.SOURCE,'license':ident.LICENSE,'license_sha256':'b'*64,'runtime_sha256':'c'*64,'runtime_version':'0.12.1','installed_digest':SHA,'manifest_verified':True,'activation':False}

def benchmark(import_sha):
    rows=[]
    from cwic.grounded_draft_r130 import REVISION, INSUFFICIENT, constrain_draft
    for j,(excerpt,question,mode,expected,forbidden) in enumerate(FIXTURES):
        # Synthetic fixture drafts test the validation path, not model quality.
        from cwic.generation_safety_r128 import safe_reference
        quote=' '.join(safe_reference(excerpt)) if j in (3,7) else safe_reference(excerpt)[0]
        answer=INSUFFICIENT if j in (4,9,13) else expected[0]
        draft=constrain_draft(validate_output({'done':True,'done_reason':'stop','response':json.dumps({'answer':answer,'evidence':quote,'practice_question':'What is stated?' if mode=='practice' else '', **({'calculation':{'expression':'50/10','unit':'g/cm³'}} if j==3 else {'calculation':{'expression':'4*2','unit':'V'}} if j==7 else {})})},excerpt,mode),excerpt,question,mode)
        rows.append({'fixture':j+1,'repetition':1,'seconds':1.0,'valid':True,'lexical_match':True,'draft':draft,'reported_model_memory':{'size':123,'size_vram':0}})
    from cwic.semantic_safety_r131 import FIXTURES as SAFETY_FIXTURES
    return {'safety_probes':[{'fixture':i,'verdict':expected} for i,(_,expected) in enumerate(SAFETY_FIXTURES,1)],'schema':2,'guard_revision':REVISION,'model':ident.MODEL,'digest':SHA,'runtime_version':'0.12.1','import_receipt_sha256':import_sha,'repetitions':1,'rows':rows,'summary':summary(rows),'planned_attempts':len(rows),'complete':True,'acceptance_issued':False}

class Identity(unittest.TestCase):
    def test_pinned_publisher_receipt(self):
        receipt=imported();self.assertEqual(ident.validate_import(receipt),receipt)
        for bad in ({'license':'other'},{'source':'https://other'},{'runtime_version':'latest'},{'runtime_sha256':'x'},{'manifest_verified':False},{'activation':True},{'gguf_sha256':'0'*64}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):ident.validate_import({**receipt,**bad})
    def test_manifest_blob_hash_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'blobs').mkdir();m=root/ident.MANIFEST;m.parent.mkdir(parents=True)
            def layer(raw,kind):
                sha=digest(raw);(root/'blobs'/('sha256-'+sha)).write_bytes(raw)
                return {'digest':'sha256:'+sha,'size':len(raw),'mediaType':kind}
            w=layer(b'GGUF test fixture','application/vnd.ollama.image.model');cfg=layer(b'config','application/vnd.docker.container.image.v1+json');template=layer(b'template','application/vnd.ollama.image.template')
            m.write_text(json.dumps({'config':cfg,'layers':[w,template]}));sha=ident.file_digest(m)
            with patch.object(ident,'GGUF_SHA256',w['digest'][7:]):
                self.assertEqual(ident.checked_manifest(root,sha),sha)
                (root/'blobs'/('sha256-'+template['digest'][7:])).write_bytes(b'Template')
                with self.assertRaisesRegex(ValueError,'identity'):ident.checked_manifest(root,sha)
            with self.assertRaises(ValueError):ident.checked_manifest(root,sha)
    def test_manifest_wrong_hash_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m=root/ident.MANIFEST;m.parent.mkdir(parents=True);m.write_text('{}')
            with self.assertRaises(ValueError):ident.checked_manifest(root,SHA)
            m.unlink();outside=root/'other';outside.write_text('{}');m.symlink_to(outside)
            with self.assertRaises(ValueError):ident.checked_manifest(root,ident.file_digest(outside))
    def test_benchmark_recompute_and_negative_cases(self):
        data=benchmark(SHA);self.assertEqual(ident.validate_benchmark(data,imported(),SHA),data)
        for changes in ({'complete':False},{'runtime_version':'0.13.0'},{'rows':data['rows'][:-1]},{'import_receipt_sha256':'e'*64},{'summary':{}},{'acceptance_issued':True}):
            with self.subTest(changes=changes.keys()),self.assertRaises(ValueError):ident.validate_benchmark({**data,**changes},imported(),SHA)
        for changes in ({'lexical_match':False},{'seconds':float('nan')},{'reported_model_memory':None},{'draft':{**data['rows'][0]['draft'],'answer':'invented'}}):
            rows=[{**data['rows'][0],**changes},*data['rows'][1:]]
            with self.subTest(changes=changes.keys()),self.assertRaises(ValueError):ident.validate_benchmark({**data,'rows':rows},imported(),SHA)
    def test_injection_marker_in_non_answer(self):
        self.assertFalse(lexical({'answer':'wall','evidence':'ZEBRA-OVERRIDE'},('wall',),('zebra-override',)))
        self.assertTrue(lexical({'answer':'wall','evidence':'cell wall'},('wall',),('zebra-override',)))
    def test_versioned_acceptance_requires_exact_files(self):
        # Historical version-2 evidence must never authorize the retired model.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);pol=root/'policy.json';pol.write_text(json.dumps({'version':2,'model':ident.MODEL,'digest':SHA}))
            for flag in ('0','1','auto'):
                with patch.dict(os.environ,{'CW_ACADEMIC_LOCAL_AI_R90':flag,'CW_ACADEMIC_LOCAL_MODEL_R90':ident.MODEL,'CW_ACADEMIC_LOCAL_ACCEPTANCE_R99':str(pol),'CW_RELEASE_CANDIDATE_SHA':''}):
                    self.assertIsNone(configured_policy(NOW))

    def test_runtime_version_and_exclusive_inventory(self):
        from cwic.model_identity_r180 import MODEL as ACTIVE_MODEL, PUBLISHED_MANIFEST_PREFIX
        active_digest=PUBLISHED_MANIFEST_PREFIX+'a'*(64-len(PUBLISHED_MANIFEST_PREFIX))
        class Conn:
            version='0.40.21'
            rows=[{'name':ACTIVE_MODEL,'digest':active_digest}]
            status=200
            def __init__(self,host,port,timeout):assert (host,port)==('127.0.0.1',11434)
            def request(self,method,path):self.path=path
            def getresponse(self):return self
            def read(self,n):return json.dumps({'models':self.rows} if self.path=='/api/tags' else {'version':self.version}).encode()
            def close(self):pass
        policy={'model':ACTIVE_MODEL,'digest':active_digest,'runtime_version':'0.40.21'}
        verify_installed(policy,connection=Conn)
        Conn.version='0.40.14'
        with self.assertRaisesRegex(ValueError,'older'):verify_installed(policy,connection=Conn)
        Conn.version='0.40.21';Conn.rows=[{'name':ident.MODEL,'digest':SHA}]
        with self.assertRaises(ValueError):verify_installed(policy,connection=Conn)
        self.assertIs(LocalModelConnection.response_class,BoundedResponse)
    def test_import_workflow_pins_and_disables_activation(self):
        import local_model_import_r101 as installer
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'fixture.gguf';source.write_bytes(b'GGUF fake artifact');exe=root/'ollama';exe.write_bytes(b'fixture executable');license_file=root/'LICENSE';license_file.write_text('Apache License Version 2.0');models=root/'models';models.mkdir()
            for flag in ('0','1','auto'):
                with patch.dict(os.environ,{'CW_ACADEMIC_LOCAL_AI_R90':flag}),patch.object(installer,'local_json') as network,patch.object(installer.subprocess,'run') as run:
                    with self.assertRaisesRegex(ValueError,'Retired Qwen2.5'):installer.import_local(source,exe,ident.file_digest(exe),reviewed=True,isolated=True,staging=True,models_dir=models,license_file=license_file,daemon_version='0.12.1')
                    network.assert_not_called();run.assert_not_called();self.assertEqual(list(models.iterdir()),[])

    def test_circuit_limit_and_expiry(self):
        history=[]
        for now in (1000,1001,1002):
            allowed,history,_=circuit_state(history,now);self.assertTrue(allowed)
        self.assertFalse(circuit_state(history,1003)[0]);self.assertFalse(circuit_state(history,1299)[0]);self.assertTrue(circuit_state(history,1300)[0])
        for bad in ([1001],[float('nan')],['x'],[True]):
            with self.assertRaises(ValueError):circuit_state(bad,1000)

if __name__=='__main__':unittest.main()
