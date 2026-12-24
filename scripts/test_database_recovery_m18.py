from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from database_recovery_m18 import integrity, inventory, sqlite_backup, compare_preservation, rehearse


class DatabaseRecoveryM18Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'source.sqlite3'
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('CREATE TABLE accounts_studentuser(id TEXT PRIMARY KEY, email TEXT UNIQUE)')
            db.execute('CREATE TABLE accounts_studentwithdrawalm01(id INTEGER PRIMARY KEY, amount_kobo INTEGER, state TEXT)')
            db.execute('CREATE TABLE sample_child(id INTEGER PRIMARY KEY, parent_id TEXT REFERENCES accounts_studentuser(id))')
            db.execute("INSERT INTO accounts_studentuser VALUES('u1','synthetic@example.test')")
            db.execute("INSERT INTO accounts_studentwithdrawalm01 VALUES(1,100000,'requested')")
            db.execute("INSERT INTO sample_child VALUES(1,'u1')")

    def test_backup_isolated_and_integrity_passes(self):
        original = self.source.read_bytes()
        backup = sqlite_backup(self.source, self.root / 'backup.sqlite3')
        self.assertEqual(integrity(backup)['quick_check'], 'ok')
        self.assertEqual(self.source.read_bytes(), original)
        self.assertNotEqual(backup, self.source)

    def test_original_rows_and_financial_rows_must_survive(self):
        before = inventory(self.source)
        after_path = sqlite_backup(self.source, self.root / 'after.sqlite3')
        after = inventory(after_path)
        result = compare_preservation(before, after)
        self.assertTrue(result['preservation_passed'])

    def test_financial_record_mutation_is_rejected(self):
        before = inventory(self.source)
        after_path = sqlite_backup(self.source, self.root / 'after.sqlite3')
        with closing(sqlite3.connect(after_path)) as db, db:
            db.execute("UPDATE accounts_studentwithdrawalm01 SET amount_kobo=90000 WHERE id=1")
        after = inventory(after_path)
        result = compare_preservation(before, after)
        self.assertFalse(result['preservation_passed'])
        self.assertTrue(any(x.startswith('protected_financial_') for x in result['blockers']))

    def test_added_columns_do_not_invalidate_preserved_rows(self):
        before = inventory(self.source)
        after_path = sqlite_backup(self.source, self.root / 'after.sqlite3')
        with closing(sqlite3.connect(after_path)) as db, db:
            db.execute("ALTER TABLE accounts_studentwithdrawalm01 ADD COLUMN minimum_kobo_at_request INTEGER DEFAULT 100000")
        self.assertTrue(compare_preservation(before, inventory(after_path, projection=before))['preservation_passed'])
        with closing(sqlite3.connect(after_path)) as db, db:
            db.execute("UPDATE accounts_studentwithdrawalm01 SET amount_kobo=90000 WHERE id=1")
        self.assertFalse(compare_preservation(before, inventory(after_path, projection=before))['preservation_passed'])

    def test_deleted_original_record_is_rejected(self):
        before = inventory(self.source)
        after_path = sqlite_backup(self.source, self.root / 'after.sqlite3')
        with closing(sqlite3.connect(after_path)) as db, db:
            db.execute("DELETE FROM accounts_studentuser WHERE id='u1'")
        after = inventory(after_path)
        self.assertFalse(compare_preservation(before, after)['preservation_passed'])

    def test_corrupt_database_refused(self):
        bad = self.root / 'bad.sqlite3'; bad.write_bytes(b'not sqlite')
        with self.assertRaises((ValueError, sqlite3.Error)):
            integrity(bad)

    def test_full_readonly_snapshot_and_restore_rehearsal_without_migrations(self):
        original=self.source.read_bytes()
        report=rehearse(self.source,self.root,self.root/'evidence',run_migrations=False)
        self.assertTrue(report['restore']['passed'])
        self.assertFalse(report['live_database_modified'])
        self.assertFalse(report['installation_authorized'])
        self.assertEqual(report['source_database_sha256'],report['source_database_sha256_after'])
        self.assertEqual(report['source_data_version_before'],report['source_data_version_after'])
        self.assertEqual(self.source.read_bytes(),original)


if __name__ == '__main__':
    unittest.main()
