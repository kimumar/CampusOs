import json,tempfile,unittest
from pathlib import Path
from m19_acceptance_r18 import STEPS,GITLEAKS,K6,BASE,binding,validate,pinned_zap
from m01_install_transaction import sha

class ScannerEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.package=root/'package';self.package.mkdir();self.evidence=root/'evidence';self.evidence.mkdir();self.digest='a'*64
        for name in ('CANDIDATE_SOURCE_SHA256.json','PACKAGE_CONTENT_SHA256.json'):(self.package/name).write_text('{}')
        self.report={'schema':1,'binding':binding(self.package,self.digest),'isolated_synthetic':True,'target':BASE,'git_head':'b'*40,'git_shallow':False,'images':{'gitleaks':GITLEAKS,'k6':K6,'zap':'ghcr.io/zaproxy/zaproxy@sha256:'+'c'*64},'steps':[],'passed':True,'production_authorized':False}
        for step in STEPS:
            path=self.evidence/(step+'.txt');path.write_text('Synthetic unit test fixture, not scanner execution')
            self.report['steps'].append({'step':step,'log':path.name,'exit_code':0,'sha256':sha(path)})
        self.save()
    def save(self): (self.evidence/'m19-scanner-evidence.json').write_text(json.dumps(self.report))
    def test_accept_exact_fixture(self):self.assertEqual(len(validate(self.package,self.evidence,self.digest)),6)
    def test_changed_log(self):
        (self.evidence/'k6_backend.txt').write_text('modified');self.assertRaises(ValueError,validate,self.package,self.evidence,self.digest)
    def test_archive_binding(self):self.assertRaises(ValueError,validate,self.package,self.evidence,'d'*64)
    def test_missing_scan(self):
        self.report['steps'].pop();self.save();self.assertRaises(ValueError,validate,self.package,self.evidence,self.digest)
    def test_nonzero_exit(self):
        self.report['steps'][0]['exit_code']=1;self.save();self.assertRaises(ValueError,validate,self.package,self.evidence,self.digest)
    def test_zap_unpinned(self):self.assertRaises(ValueError,pinned_zap,'ghcr.io/zaproxy/zaproxy:stable')
