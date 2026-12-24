import sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from m01_install_transaction import OfflineTransaction,sha
from cutover_recovery_m08 import advance,assess

class RecoveryJournalTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); r=Path(t.name)
        target=r/'target';pkg=r/'pkg';target.mkdir();pkg.mkdir()
        (target/'app.py').write_text('old');(pkg/'app.py').write_text('new');(pkg/'add.py').write_text('new')
        self.db=target/'db.sqlite3';self.staged=r/'staged.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('create table records(id int)');c.execute('insert into records values(1)')
        self.staged.write_bytes(self.db.read_bytes())
        with closing(sqlite3.connect(self.staged)) as c,c:c.execute('create table added(id int)')
        self.guard=True
        self.tx=OfflineTransaction(target,pkg,r/'backup','db.sqlite3',{'app.py':sha(target/'app.py')},{n:sha(pkg/n) for n in ('app.py','add.py')},lambda:self.guard)
        self.tx.prepare(self.staged)
    def commit(self):self.tx.commit(lambda:True)
    def test_prepared_read_only(self):
        old=sha(self.tx.journal);self.assertEqual(assess(self.tx)['disposition'],'unchanged_baseline');self.assertEqual(old,sha(self.tx.journal))
    def test_restart_intent_fences_rollback(self):
        self.commit();self.assertEqual(assess(self.tx)['disposition'],'verified_commit_before_restart');advance(self.tx,'candidate_restart_intent');self.assertEqual(assess(self.tx)['disposition'],'forward_recovery_only')
        with self.assertRaises(RuntimeError):self.tx.rollback()
    def test_new_writes_after_restart_preserved(self):
        self.commit();advance(self.tx,'candidate_restart_intent')
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('insert into records values(2)')
        before=sha(self.db);self.assertEqual(assess(self.tx)['disposition'],'forward_recovery_only');advance(self.tx,'candidate_healthy');advance(self.tx,'candidate_worker_resume_intent');self.assertEqual(before,sha(self.db))
    def test_db_drift_before_restart_blocks(self):
        self.commit()
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('insert into records values(2)')
        self.assertEqual(assess(self.tx)['disposition'],'database_drift_manual_review')
        with self.assertRaises(RuntimeError):advance(self.tx,'candidate_restart_intent')
        self.assertEqual(self.tx.load()['phase'],'committed')
    def test_interrupted_application(self):
        state=self.tx.load();state['phase']='applying';self.tx.save(state);(self.tx.target/'app.py').write_text('new')
        self.assertEqual(assess(self.tx)['disposition'],'guarded_rollback_review');self.tx.rollback();advance(self.tx,'baseline_restart_intent');advance(self.tx,'baseline_healthy');advance(self.tx,'baseline_worker_resume_intent')
    def test_missing_baseline_is_drift(self):
        (self.tx.target/'app.py').unlink();self.assertEqual(assess(self.tx)['disposition'],'source_drift_manual_review')
    def test_bad_transition(self):
        self.commit()
        with self.assertRaises(RuntimeError):advance(self.tx,'candidate_healthy')
    def test_lost_guard(self):
        self.commit();self.guard=False
        with self.assertRaises(RuntimeError):advance(self.tx,'candidate_restart_intent')
    def test_baseline_restart_refuses_extra_file(self):
        state=self.tx.load();state['phase']='applying';self.tx.save(state);self.tx.rollback();(self.tx.target/'add.py').write_text('unreviewed')
        with self.assertRaises(RuntimeError):advance(self.tx,'baseline_restart_intent')
    def test_corrupt_backup_refuses_transition(self):
        self.commit();(self.tx.backup/'original.sqlite3').write_text('bad')
        with self.assertRaises((sqlite3.DatabaseError,RuntimeError)):advance(self.tx,'candidate_restart_intent')
    def test_guard_identity_bound_to_prepared_journal(self):
        self.tx.guard.fingerprints={'worker_state':'different'}
        with self.assertRaisesRegex(RuntimeError,'maintenance identity mismatch'):self.tx.load()
