import tempfile,unittest,json,hashlib
from pathlib import Path
from check_m01_package import check

class PackageContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.put('source.py','x=1\n');self.sha=self.hash('source.py')
        self.put('BASELINE_SOURCE_SHA256.json',{'source.py':'0'*64});self.put('CANDIDATE_SOURCE_SHA256.json',{'source.py':self.sha})
        self.row={'path':'source.py','action':'replace','baseline_sha256':'0'*64,'candidate_sha256':self.sha}
        self.put('PATCH_MANIFEST.json',{'version':1,'files':[self.row]});self.refresh()
    def hash(self,n):return hashlib.sha256((self.root/n).read_bytes()).hexdigest()
    def put(self,n,x):(self.root/n).write_text(json.dumps(x) if not isinstance(x,str) else x)
    def refresh(self):self.put('PACKAGE_CONTENT_SHA256.json',{p.name:self.hash(p.name) for p in self.root.iterdir() if p.name!='PACKAGE_CONTENT_SHA256.json'})
    def test_complete_package(self):self.assertEqual(check(self.root)['patch_entries'],1)
    def test_missing_version(self):
        self.put('PATCH_MANIFEST.json',{'files':[self.row]});self.refresh()
        with self.assertRaises(ValueError):check(self.root)
    def test_wrong_baseline(self):
        self.put('PATCH_MANIFEST.json',{'version':1,'files':[dict(self.row,baseline_sha256='1'*64)]});self.refresh()
        with self.assertRaises(ValueError):check(self.root)
    def test_content_drift(self):
        self.put('source.py','x=2')
        with self.assertRaises(ValueError):check(self.root)
    def test_unlisted_file(self):
        self.put('unexpected.py','x=2')
        with self.assertRaises(ValueError):check(self.root)
