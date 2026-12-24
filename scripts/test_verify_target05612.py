import hashlib
import tempfile
import unittest
from pathlib import Path
from verify_target05612 import read_manifest, validate_manifest, verify

class TargetVerifierTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'backend' / 'sample.py'
        self.path.parent.mkdir()
        self.path.write_bytes(b'original')
        self.digest = hashlib.sha256(b'original').hexdigest()
        self.manifest = {'backend/sample.py': self.digest}

    def make_link(self, path, target, **kwargs):
        try:
            path.symlink_to(target, **kwargs)
        except OSError as exc:
            if getattr(exc, 'winerror', None) == 1314:
                self.skipTest('Windows symlink privilege unavailable; link fixture not executed')
            raise

    def test_match_and_no_install_authority(self):
        report = verify(self.root, self.manifest)
        self.assertTrue(report['expected_paths_match'])
        self.assertFalse(report['live_install_authorized'])
        self.assertFalse(report['unexpected_source_inventory_checked'])

    def test_changed_and_missing(self):
        self.path.write_bytes(b'changed')
        self.assertEqual(verify(self.root, self.manifest)['findings'][0]['reason'], 'hash_mismatch')
        self.path.unlink()
        self.assertEqual(verify(self.root, self.manifest)['findings'][0]['reason'], 'missing')

    def test_symlink_rejected_even_when_content_matches(self):
        target = self.root / 'elsewhere'
        self.path.rename(target)
        self.make_link(self.path,target)
        self.assertEqual(verify(self.root, self.manifest)['findings'][0]['reason'], 'unsafe_or_unreadable')

    def test_unsafe_names_and_case_collisions(self):
        for name in ('../a', '/a', 'C:/a', 'a\\b', 'a//b', 'aux.txt', 'a.', 'a:b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_manifest({name: self.digest})
        with self.assertRaises(ValueError):
            validate_manifest({'a': self.digest, 'A': self.digest})

    def test_duplicate_json_key_rejected(self):
        manifest = self.root / 'test.json'
        manifest.write_text('{"a":"'+self.digest+'","a":"'+self.digest+'"}')
        with self.assertRaises(ValueError):
            read_manifest(manifest)

    def test_generated_windows_flutter_plugin_links_are_not_traversed(self):
        generated = self.root / 'mobile/windows/flutter/ephemeral/.plugin_symlinks'
        generated.mkdir(parents=True)
        outside = self.root.parent / (self.root.name + '-plugin')
        outside.mkdir()
        self.addCleanup(outside.rmdir)
        self.make_link(generated / 'jni',outside,target_is_directory=True)
        (generated.parent / 'generated_config.cmake').write_text('generated')
        self.assertTrue(verify(self.root, self.manifest, strict_inventory=True)['expected_paths_match'])

    def test_ephemeral_directory_itself_cannot_be_a_link(self):
        flutter = self.root / 'mobile/windows/flutter'
        flutter.mkdir(parents=True)
        self.make_link(flutter / 'ephemeral',self.path.parent,target_is_directory=True)
        report = verify(self.root, self.manifest, strict_inventory=True)
        self.assertIn({'path':'mobile/windows/flutter/ephemeral','reason':'unsafe_inventory_link'}, report['findings'])

    def test_manifest_owned_ephemeral_file_still_checked(self):
        generated = self.root / 'mobile/windows/flutter/ephemeral'
        generated.mkdir(parents=True)
        p = generated / 'owned.cmake'
        p.write_bytes(b'changed')
        manifest = {**self.manifest, 'mobile/windows/flutter/ephemeral/owned.cmake': self.digest}
        self.assertFalse(verify(self.root, manifest, strict_inventory=True)['expected_paths_match'])

    def test_real_source_link_and_unknown_file_still_rejected(self):
        self.make_link(self.path.parent / 'linked.py',self.path)
        (self.path.parent / 'unexpected.py').write_text('unexpected')
        report = verify(self.root, self.manifest, strict_inventory=True)
        self.assertEqual({f['reason'] for f in report['findings']},
                         {'unsafe_inventory_file', 'unexpected_file_review_required'})

    def test_flutter_ephemeral_files_all_platforms_in_one_scan(self):
        for relative in ('mobile/windows/flutter/ephemeral', 'mobile/linux/flutter/ephemeral',
                         'mobile/ios/Flutter/ephemeral', 'mobile/macos/Flutter/ephemeral'):
            folder = self.root / relative
            package = folder / 'Packages/FlutterGeneratedPluginSwiftPackage/Sources/FlutterGeneratedPluginSwiftPackage'
            package.mkdir(parents=True)
            (package.parent.parent / 'Package.swift').write_text('generated package')
            (package / 'FlutterGeneratedPluginSwiftPackage.swift').write_text('generated swift')
            (folder / 'flutter_export_environment.sh').write_text('generated env')
            (folder / 'flutter_native_integration.env').write_text('generated native env')
            links = folder / '.plugin_symlinks'
            links.mkdir()
            self.make_link(links / 'plugin',self.path.parent,target_is_directory=True)
        report = verify(self.root, self.manifest, strict_inventory=True)
        self.assertTrue(report['expected_paths_match'], report)
        self.assertEqual(len(report['excluded_generated_runtime_directories']), 4)

    def test_other_exact_platform_build_artifacts(self):
        from verify_target05612 import RUNTIME_DIRS, RUNTIME_FILES
        for relative in sorted(RUNTIME_DIRS):
            d = self.root / relative
            d.mkdir(parents=True, exist_ok=True)
            (d / 'generated.bin').write_bytes(b'generated')
        for relative in RUNTIME_FILES:
            p = self.root / relative
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'local')
        self.assertTrue(verify(self.root, self.manifest, strict_inventory=True)['expected_paths_match'])

    def test_generated_lookalikes_and_real_platform_source_rejected(self):
        for relative in ('mobile/macos/Flutter/ephemeral-extra/unknown.swift',
                         'mobile/ios/Flutter/unknown.swift', 'mobile/linux/flutter/main.cc',
                         'mobile/android/app/src/main/unknown.kt', 'backend/ephemeral/file.py'):
            p = self.root / relative
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('unknown')
        report = verify(self.root, self.manifest, strict_inventory=True)
        self.assertEqual(len(report['findings']), 5)
        self.assertEqual({f['reason'] for f in report['findings']}, {'unexpected_file_review_required'})

    def test_all_platform_ephemeral_roots_reject_symlinks(self):
        for relative in ('mobile/windows/flutter/ephemeral', 'mobile/linux/flutter/ephemeral',
                         'mobile/ios/Flutter/ephemeral', 'mobile/macos/Flutter/ephemeral'):
            p = self.root / relative
            p.parent.mkdir(parents=True, exist_ok=True)
            self.make_link(p,self.path.parent,target_is_directory=True)
        report = verify(self.root, self.manifest, strict_inventory=True)
        self.assertEqual(len(report['findings']), 4)
        self.assertEqual({f['reason'] for f in report['findings']}, {'unsafe_inventory_link'})

    def test_manifest_owned_generated_file_not_hidden_and_siblings_reported(self):
        p = self.root / 'mobile/macos/Flutter/ephemeral/owned.swift'
        p.parent.mkdir(parents=True)
        p.write_bytes(b'original')
        (p.parent / 'unknown.swift').write_text('unknown')
        manifest = {**self.manifest, p.relative_to(self.root).as_posix():self.digest}
        report = verify(self.root, manifest, strict_inventory=True)
        self.assertEqual(report['matched_paths'], 2)
        self.assertEqual(report['findings'], [{'path':'mobile/macos/Flutter/ephemeral/unknown.swift','reason':'unexpected_file_review_required'}])
        p.write_bytes(b'changed')
        self.assertIn('hash_mismatch', {f['reason'] for f in verify(self.root, manifest, strict_inventory=True)['findings']})

    def test_inventory_walk_error_is_fatal(self):
        from unittest.mock import patch
        def broken_walk(root, **kwargs):
            kwargs['onerror'](PermissionError(13, 'denied', str(root / 'mobile')))
            return iter(())
        with patch('verify_target05612.os.walk', broken_walk):
            report = verify(self.root, self.manifest, strict_inventory=True)
        self.assertEqual(report['findings'], [{'path':'mobile','reason':'inventory_scan_failed'}])

    def test_handle_to_handle_avoids_cross_api_stat_mismatch(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from verify_target05612 import _stable_digest
        original = Path.lstat
        def alternate_metadata(path):
            st = original(path)
            return SimpleNamespace(st_mode=st.st_mode, st_file_attributes=getattr(st,'st_file_attributes',0),
                st_dev=0, st_ino=0, st_size=st.st_size, st_mtime_ns=st.st_mtime_ns, st_ctime_ns=0)
        with patch.object(Path, 'lstat', alternate_metadata):
            self.assertEqual(_stable_digest(self.root,'backend/sample.py'), self.digest)

    def test_handle_identity_change_still_rejected(self):
        from verify_target05612 import _stable_digest
        signatures=iter([(1,2,3),(1,2,3),(1,9,3)])
        with self.assertRaisesRegex(ValueError,'File changed'):
            _stable_digest(self.root,'backend/sample.py',signature=lambda f:next(signatures))

    def test_mutation_during_read_still_rejected(self):
        from verify_target05612 import _stable_digest
        signatures=iter([(1,2,3),(1,2,4)])
        with self.assertRaisesRegex(ValueError,'File changed'):
            _stable_digest(self.root,'backend/sample.py',signature=lambda f:next(signatures))

    def test_native_windows_handle_hash_and_write_exclusion(self):
        import os
        from verify_target05612 import _windows_read_locked, _windows_signature, _stable_digest
        if os.name != 'nt': self.skipTest('Actual Windows file handles required')
        self.assertEqual(_stable_digest(self.root,'backend/sample.py'), self.digest)
        with _windows_read_locked(self.path) as file:
            self.assertTrue(_windows_signature(file))
            with self.assertRaises(OSError):
                with self.path.open('wb') as writer: writer.write(b'bad')
        self.assertEqual(self.path.read_bytes(),b'original')

    def test_legacy_additions_match_history_or_candidate_only_in_validation(self):
        legacy = self.root/'deploy048/Dockerfile'; legacy.parent.mkdir(); legacy.write_bytes(b'old')
        prior = hashlib.sha256(b'old').hexdigest(); new = hashlib.sha256(b'new').hexdigest()
        policy = ({'historical_addition_hashes':{'deploy048/Dockerfile':[prior]},'reviewed_legacy_paths':{}},
                  {'deploy048/Dockerfile':new,**self.manifest})
        for contents in (b'old',b'new'):
            legacy.write_bytes(contents)
            report=verify(self.root,self.manifest,strict_inventory=True,validation_policy=policy)
            self.assertTrue(report['expected_paths_match'],report)
            self.assertFalse(report['live_install_authorized'])
            self.assertEqual(len(report['legacy_files_requiring_live_reconciliation']),1)
            self.assertFalse(verify(self.root,self.manifest,strict_inventory=True)['expected_paths_match'])
        legacy.write_bytes(b'unreviewed')
        self.assertEqual(verify(self.root,self.manifest,strict_inventory=True,validation_policy=policy)['findings'][0]['reason'],'legacy_addition_hash_conflict')

    def test_exact_legacy_path_never_allows_unknown_neighbor_or_symlink(self):
        legacy = self.root/'deploy/campus-gigs/campus-gigs.service'; legacy.parent.mkdir(parents=True); legacy.write_text('local')
        key=legacy.relative_to(self.root).as_posix()
        policy=({'historical_addition_hashes':{},'reviewed_legacy_paths':{key:[]}},self.manifest)
        report=verify(self.root,self.manifest,strict_inventory=True,validation_policy=policy)
        self.assertTrue(report['expected_paths_match'],report)
        self.assertTrue(report['legacy_files_requiring_live_reconciliation'][0]['live_reconciliation_required'])
        (legacy.parent/'unknown.service').write_text('unknown')
        self.assertFalse(verify(self.root,self.manifest,strict_inventory=True,validation_policy=policy)['expected_paths_match'])

    def test_named_log_files_and_backup_roots_do_not_hide_unknown_source(self):
        logs=self.root/'logs';logs.mkdir()
        (logs/'campuswalk_autopilot_20261206_224202_736010.log').write_text('runtime')
        (logs/'gigs_daily_20261204_211615.log').write_text('runtime')
        backup=self.root/'.campusos_backups';backup.mkdir();(backup/'old.py').write_text('backup')
        self.assertTrue(verify(self.root,self.manifest,strict_inventory=True)['expected_paths_match'])
        (logs/'unknown.py').write_text('unexpected')
        self.assertFalse(verify(self.root,self.manifest,strict_inventory=True)['expected_paths_match'])

    def test_policy_requires_strict_inventory(self):
        with self.assertRaises(ValueError):
            verify(self.root,self.manifest,validation_policy=({},{}))

    def test_observed_conflicts_are_validation_only_and_pin_exact_bytes(self):
        names = ('deploy048/.env.production.example', 'deploy048/deploy.sh')
        prior = hashlib.sha256(b'old').hexdigest()
        candidate = hashlib.sha256(b'new').hexdigest()
        observed = hashlib.sha256(b'local-conflict').hexdigest()
        policy = ({'historical_addition_hashes':{n:[prior] for n in names},
                   'reviewed_legacy_paths':{},
                   'observed_local_addition_hashes_validation_only':{n:observed for n in names}},
                  {**self.manifest, **{n:candidate for n in names}})
        for n in names:
            p = self.root/n; p.parent.mkdir(exist_ok=True); p.write_bytes(b'local-conflict')
        report=verify(self.root,self.manifest,strict_inventory=True,validation_policy=policy)
        self.assertTrue(report['expected_paths_match'],report)
        self.assertFalse(report['live_install_authorized'])
        records=report['legacy_files_requiring_live_reconciliation']
        self.assertEqual(len(records),2)
        self.assertTrue(all(not x['content_reviewed'] and x['live_reconciliation_required'] for x in records))
        self.assertFalse(verify(self.root,self.manifest,strict_inventory=True)['expected_paths_match'])
        (self.root/names[0]).write_bytes(b'new-local-conflict')
        report=verify(self.root,self.manifest,strict_inventory=True,validation_policy=policy)
        self.assertEqual(report['findings'][0]['reason'],'legacy_addition_hash_conflict')
        self.assertEqual((self.root/names[1]).read_bytes(),b'local-conflict')

    def test_observed_policy_does_not_permit_other_addition(self):
        n='deploy048/Dockerfile'; p=self.root/n; p.parent.mkdir(); p.write_bytes(b'local')
        digest=lambda b:hashlib.sha256(b).hexdigest()
        policy=({'historical_addition_hashes':{n:[digest(b'old')]},'reviewed_legacy_paths':{},
                 'observed_local_addition_hashes_validation_only':{n:digest(b'local')}},
                {**self.manifest,n:digest(b'new')})
        self.assertEqual(verify(self.root,self.manifest,strict_inventory=True,validation_policy=policy)['findings'][0]['reason'],'legacy_addition_hash_conflict')
