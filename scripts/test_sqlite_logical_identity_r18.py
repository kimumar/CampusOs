from contextlib import closing
import sqlite3,tempfile,unittest,shutil
from pathlib import Path
from sqlite_logical_identity_r18 import identity,require_pre_restart_match
from m01_install_transaction import sha

class LogicalIdentityTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.a=Path(t.name)/'a.sqlite3';self.b=Path(t.name)/'b.sqlite3'
        with closing(sqlite3.connect(self.a)) as db, db:
            db.execute('CREATE TABLE student(id INTEGER PRIMARY KEY AUTOINCREMENT, money INTEGER, notes BLOB)')
            db.execute('INSERT INTO student(money,notes) VALUES(30000,?)',(b'abc',))
            db.execute('CREATE TABLE django_migrations(id INTEGER PRIMARY KEY, name TEXT)')
            db.execute("INSERT INTO django_migrations VALUES(1,'old')")
        shutil.copyfile(self.a,self.b)
    def change(self,sql):
        with closing(sqlite3.connect(self.b)) as db, db:db.execute(sql)
    def test_physical_rewrite(self):
        self.change('VACUUM');self.assertNotEqual(sha(self.a),sha(self.b));self.assertTrue(require_pre_restart_match(self.a,self.b))
    def test_financial_write(self):
        self.change('UPDATE student SET money=30100');self.assertRaises(RuntimeError,require_pre_restart_match,self.a,self.b)
    def test_migration_bookkeeping(self):
        self.change("UPDATE django_migrations SET name='new'");self.assertNotEqual(identity(self.a),identity(self.b))
    def test_sequence(self):
        self.change('UPDATE sqlite_sequence SET seq=9');self.assertNotEqual(identity(self.a),identity(self.b))
    def test_schema_change(self):
        self.change('CREATE INDEX money_idx ON student(money)');self.assertNotEqual(identity(self.a),identity(self.b))
    def test_typed_blob(self):
        self.change("UPDATE student SET notes='abc'");self.assertNotEqual(identity(self.a),identity(self.b))
    def test_user_version(self):
        self.change('PRAGMA user_version=2');self.assertNotEqual(identity(self.a),identity(self.b))
