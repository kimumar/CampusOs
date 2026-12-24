import tempfile,unittest,sqlite3
from pathlib import Path
from contextlib import contextmanager,closing
from cutover_m08 import coordinate,LIVE_RELEASE_AUTHORIZED
from exclusive_sqlite_m08 import LockedSQLite
from m01_install_transaction import sha
class UnifiedCutover(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.target=self.root/'target';self.pkg=self.root/'package';self.target.mkdir();self.pkg.mkdir();(self.target/'source.py').write_text('old');(self.pkg/'source.py').write_text('new');self.db=self.target/'db.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('create table old(id int)');c.execute('insert into old values(5)')
        self.old=sha(self.db);self.base={'source.py':sha(self.target/'source.py')};self.candidate={'source.py':sha(self.pkg/'source.py')};self.held=False
    @contextmanager
    def lock(self,path):
        with path.open('r+b',buffering=0) as stream:
            self.held=True
            try:yield LockedSQLite(path,stream)
            finally:self.held=False
    def migrate(self,copy,work):
        self.assertTrue(self.held);self.assertNotEqual(copy,self.db);self.assertEqual(sha(copy),self.old)
        with closing(sqlite3.connect(copy)) as c,c:c.execute('create table new(id int)')
    def run_cutover(self,accept,guard=lambda:True,migrate=None):return coordinate(self.target,self.pkg,self.root/'backup','db.sqlite3',self.base,self.candidate,guard,self.lock,migrate or self.migrate,accept)
    def test_frozen_migrate_and_commit(self):
        self.assertEqual(self.run_cutover(lambda:self.held)['phase'],'committed');self.assertFalse(self.held);self.assertEqual((self.target/'source.py').read_text(),'new')
        with closing(sqlite3.connect(self.db)) as c:self.assertEqual(c.execute('select id from old').fetchone(),(5,))
    def test_rollback_before_handle_release(self):
        with self.assertRaises(RuntimeError):self.run_cutover(lambda:False)
        self.assertEqual(sha(self.db),self.old);self.assertEqual((self.target/'source.py').read_text(),'old')
    def test_guard_failure_before_lock(self):
        with self.assertRaises(RuntimeError):self.run_cutover(lambda:True,lambda:False)
        self.assertEqual(sha(self.db),self.old)
    def test_failed_migration_does_not_touch_original(self):
        def bad(copy,work):raise RuntimeError('migration failed')
        with self.assertRaises(RuntimeError):self.run_cutover(lambda:True,migrate=bad)
        self.assertEqual(sha(self.db),self.old);self.assertFalse((self.root/'backup').exists())
    def test_live_release_remains_gated(self):self.assertFalse(LIVE_RELEASE_AUTHORIZED)
