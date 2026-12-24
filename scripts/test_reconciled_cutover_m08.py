import unittest,tempfile,sqlite3
from pathlib import Path
from contextlib import contextmanager,closing
from legacy_reconciliation_m08 import LegacyReconciliation
from cutover_m08 import coordinate
from exclusive_sqlite_m08 import LockedSQLite
from m01_install_transaction import sha

class ReconciledCutoverTests(unittest.TestCase):
    def test_disposable_reconciliation_cutover_and_failure_rollback(self):
        for fail in (False,True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as temp:
                root=Path(temp);target=root/'target';package=root/'package';target.mkdir();package.mkdir()
                (target/'app.py').write_text('old');(package/'app.py').write_text('new')
                (target/'extra.txt').write_text('legacy');(package/'extra.txt').write_text('candidate addition')
                db=target/'local_dev.sqlite3'
                with closing(sqlite3.connect(db)) as c,c:c.execute('create table existing(id int)');c.execute('insert into existing values(8)')
                base={'app.py':sha(target/'app.py')};candidate={n:sha(package/n) for n in ('app.py','extra.txt')}
                approved={'extra.txt':sha(target/'extra.txt')}
                policy=({'historical_addition_hashes':{'extra.txt':[approved['extra.txt']]},'reviewed_legacy_paths':{}},candidate)
                def guard():return True
                guard.strict_inventory=True
                tx=LegacyReconciliation(target,root/'vault',base,candidate,policy,approved,guard)
                # Match actual application runtime path classification.
                (target/'backend').mkdir();db.rename(target/'backend/local_dev.sqlite3');db=target/'backend/local_dev.sqlite3'
                tx.prepare();tx.apply()
                @contextmanager
                def lock(path):
                    with path.open('r+b',buffering=0) as stream:yield LockedSQLite(path,stream)
                def migrate(copy,work):
                    with closing(sqlite3.connect(copy)) as c,c:c.execute('create table added(id int)')
                args=(target,package,root/'backup','backend/local_dev.sqlite3',base,candidate,guard,lock,migrate,lambda:not fail)
                if fail:
                    with self.assertRaises(RuntimeError):coordinate(*args)
                    tx.rollback();self.assertEqual(sha(target/'extra.txt'),approved['extra.txt']);self.assertEqual(sha(target/'app.py'),base['app.py'])
                else:
                    self.assertEqual(coordinate(*args)['phase'],'committed')
                    self.assertEqual(sha(target/'extra.txt'),candidate['extra.txt']);self.assertEqual(sha(root/'vault/originals/extra.txt'),approved['extra.txt'])
                with closing(sqlite3.connect(db)) as c:self.assertEqual(c.execute('select id from existing').fetchone(),(8,))
