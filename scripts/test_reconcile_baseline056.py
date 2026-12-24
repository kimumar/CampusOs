import json
import tempfile
import unittest
from pathlib import Path
from reconcile_baseline056 import BASELINES, FIXED, digest, plan, stage, verify_stage


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.package=self.root/'package'; self.baseline=self.root/'baseline'; self.dest=self.root/'stage'
        self.package.mkdir(); self.baseline.mkdir()
        self.write(self.baseline,'backend/sample.py',b'old\n')
        self.write(self.package,'source/backend/sample.py',b'new\n')
        self.write(self.package,'source/mobile/pubspec.yaml',b'flutter:\n  assets:\n    - assets/branding/campus_walk_icon.png\n')
        self.write(self.package,'source/mobile/pubspec.lock',b'lock')
        fingerprints={}
        for version in BASELINES:
            data=b'old\n' if version=='055NF' else version.encode()
            hashes={'backend/sample.py':digest(data)}
            self.write(self.package,'baseline/'+version+'_RECONSTRUCTED_SHA256.json',json.dumps(hashes).encode()); fingerprints[version]=hashes
        self.write(self.package,'baseline/stable_source_fingerprints.json',json.dumps(fingerprints).encode())
        self.refresh_manifest()
        for name in FIXED:
            self.write(self.baseline,name,b'\x89PNG\r\n\x1a\nfixture' if name.endswith('.png') else b'PK\x03\x04fixture' if name.endswith('.jar') else b'fixture')
        for name in ('drawable/campus_walk_foreground.png','mipmap-hdpi/ic_launcher.png','mipmap-hdpi/ic_launcher_round.png'):
            self.write(self.baseline,'mobile/android/app/src/main/res/'+name,b'\x89PNG\r\n\x1a\nfixture')
        self.write(self.baseline,'backend/.env',b'synthetic never copy')
        self.write(self.baseline,'mobile/android/key.properties',b'synthetic never copy')
    def write(self,root,name,data):
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    def refresh_manifest(self):
        hashes={p.relative_to(self.package).as_posix():digest(p.read_bytes()) for p in self.package.rglob('*') if p.is_file() and p.name!='PACKAGE_SHA256.json'}
        self.write(self.package,'PACKAGE_SHA256.json',json.dumps(hashes).encode())
    def test_stage_preserves_baseline_excludes_credentials(self):
        report=plan(self.package,self.baseline);self.assertEqual(report['matches'],['055NF']);self.assertTrue(report['stage_eligible'])
        self.assertTrue(stage(self.package,self.baseline,self.dest,report)['staged']);self.assertEqual((self.baseline/'backend/sample.py').read_bytes(),b'old\n');self.assertEqual((self.dest/'backend/sample.py').read_bytes(),b'new\n');self.assertFalse((self.dest/'backend/.env').exists());self.assertFalse((self.dest/'mobile/android/key.properties').exists())
    def test_receipt(self):
        report=plan(self.package,self.baseline);stage(self.package,self.baseline,self.dest,report)
        receipt=json.loads((self.dest/'STAGE_RECEIPT_056.json').read_text())
        self.assertEqual(receipt['package_manifest_sha256'],report['package_manifest_sha256'])
        for name, expected in receipt['files'].items():
            self.assertEqual(digest((self.dest/name).read_bytes()),expected)
    def test_verify_fresh_stage_and_reject_extra_file(self):
        report=plan(self.package,self.baseline);stage(self.package,self.baseline,self.dest,report)
        self.assertTrue(verify_stage(self.package,self.baseline,self.dest,report)['verified'])
        self.write(self.dest,'backend/.env',b'unreviewed config')
        self.assertRaises(ValueError,verify_stage,self.package,self.baseline,self.dest,report)
    def test_verify_reject_self_edited_receipt_and_source(self):
        report=plan(self.package,self.baseline);stage(self.package,self.baseline,self.dest,report)
        self.write(self.dest,'backend/sample.py',b'altered')
        receipt=json.loads((self.dest/'STAGE_RECEIPT_056.json').read_text())
        receipt['files']['backend/sample.py']=digest(b'altered')
        self.write(self.dest,'STAGE_RECEIPT_056.json',json.dumps(receipt).encode())
        self.assertRaises(ValueError,verify_stage,self.package,self.baseline,self.dest,report)
    def test_verify_reject_linked_extra_directory(self):
        report=plan(self.package,self.baseline);stage(self.package,self.baseline,self.dest,report)
        try:(self.dest/'extra').symlink_to(self.baseline,target_is_directory=True)
        except (OSError,NotImplementedError):self.skipTest('symlink unavailable')
        self.assertRaises(ValueError,verify_stage,self.package,self.baseline,self.dest,report)
    def test_missing_and_changed_assets(self):
        old=plan(self.package,self.baseline);(self.baseline/FIXED[0]).unlink();self.assertFalse(plan(self.package,self.baseline)['stage_eligible']);self.assertRaises(ValueError,stage,self.package,self.baseline,self.dest,old);self.assertFalse(self.dest.exists())
    def test_unknown_baseline(self):
        self.write(self.baseline,'backend/sample.py',b'local edit');self.assertEqual(plan(self.package,self.baseline)['matches'],[])
    def test_line_endings_and_collision(self):
        self.write(self.baseline,'backend/sample.py',b'old\r\n');self.assertEqual(plan(self.package,self.baseline)['matches'],['055NF']);self.write(self.baseline,'mobile/pubspec.lock',b'local edit');self.assertEqual(plan(self.package,self.baseline)['matches'],[])
    def test_manifest_tampering(self):
        self.write(self.package,'source/backend/sample.py',b'altered');self.assertRaises(ValueError,plan,self.package,self.baseline)
    def test_existing_or_nested_destination(self):
        report=plan(self.package,self.baseline);self.assertRaises(ValueError,stage,self.package,self.baseline,self.baseline/'stage',report);self.dest.mkdir();self.assertRaises(ValueError,stage,self.package,self.baseline,self.dest,report)
    def test_linked_asset(self):
        p=self.baseline/FIXED[0];p.unlink()
        try:p.symlink_to(self.baseline/FIXED[1])
        except (OSError,NotImplementedError):self.skipTest('symlink unavailable')
        self.assertRaises(ValueError,plan,self.package,self.baseline)

if __name__=='__main__':unittest.main()
