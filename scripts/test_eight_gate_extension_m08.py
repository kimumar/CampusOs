import sys,sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from types import SimpleNamespace
from legacy_reconciliation_m08 import LegacyReconciliation
from m01_install_transaction import sha
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from config.runtime_database_m08 import matches_sqlite_connection

class RuntimeDatabaseTests(unittest.TestCase):
    def test_actual_connection_not_declared_name(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a.db',Path(t)/'b.db'
            with closing(sqlite3.connect(a)) as conn,closing(sqlite3.connect(b)):
                # Django cursor supports context-manager use; adapt stdlib cursor.
                from contextlib import contextmanager
                @contextmanager
                def cursor():
                    with closing(conn.cursor()) as c:yield c
                wrapped=SimpleNamespace(vendor='sqlite',cursor=cursor)
                self.assertTrue(matches_sqlite_connection(wrapped,a))
                self.assertFalse(matches_sqlite_connection(wrapped,b))
                wrapped.vendor='postgresql';self.assertFalse(matches_sqlite_connection(wrapped,a))
    def test_archive_hash_verified_after_candidate_collision(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);target=root/'target';target.mkdir();(target/'old.py').write_text('base');(target/'extra.py').write_text('legacy')
            base={'old.py':sha(target/'old.py')};approved={'extra.py':sha(target/'extra.py')};candidate=base|{'extra.py':'b'*64}
            tx=LegacyReconciliation(target,root/'vault',base,candidate,({'historical_addition_hashes':{'extra.py':[approved['extra.py']]},'reviewed_legacy_paths':{}},candidate),approved,lambda:True)
            tx.prepare();tx.apply();(target/'extra.py').write_text('candidate')
            self.assertTrue(tx.verify_archive());(root/'vault/originals/extra.py').write_text('tampered')
            with self.assertRaises(RuntimeError):tx.verify_archive()

class DisasterInventoryTests(unittest.TestCase):
    def test_v3_digest_schema_and_mixed_rejection(self):
        import json
        from disaster_bundle_m08 import check_inventory
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'inventory.jsonl'
            rows=[dict(kind='table',schema='public',name=n,rows=1,row_sha256='a'*64) for n in ('django_migrations','accounts_studentuser')]
            f.write_text('\n'.join(map(json.dumps,rows)))
            self.assertEqual(check_inventory(f,require_rows=True),2)
            rows[0].pop('row_sha256');f.write_text('\n'.join(map(json.dumps,rows)))
            with self.assertRaises(ValueError):check_inventory(f)
