import sqlite3,tempfile,unittest,shutil
from pathlib import Path
from contextlib import closing
from cutover_recovery_m08 import advance
from m01_install_transaction import OfflineTransaction,sha
from exclusive_sqlite_m08 import LockedSQLite
from publish_verified_apk_r22 import publish,probe
from isolated_db_url_r22 import sqlite_url
from urllib.parse import unquote

class LivePreparationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name).resolve()
        self.target=self.root/'target';self.package=self.root/'package';self.target.mkdir();self.package.mkdir()
        (self.target/'app.py').write_text('old');(self.package/'app.py').write_text('new')
        self.db=self.target/'local.sqlite3';self.staged=self.root/'staged.sqlite3'
        with closing(sqlite3.connect(self.db)) as db,db:
            db.execute('CREATE TABLE payments(id INTEGER PRIMARY KEY, amount INTEGER)');db.execute('INSERT INTO payments VALUES(1,30000)')
        shutil.copyfile(self.db,self.staged)
        self.tx=OfflineTransaction(self.target,self.package,self.root/'backup','local.sqlite3',{'app.py':sha(self.target/'app.py')},{'app.py':sha(self.package/'app.py')},lambda:True)
        self.tx.prepare(self.staged);self.tx.commit(lambda:True)
    def test_same_handle_accepts_only_logically_identical_physical_rewrite(self):
        with closing(sqlite3.connect(self.db)) as db:db.execute('VACUUM')
        self.assertNotEqual(sha(self.db),self.tx.load()['migrated'])
        with self.db.open('r+b',buffering=0) as stream:
            self.tx.locked_db=LockedSQLite(self.db,stream)
            self.assertEqual(advance(self.tx,'candidate_restart_intent'),'candidate_restart_intent')
        self.assertIn('pre_restart_logical_match',self.tx.load())
    def test_same_handle_rejects_financial_drift(self):
        with closing(sqlite3.connect(self.db)) as db,db:db.execute('UPDATE payments SET amount=30100')
        with self.db.open('r+b',buffering=0) as stream:
            self.tx.locked_db=LockedSQLite(self.db,stream)
            with self.assertRaisesRegex(RuntimeError,'logical drift'):advance(self.tx,'candidate_restart_intent')
        self.assertEqual(self.tx.load()['phase'],'committed')
    def test_native_guard_requires_handle(self):
        self.tx.guard.native_live=True
        with self.assertRaisesRegex(RuntimeError,'Exclusive Windows'):advance(self.tx,'candidate_restart_intent')
    def test_apk_publish_and_idempotent_retry(self):
        source=self.root/'source.apk';source.write_bytes(b'fixture APK');dest=self.root/'delivered.apk'
        self.assertEqual(publish(source,dest,sha(source)),'verified');self.assertEqual(publish(source,dest,sha(source)),'already_verified')
    def test_apk_never_overwrites_conflict(self):
        source=self.root/'source.apk';source.write_bytes(b'fixture APK');dest=self.root/'delivered.apk';dest.write_bytes(b'other')
        with self.assertRaises(ValueError):publish(source,dest,sha(source))
        self.assertEqual(dest.read_bytes(),b'other')
    def test_bad_apk_source_hash_creates_no_destination(self):
        source=self.root/'source.apk';source.write_bytes(b'fixture APK');dest=self.root/'delivered.apk'
        with self.assertRaises(ValueError):publish(source,dest,'0'*64)
        self.assertFalse(dest.exists())
    def test_db_path_special_characters(self):
        path=self.root/'name #100% test.sqlite3';url=sqlite_url(path)
        self.assertIn('%23',url);self.assertIn('%25',url);self.assertEqual(unquote(url[len('sqlite:///'):]),path.as_posix())
    def test_publication_probe_cleans_its_own_files(self):
        before=set(self.root.iterdir());self.assertTrue(probe(self.root));self.assertEqual(set(self.root.iterdir()),before)
