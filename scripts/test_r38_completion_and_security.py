import json,hashlib,tempfile,unittest
from pathlib import Path
from m01_install_transaction import sha
from verify_cutover_completion_r38 import verify
from m19.security_surface_r38 import openapi,READS,WRITES

class CompletionVerification(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);r=Path(t.name)
        self.package=r/'package';self.target=r/'target';self.run=r/'run';self.archive='a'*64
        for p in (self.package,self.target,self.run,self.run/'backup'):p.mkdir()
        source=self.target/'app.py';source.write_text('candidate');manifest={'app.py':sha(source)}
        (self.package/'CANDIDATE_SOURCE_SHA256.json').write_text(json.dumps(manifest));(self.package/'BASELINE_SOURCE_SHA256.json').write_text(json.dumps(manifest))
        def write(name,value):(self.run/name).write_text(json.dumps(value))
        write('workers.json',{});write('original-maintenance.json',{});write('worker-resume.json',{'outcome':'Success','worker_state_sha256':sha(self.run/'workers.json')})
        apk=r/'app.apk';apk.write_bytes(b'synthetic test only')
        self.receipt={'schema':1,'archive_sha256':self.archive,'target':str(self.target),'outcome':'Success','local_installation_authorized':True,'production_authorized':False,'physical_device_verified':False,'worker_state_sha256':sha(self.run/'workers.json'),'worker_resume_sha256':sha(self.run/'worker-resume.json'),'maintenance_sha256':sha(self.run/'original-maintenance.json'),'source_manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'apk':str(apk),'apk_sha256':sha(apk)}
        self.state={'phase':'candidate_completed','target':str(self.target),'guard_fingerprints':{'worker_state':self.receipt['worker_state_sha256'],'maintenance_lock':self.receipt['maintenance_sha256']}}
        self.save()
    def save(self):
        p=self.run/'installation-completion.json';p.write_text(json.dumps(self.receipt));self.state['completion_receipt_sha256']=sha(p);(self.run/'backup/transaction.json').write_text(json.dumps(self.state))
    def check(self):return verify(self.package,self.run,self.target,self.archive)
    @unittest.skipIf(__import__('os').name=='nt','Synthetic directory not a private Windows cutover')
    def test_exact_completion(self):self.assertTrue(self.check()['local_installation_authorized']);self.assertFalse(self.check()['production_authorized'])
    def test_tampered_receipt(self):
        (self.run/'installation-completion.json').write_text('{}');self.assertRaises(ValueError,self.check)
    def test_wrong_phase(self):
        self.state['phase']='candidate_worker_resume_intent';self.save();self.assertRaises(ValueError,self.check)
    def test_forged_production_flag(self):
        self.receipt['production_authorized']=True;self.save();self.assertRaises(ValueError,self.check)
    def test_source_drift(self):
        (self.target/'app.py').write_text('changed');self.assertRaises(ValueError,self.check)
    def test_worker_drift(self):
        (self.run/'worker-resume.json').write_text('{}');self.assertRaises(ValueError,self.check)
    def test_apk_drift(self):
        Path(self.receipt['apk']).write_bytes(b'changed');self.assertRaises(ValueError,self.check)
class SecuritySurface(unittest.TestCase):
    def test_only_local(self):self.assertRaises(ValueError,openapi,'https://example.com')
    def test_financial_surface(self):
        spec=openapi('http://127.0.0.1:18765');self.assertEqual(set(spec['paths']),set(READS)|set(WRITES));self.assertTrue(all('post' in spec['paths'][p] for p in WRITES))
