import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from collections import namedtuple
from native_preflight_m08 import probe

ROOT=Path(__file__).resolve().parents[1]

class NativePreflightTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.db=self.root/'local.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('create table parent(id integer primary key)')
            c.execute('create table child(id integer references parent(id))')
            c.execute('insert into parent values(1)')
    def test_good_database_unchanged(self):
        old=self.db.read_bytes();r=probe(self.db,{'workspace':self.root},dependencies=False)
        self.assertTrue(r['ready_for_native_validation']);self.assertFalse(r['installation_authorized']);self.assertEqual(self.db.read_bytes(),old)
    def test_foreign_key_failure(self):
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('insert into child values(2)')
        self.assertIn('SQLite foreign-key integrity check failed',probe(self.db,{},dependencies=False)['blockers'])
    def test_non_database_rejected(self):
        self.db.write_bytes(b'not sqlite');self.assertFalse(probe(self.db,{},dependencies=False)['ready_for_native_validation'])
    def test_missing_database_not_created(self):
        self.db.unlink();self.assertFalse(probe(self.db,{},dependencies=False)['ready_for_native_validation']);self.assertFalse(self.db.exists())
    def test_low_disk_reported(self):
        usage=namedtuple('Usage','total used free')(100,99,1)
        with patch('native_preflight_m08.shutil.disk_usage',return_value=usage):
            self.assertIn('Insufficient minimum free space: workspace',probe(self.db,{'workspace':self.root},dependencies=False)['blockers'])
    def test_missing_dependency_reported(self):
        with patch('native_preflight_m08.importlib.metadata.version',side_effect=ImportError):
            r=probe(self.db,{})
        self.assertFalse(r['ready_for_native_validation']);self.assertTrue(any('Django' in x for x in r['blockers']))
    def test_maintenance_order_and_runtime_identity(self):
        s=(ROOT/'scripts/Invoke-CampusWalk-ScopedValidation.ps1').read_text()
        self.assertLess(s.index('-ProfileOnly -ProbeDependencies'),s.index('-Action Pause'))
        self.assertLess(s.index('-Action Probe'),s.index('-Action Pause'))
        self.assertIn('-PythonPath $Python -LocalIP $Profile.IP -ProfileOnly',s)
        self.assertIn("'-PythonPath',$Python,'-LocalIP',$Profile.IP",s)
        self.assertIn('& $PSExe @validationArgs',s)
        self.assertLess(s.index('$PreflightLockSHA256='),s.index('-Action Pause'))
    def test_pinned_lock_copied_only_in_validation_stage(self):
        s=(ROOT/'scripts/Install-CampusWalk-05611B.ps1').read_text()
        self.assertIn('Copy-Item -LiteralPath $PackageMobile -Destination $probeMobile -Recurse',s)
        self.assertIn('Enforced Flutter resolution changed the packaged lock',s)
        self.assertIn('Live', (ROOT/'scripts/Install-CampusWalk-M08-Unified.ps1').read_text())
        self.assertIn('$LiveReleaseAuthorized=$false',(ROOT/'scripts/Install-CampusWalk-M08-Unified.ps1').read_text())
    def test_frozen_flutter_lock_never_resolved_without_enforcement(self):
        s=(ROOT/'scripts/Install-CampusWalk-05611B.ps1').read_text()
        self.assertNotIn("@('pub','get')",s)
        self.assertEqual(s.count("@('pub','get','--enforce-lockfile')"),2)
        self.assertIn('Packaged lock does not match the pinned preflight lock',s)
        self.assertIn('Flutter validation changed the packaged lock; no APK delivery.',s)
    def test_worker_probe_has_no_mutation(self):
        s=(ROOT/'scripts/CampusWalk-WorkerGuard056y.ps1').read_text().split("if ($Action -eq 'Probe')",1)[1].split("if ($Action -eq 'AssertPaused')",1)[0]
        for forbidden in ['Disable-ScheduledTask','Write-MaintenanceLock','Stop-Process','Set-ScheduledTask','WriteAllText']:
            self.assertNotIn(forbidden,s)

    def test_analysis_runs_before_maintenance(self):
        s=(ROOT/'scripts/Install-CampusWalk-05611B.ps1').read_text()
        self.assertLess(s.index("'Pre-maintenance Flutter static analysis'"),s.index('Pre-maintenance prerequisites failed:'))
        self.assertIn("@('analyze','--no-pub') $probeMobile",s)
        self.assertIn("@('analyze','--no-pub') $PackageMobile",s)
