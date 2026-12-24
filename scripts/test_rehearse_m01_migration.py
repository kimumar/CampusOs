import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from rehearse_m01_migration import sqlite_copy,snapshot

class MigrationSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.src=self.root/'source.sqlite3';self.dst=self.root/'copy.sqlite3'
        with closing(sqlite3.connect(self.src)) as db, db:
            db.execute('CREATE TABLE payments (id INTEGER PRIMARY KEY,amount INTEGER,reference TEXT)')
            db.executemany('INSERT INTO payments VALUES (?,?,?)',[(1,300,'one'),(2,1000,'two')])
    def test_snapshot_and_copy_preserve_data(self):
        before=snapshot(self.src);sqlite_copy(self.src,self.dst);self.assertEqual(snapshot(self.dst),before)
        with closing(sqlite3.connect(self.dst)) as db, db:db.execute("ALTER TABLE payments ADD COLUMN state TEXT DEFAULT 'unresolved'")
        self.assertEqual(snapshot(self.dst,before),before);self.assertEqual(snapshot(self.src),before)
    def test_detect_changed_value(self):
        before=snapshot(self.src);sqlite_copy(self.src,self.dst)
        with closing(sqlite3.connect(self.dst)) as db, db:db.execute('UPDATE payments SET amount=900 WHERE id=1')
        self.assertNotEqual(snapshot(self.dst,before),before)
    def test_detect_missing_row(self):
        before=snapshot(self.src);sqlite_copy(self.src,self.dst)
        with closing(sqlite3.connect(self.dst)) as db, db:db.execute('DELETE FROM payments WHERE id=1')
        self.assertNotEqual(snapshot(self.dst,before),before)
    def test_refuse_overwrite(self):
        sqlite_copy(self.src,self.dst)
        with self.assertRaises(ValueError):sqlite_copy(self.src,self.dst)
    def test_detect_dropped_table(self):
        before=snapshot(self.src);sqlite_copy(self.src,self.dst)
        with closing(sqlite3.connect(self.dst)) as db, db:db.execute('DROP TABLE payments')
        with self.assertRaises(ValueError):snapshot(self.dst,before)
    def test_forward_allows_added_tables_only(self):
        before=snapshot(self.src);sqlite_copy(self.src,self.dst)
        with closing(sqlite3.connect(self.dst)) as db, db:db.execute('CREATE TABLE withdrawals(id INTEGER PRIMARY KEY)')
        self.assertEqual(snapshot(self.dst,before,allow_added=True),before)
        with self.assertRaises(ValueError):snapshot(self.dst,before)

    def test_disposable_integration(self):
        from rehearse_m01_migration import disposable_transaction_rehearsal
        from m01_install_transaction import sha
        import json
        target=self.root/'target';target.mkdir();pkg=self.root/'package';pkg.mkdir();work=self.root/'rehearsal';work.mkdir()
        (target/'one.py').write_text('old');(pkg/'one.py').write_text('new');(pkg/'two.py').write_text('added')
        (pkg/'BASELINE_SOURCE_SHA256.json').write_text(json.dumps({'one.py':sha(target/'one.py')}))
        (pkg/'CANDIDATE_SOURCE_SHA256.json').write_text(json.dumps({n:sha(pkg/n) for n in ('one.py','two.py')}))
        sqlite_copy(self.src,self.dst)
        with closing(sqlite3.connect(self.dst)) as db, db:db.execute('CREATE TABLE new_feature(id INTEGER)')
        self.assertTrue(disposable_transaction_rehearsal(target,pkg,work,self.src,self.dst))
        self.assertEqual((target/'one.py').read_text(),'old');self.assertFalse((target/'two.py').exists())


class OriginalMigrationIdentityR21Tests(unittest.TestCase):
    def test_primary_key_redefinition_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/'a.sqlite3';b=Path(tmp)/'b.sqlite3'
            for p,ddl in ((a,'CREATE TABLE t(id INTEGER PRIMARY KEY,v TEXT)'),(b,'CREATE TABLE t(id INTEGER,v TEXT PRIMARY KEY)')):
                with closing(sqlite3.connect(p)) as db,db:
                    db.execute(ddl);db.execute("INSERT INTO t VALUES(1,'x')")
            with self.assertRaisesRegex(ValueError,'primary key'):snapshot(b,snapshot(a),allow_added=True)
    def test_migration_record_id_and_timestamp_preservation(self):
        from rehearse_m08_to_r14 import migration_records,require_original_migration_records
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/'a.sqlite3'
            with closing(sqlite3.connect(a)) as db,db:
                db.execute('CREATE TABLE django_migrations(id INTEGER PRIMARY KEY,app TEXT,name TEXT,applied TEXT)')
                db.execute("INSERT INTO django_migrations VALUES(1,'accounts','old','2026-12-01')")
            before=migration_records(a)
            with closing(sqlite3.connect(a)) as db,db:db.execute("INSERT INTO django_migrations VALUES(2,'accounts','new','2026-12-08')")
            self.assertTrue(require_original_migration_records(before,migration_records(a)))
            with closing(sqlite3.connect(a)) as db,db:db.execute("UPDATE django_migrations SET applied='changed' WHERE id=1")
            with self.assertRaisesRegex(ValueError,'identity changed'):require_original_migration_records(before,migration_records(a))
