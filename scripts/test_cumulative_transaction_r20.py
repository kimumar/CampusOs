"""Exact cumulative source transaction, synthetic SQLite rows; no live DB or Django.
Exercises the entire candidate and original M08 manifest rather than a toy patch.
"""
import json, sqlite3, tempfile, unittest, hashlib
from pathlib import Path
from zipfile import ZipFile
from contextlib import closing
from rehearse_m01_migration import disposable_transaction_rehearsal, sqlite_copy
from m01_install_transaction import verify_exact
ROOT=Path(__file__).resolve().parents[1]

class CumulativeSourceTransactionR20(unittest.TestCase):
    def test_complete_m08_to_candidate_commit_and_rollback(self):
        # This is packaged-handoff acceptance, not a deployable-repository test.
        reference=ROOT/'handoff/history/r12_lineage/M08_EXACT_EXTRACTED_REFERENCE.zip'
        if not reference.is_file(): self.skipTest('Private historical source fixture not present in repository')
        base=json.loads((ROOT/'BASELINE_SOURCE_SHA256.json').read_text())
        with tempfile.TemporaryDirectory(prefix='cw-r20-exact-') as tmp:
            work=Path(tmp); target=work/'synthetic-target';target.mkdir()
            if (ROOT/'baseline/R55_INSTALLATION_PIN.json').is_file():
                from incremental_baseline_r56 import restore_baseline
                self.assertEqual(restore_baseline(ROOT,target),base)
            else:
                with ZipFile(reference) as archive:
                    for path, digest in base.items():
                        body=archive.read(path)
                        self.assertEqual(hashlib.sha256(body).hexdigest(),digest)
                        dest=target/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(body)
            original=work/'original.sqlite3';migrated=work/'migrated.sqlite3'
            with closing(sqlite3.connect(original)) as db:
                db.executescript('CREATE TABLE accounts_studentuser(id INTEGER PRIMARY KEY, email TEXT); INSERT INTO accounts_studentuser VALUES(1,\'fixture@example.test\'); CREATE TABLE accounts_subscriptionpayment(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES accounts_studentuser(id), amount_ngn INTEGER); INSERT INTO accounts_subscriptionpayment VALUES(1,1,300); CREATE TABLE accounts_studentwithdrawalm01(id INTEGER PRIMARY KEY,amount_kobo INTEGER); INSERT INTO accounts_studentwithdrawalm01 VALUES(1,100000);');db.commit()
            sqlite_copy(original,migrated)
            with closing(sqlite3.connect(migrated)) as db:
                db.execute('ALTER TABLE accounts_studentwithdrawalm01 ADD COLUMN minimum_kobo_at_request INTEGER DEFAULT 100000')
                db.execute('CREATE TABLE accounts_rewardledgerentrym14(id INTEGER PRIMARY KEY,amount_kobo INTEGER)');db.commit()
            self.assertTrue(disposable_transaction_rehearsal(target,ROOT,work,original,migrated))
            verify_exact(target,base,strict_inventory=True)
            with closing(sqlite3.connect(original)) as db:
                self.assertEqual(db.execute('SELECT amount_kobo FROM accounts_studentwithdrawalm01').fetchone(),(100000,))

    def test_migration_history_rejects_missing_extra_duplicate_and_preapplied(self):
        from rehearse_m08_to_r14 import require_history_transition
        self.assertTrue(require_history_transition({'a.1'},{'a.1','a.2'},['a.2']))
        for before,after,plan in [({'a.1'},{'a.2'},['a.2']),({'a.1'},{'a.1','a.2','a.3'},['a.2']),({'a.1'},{'a.1','a.2'},['a.2','a.2']),({'a.1','a.2'},{'a.1','a.2'},['a.2'])]:
            with self.assertRaises(ValueError):require_history_transition(before,after,plan)
