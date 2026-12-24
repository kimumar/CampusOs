import tempfile, unittest, hashlib
from pathlib import Path
from postbuild_acceptance_m08 import compare_build_tree, unchanged_product, GENERATED, fresh_check

def digest(data):return hashlib.sha256(data).hexdigest()

class PostBuildTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()
        self.expected={p:digest(b'canonical') for p in GENERATED|{'mobile/pubspec.lock','backend/manage.py'}}
        for p in self.expected:
            f=self.root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'canonical')
    def test_only_four_exact_generated_paths_allowed(self):
        for p in GENERATED:(self.root/p).write_bytes(b'generated')
        self.assertEqual(set(compare_build_tree(self.root,self.expected)),GENERATED)
    def test_lock_and_product_drift_refused(self):
        for p in ('mobile/pubspec.lock','backend/manage.py'):
            f=self.root/p;f.write_bytes(b'changed')
            with self.assertRaises(ValueError):compare_build_tree(self.root,self.expected)
            f.write_bytes(b'canonical')
    def test_missing_generated_not_ignored(self):
        (self.root/next(iter(GENERATED))).unlink()
        with self.assertRaises(ValueError):compare_build_tree(self.root,self.expected)
    def test_prior_exact_generated_pins(self):
        exact={p:digest(b'canonical') for p in GENERATED};compare_build_tree(self.root,self.expected,exact_generated=exact)
        (self.root/next(iter(GENERATED))).write_bytes(b'changed')
        with self.assertRaises(ValueError):compare_build_tree(self.root,self.expected,exact_generated=exact)
    def test_reuse_product_unchanged(self):
        old={'backend/manage.py':'a','scripts/Invoke-CampusWalk-M08.ps1':'b'}
        unchanged_product(old,{**old,'scripts/Invoke-CampusWalk-M08.ps1':'c'})
        for new in ({**old,'backend/manage.py':'c'},{'backend/manage.py':'a'},{**old,'mobile/new.dart':'c'}):
            with self.assertRaises(ValueError):unchanged_product(old,new)
    def test_manifest_drift_refused(self):
        import json
        pkg=self.root/'pristine';pkg.mkdir()
        for name in ('BASELINE_SOURCE_SHA256.json','CANDIDATE_SOURCE_SHA256.json','PACKAGE_CONTENT_SHA256.json','PATCH_MANIFEST.json'):
            raw=json.dumps(self.expected);(pkg/name).write_text(raw);(self.root/name).write_text(raw)
        fresh_check(pkg,self.root)
        (self.root/'CANDIDATE_SOURCE_SHA256.json').write_text('{}')
        with self.assertRaises(ValueError):fresh_check(pkg,self.root)

    def test_exact_prior_run_reuse_and_refusal(self):
        import datetime as dt, json
        from unittest.mock import patch
        import postbuild_acceptance_m08 as h
        local=self.root/'local';old=local/'CampusWalk-M08-Validation'/h.OLD_STAGE
        previous=local/h.OLD_RUN; pristine=previous/'package';pkg=self.root/'new';run=self.root/'run'
        for root in (old,pristine,pkg,run):root.mkdir(parents=True)
        for root in (old,pristine,pkg):
            for path in self.expected:
                f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'canonical')
            (root/'CANDIDATE_SOURCE_SHA256.json').write_text(json.dumps(self.expected))
            (root/'BASELINE_SOURCE_SHA256.json').write_text('{}')
            (root/'PACKAGE_CONTENT_SHA256.json').write_text('{}')
        for p in GENERATED:(old/p).write_bytes(b'generated')
        native=previous/('CampusWalk_05612A_Native_'+h.STAMP+'.txt');native.write_bytes(b'owner-reviewed native report')
        (previous/('CampusWalk_05612A_Validation_'+h.STAMP+'.txt')).write_text('PASS: Debug APK built and verified against existing APK. Version code 2.\nVALIDATE ONLY PASSED: no live source change or APK delivery.\nEnd time: 20261207114250')
        for root in (run,previous):
            (root/'lan-plan.json').write_text(json.dumps({'new_ip':'192.168.1.2'}))
            for name in ('lan-original.private.json','lan-candidate.private.json'):(root/name).write_bytes(b'private fixture')
        apk=old/h.APK_PATH;apk.parent.mkdir(parents=True,exist_ok=True);apk.write_bytes(b'a'*1048576)
        epoch=dt.datetime(2026,12,7,11,42,50).timestamp()
        with patch.multiple(h,OLD_PACKAGE=digest((old/'PACKAGE_CONTENT_SHA256.json').read_bytes()),OLD_CANDIDATE=digest((old/'CANDIDATE_SOURCE_SHA256.json').read_bytes()),OLD_NATIVE=digest(native.read_bytes()),OLD_APK=digest(apk.read_bytes()),OLD_GENERATED={p:digest(b'generated') for p in GENERATED}):
            args=(pkg,run,local,'192.168.1.2',digest((run/'lan-plan.json').read_bytes()))
            self.assertEqual(h.reuse_check(*args,now=epoch+60)['validated_epoch'],int(epoch))
            with self.assertRaises(ValueError):h.reuse_check(*args,now=epoch+7201)
            (previous/'lan-plan.json').write_text('{}')
            with self.assertRaises(ValueError):h.reuse_check(*args,now=epoch+60)
            (previous/'lan-plan.json').write_bytes((run/'lan-plan.json').read_bytes())
            apk.write_bytes(b'b'*1048576)
            with self.assertRaises(ValueError):h.reuse_check(*args,now=epoch+60)
