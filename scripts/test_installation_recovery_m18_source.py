import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class InstallationRecoveryM18SourceTests(unittest.TestCase):
    def test_installer_runs_legacy_and_database_rehearsal_before_worker_pause(self):
        source=(ROOT/'scripts/Install-CampusWalk-M08-Unified.ps1').read_text()
        self.assertLess(source.index('release_gate_m18.py'),source.index('legacy_reconciliation_acceptance_m18.py'))
        self.assertLess(source.index('legacy_reconciliation_acceptance_m18.py'),source.index('database_recovery_m18.py'))
        self.assertLess(source.index('database_recovery_m18.py'),source.index('-Action Pause'))
        self.assertIn('No workers paused',source)

    def test_migration_runs_on_frozen_copy_and_preserves_financial_records(self):
        source=(ROOT/'scripts/database_recovery_m18.py').read_text()
        self.assertIn('src.backup(dst',source)
        self.assertIn('migrate_frozen',source)
        self.assertIn('PROTECTED_TABLES',source)
        self.assertIn('compare_preservation',source)
        self.assertIn('live_database_modified\': False',source)

    def test_native_release_requires_database_and_legacy_evidence(self):
        source=(ROOT/'scripts/release_gate_m18.py').read_text()
        self.assertIn('sqlite_database_recovery_rehearsal',source)
        self.assertIn('legacy_reconciliation_preflight',source)
        self.assertIn('windows_install_acceptance',source)
        self.assertIn('postgres_restore_rehearsal',source)

    def test_postgres_restore_wrapper_isolated_and_pinned(self):
        source=(ROOT/'scripts/Invoke-CampusWalk-Postgres-Restore-Rehearsal-M18.ps1').read_text()
        self.assertIn('CW_POSTGRES_REHEARSAL_IMAGE',source)
        self.assertIn('ExpectedCiphertextSHA256',source)
        self.assertIn('wsl.exe',source)
        self.assertNotIn('production_authorized=True',source)

if __name__=='__main__':unittest.main()
