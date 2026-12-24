import os,sqlite3,tempfile,unittest
from contextlib import closing
from pathlib import Path
from exclusive_sqlite_m08 import LockedSQLite,windows_exclusive_database,retry_windows_create
from m01_install_transaction import OfflineTransaction,sha

class LockedCutoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.target=self.root/'target';self.target.mkdir();self.pkg=self.root/'pkg';self.pkg.mkdir()
        (self.target/'a.py').write_text('old');(self.pkg/'a.py').write_text('new')
        self.db=self.target/'db.sqlite3';self.staged=self.root/'staged.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('create table data(id int)');c.execute('insert into data values(9)')
        self.staged.write_bytes(self.db.read_bytes())
        with closing(sqlite3.connect(self.staged)) as c,c:c.execute('create table feature(id int)')
        self.old=sha(self.db);self.new=sha(self.staged)
    def transaction(self,locked):
        return OfflineTransaction(self.target,self.pkg,self.root/'backup','db.sqlite3',{'a.py':sha(self.target/'a.py')},{'a.py':sha(self.pkg/'a.py')},lambda:True,locked_db=locked)
    def test_handle_backed_commit_disposable(self):
        # Ordinary handle on a private fixture tests transaction logic, not OS exclusion.
        with self.db.open('r+b',buffering=0) as f:
            locked=LockedSQLite(self.db,f);tx=self.transaction(locked);tx.prepare(self.staged);tx.commit(lambda:True)
            self.assertEqual(locked.digest(),self.new);self.assertEqual(tx.load()['phase'],'committed')
    def test_handle_backed_rollback_disposable(self):
        with self.db.open('r+b',buffering=0) as f:
            locked=LockedSQLite(self.db,f);tx=self.transaction(locked);tx.prepare(self.staged)
            with self.assertRaises(RuntimeError):tx.commit(lambda:False)
            self.assertEqual(locked.digest(),self.old);self.assertEqual((self.target/'a.py').read_text(),'old');self.assertEqual(tx.load()['phase'],'rolled_back')
    def test_sidecar_refuses(self):
        with self.db.open('r+b',buffering=0) as f:
            locked=LockedSQLite(self.db,f);Path(str(self.db)+'-wal').touch()
            with self.assertRaises(RuntimeError):locked.digest()
    def test_lost_handle_refuses(self):
        with self.db.open('r+b',buffering=0) as f:locked=LockedSQLite(self.db,f)
        with self.assertRaises(RuntimeError):locked.digest()
    def test_windows_sharing_violation_retries_then_succeeds(self):
        clock=[0.0];calls=[0];sleeps=[]
        def create():
            calls[0]+=1
            return 'HANDLE' if calls[0]==3 else None
        def sleep(n):
            sleeps.append(n);clock[0]+=n
        result=retry_windows_create(create,lambda:32,timeout_seconds=2,retry_interval_seconds=0.5,
            clock=lambda:clock[0],sleep=sleep)
        self.assertEqual(result,'HANDLE');self.assertEqual(calls[0],3);self.assertEqual(sleeps,[0.5,0.5])
    def test_windows_sharing_violation_timeout_is_fail_closed(self):
        clock=[0.0]
        def sleep(n):clock[0]+=n
        with self.assertRaises(TimeoutError):
            retry_windows_create(lambda:None,lambda:32,timeout_seconds=1,retry_interval_seconds=0.5,
                clock=lambda:clock[0],sleep=sleep)
    def test_nonsharing_windows_error_fails_immediately(self):
        with self.assertRaises(OSError):
            retry_windows_create(lambda:None,lambda:5,timeout_seconds=30,sleep=lambda _:None)
    @unittest.skipUnless(os.name=='nt','Windows no-share handle runtime required')
    def test_windows_denies_second_open_and_restores(self):
        with windows_exclusive_database(self.db) as locked:
            with self.assertRaises(OSError):self.db.open('rb')
            self.assertEqual(locked.digest(),self.old)
        self.assertEqual(sha(self.db),self.old)
