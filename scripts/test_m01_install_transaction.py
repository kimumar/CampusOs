import tempfile, unittest, sqlite3
from pathlib import Path
from contextlib import closing
from m01_install_transaction import OfflineTransaction,sha

class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.target=self.root/'target';self.target.mkdir();self.package=self.root/'pkg';self.package.mkdir();self.backup=self.root/'backup'
        (self.target/'old.py').write_text('old');(self.package/'old.py').write_text('new');(self.package/'add.py').write_text('added')
        self.base={'old.py':sha(self.target/'old.py')};self.candidate={n:sha(self.package/n) for n in ('old.py','add.py')}
        self.db=self.target/'data.sqlite3';self.staged=self.root/'staged.sqlite3'
        with closing(sqlite3.connect(self.db)) as c:c.execute('create table student(id int)');c.execute('insert into student values (1)');c.commit()
        self.original=sha(self.db)
        self.staged.write_bytes(self.db.read_bytes())
        with closing(sqlite3.connect(self.staged)) as c:c.execute('create table new_feature(id int)');c.commit()
        self.guard=True
        self.tx=OfflineTransaction(self.target,self.package,self.backup,'data.sqlite3',self.base,self.candidate,lambda:self.guard)
    def test_commit(self):
        self.tx.prepare(self.staged);self.tx.commit(lambda:True);self.assertEqual(self.tx.load()['phase'],'committed');self.assertEqual(sha(self.db),sha(self.staged));self.assertEqual((self.target/'old.py').read_text(),'new')
    def test_failure_rolls_back(self):
        self.tx.prepare(self.staged)
        with self.assertRaises(RuntimeError):self.tx.commit(lambda:False)
        self.assertEqual(self.tx.load()['phase'],'rolled_back');self.assertEqual(sha(self.db),self.original);self.assertEqual((self.target/'old.py').read_text(),'old');self.assertFalse((self.target/'add.py').exists())
    def test_guard_refuses(self):
        self.guard=False
        with self.assertRaises(RuntimeError):self.tx.prepare(self.staged)
        self.assertFalse(self.backup.exists())
    def test_database_drift(self):
        self.tx.prepare(self.staged)
        with closing(sqlite3.connect(self.db)) as c:c.execute('insert into student values (2)');c.commit()
        with self.assertRaises(RuntimeError):self.tx.commit(lambda:True)
        self.assertEqual((self.target/'old.py').read_text(),'old')
    def test_collision(self):
        (self.target/'add.py').write_text('external')
        with self.assertRaises(RuntimeError):self.tx.prepare(self.staged)
    def test_staged_data_loss(self):
        with closing(sqlite3.connect(self.staged)) as c:c.execute('delete from student');c.commit()
        with self.assertRaises(RuntimeError):self.tx.prepare(self.staged)
    def test_interrupted_recovery(self):
        state=self.tx.prepare(self.staged);state['phase']='applying';self.tx.save(state);(self.target/'old.py').write_text('new');self.db.write_bytes(self.staged.read_bytes());self.tx.rollback();self.assertEqual(sha(self.db),self.original);self.assertEqual((self.target/'old.py').read_text(),'old')
    def test_drift_during_recovery_does_not_overwrite(self):
        state=self.tx.prepare(self.staged);state['phase']='applying';self.tx.save(state);(self.target/'old.py').write_text('unexpected')
        with self.assertRaises(RuntimeError):self.tx.rollback()
        self.assertEqual((self.target/'old.py').read_text(),'unexpected')
    def test_corrupt_backup_stops_commit(self):
        self.tx.prepare(self.staged);(self.backup/'files'/'old.py').write_text('corrupt')
        with self.assertRaises(RuntimeError):self.tx.commit(lambda:True)
        self.assertEqual((self.target/'old.py').read_text(),'old')

    def test_journal_same_directory_spelling(self):
        state=self.tx.prepare(self.staged);state['target']=str(self.target/'..'/'target');self.tx.save(state)
        self.assertEqual(self.tx.load()['phase'],'prepared')
        state['target']=str(self.package);self.tx.save(state)
        with self.assertRaisesRegex(RuntimeError,'manifest identity'):self.tx.load()
    def test_rollback_error_preserves_original_cause(self):
        from unittest.mock import patch
        self.tx.prepare(self.staged)
        with patch.object(self.tx,'rollback',side_effect=RuntimeError('rollback refused')):
            with self.assertRaisesRegex(RuntimeError,'rollback refused') as err:self.tx.commit(lambda:False)
        self.assertIsInstance(err.exception.__cause__,RuntimeError)
        self.assertIn('Post-install health',str(err.exception.__cause__))
        self.assertEqual(self.tx.load()['phase'],'applying')

    def test_all_transaction_roots_must_be_disjoint(self):
        for roots in ((self.target,self.target/'pkg',self.backup),
                      (self.target,self.package,self.root),
                      (self.target,self.package,self.package/'backup'),
                      (self.root,self.package,self.backup)):
            with self.subTest(roots=roots), self.assertRaisesRegex(ValueError,'non-overlapping'):
                OfflineTransaction(*roots,'data.sqlite3',self.base,self.candidate,lambda:True)

    def test_backup_link_substitution_is_refused(self):
        self.tx.prepare(self.staged)
        path=self.backup/'files'/'old.py'; moved=self.root/'original-copy.py'
        path.rename(moved)
        try:path.symlink_to(moved)
        except (OSError,NotImplementedError):self.skipTest('symlink capability unavailable')
        with self.assertRaises((ValueError,RuntimeError)):
            self.tx.commit(lambda:True)
        self.assertEqual(sha(self.db),self.original)
        self.assertEqual((self.target/'old.py').read_text(),'old')

    def test_linked_recovery_journal_is_refused(self):
        self.tx.prepare(self.staged)
        path=self.backup/'transaction.json'; moved=self.root/'original-journal.json';path.rename(moved)
        try:path.symlink_to(moved)
        except (OSError,NotImplementedError):self.skipTest('symlink capability unavailable')
        with self.assertRaises(ValueError):self.tx.load()

    def test_duplicate_recovery_journal_keys_refused(self):
        self.tx.prepare(self.staged)
        p=self.backup/'transaction.json';p.write_text(p.read_text().rstrip()[:-1]+',"phase":"applying"}')
        with self.assertRaisesRegex(ValueError,'Duplicate JSON key'):self.tx.load()

    def test_database_drift_mid_rollback_is_not_overwritten(self):
        from unittest.mock import patch
        import m01_install_transaction as module
        state=self.tx.prepare(self.staged);state['phase']='applying';self.tx.save(state)
        (self.target/'old.py').write_text('new');self.db.write_bytes(self.staged.read_bytes())
        copy=module.atomic_copy
        def inject(src,dst):
            copy(src,dst)
            if Path(dst)==self.target/'old.py':
                with closing(sqlite3.connect(self.db)) as conn:
                    conn.execute('insert into student values (2)');conn.commit()
        with patch.object(module,'atomic_copy',side_effect=inject), self.assertRaisesRegex(RuntimeError,'Database drift during rollback'):
            self.tx.rollback()
        self.assertEqual(self.tx.load()['phase'],'rolling_back')
        with closing(sqlite3.connect(self.db)) as conn:self.assertEqual(conn.execute('select count(*) from student').fetchone()[0],2)
