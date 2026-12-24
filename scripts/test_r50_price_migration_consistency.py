"""R49 reported a preservation failure before worker pause; test exact approved change only."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from database_recovery_m18 import migrate_frozen, sqlite_backup
from m01_install_transaction import OfflineTransaction, sha
from rehearse_m01_migration import approved_price_projection

ROOT=Path(__file__).resolve().parents[1]

class R50PriceMigration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.pkg=self.root/'candidate';self.pkg.mkdir()
        (self.pkg/'backend').mkdir();(self.pkg/'backend/manage.py').write_text('fixture')
        (self.pkg/'handoff').mkdir();self.plan=self.pkg/'handoff/R30_MIGRATION_PLAN.json'
        self.plan.write_bytes((ROOT/'handoff/R30_MIGRATION_PLAN.json').read_bytes())
        self.target=self.root/'target';self.target.mkdir()
        self.db=self.target/'local.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:
            c.executescript('''CREATE TABLE accounts_campusbusinesssettings(id INTEGER PRIMARY KEY,monthly_intro_price_ngn INTEGER, monthly_price_ngn INTEGER, monthly_sales_enabled INTEGER);
                INSERT INTO accounts_campusbusinesssettings VALUES (1,300,1000,0),(2,300,1000,0);
                CREATE TABLE accounts_subscriptionpayment(id INTEGER PRIMARY KEY,amount_kobo INTEGER);
                INSERT INTO accounts_subscriptionpayment VALUES(1,100000);''')
        self.staged=sqlite_backup(self.db,self.root/'staged.sqlite3')
        self.old_hash=sha(self.db)
        (self.pkg/'app.py').write_text('candidate');(self.target/'app.py').write_text('baseline')
    def mutate(self,sql):
        with closing(sqlite3.connect(self.staged)) as c,c:c.executescript(sql)
    def tx(self):
        return OfflineTransaction(self.target,self.pkg,self.root/'backup','local.sqlite3',{'app.py':sha(self.target/'app.py')},{'app.py':sha(self.pkg/'app.py')},lambda:True)
    def run_rehearsal(self,sql):
        def call(args,**kwargs):
            if 'migrate' in args:self.mutate(sql)
            return SimpleNamespace(returncode=0,stdout='',stderr='')
        with patch('database_recovery_m18.subprocess.run',side_effect=call):
            return migrate_frozen(self.staged,self.pkg/'backend',self.root/'logs')
    def test_rehearsal_accepts_only_approved_price_transition(self):
        report=self.run_rehearsal('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1;')
        self.assertTrue(report['preservation']['preservation_passed']);self.assertEqual(sha(self.db),self.old_hash)
    def test_rehearsal_rejects_unrelated_changes_with_table_diagnostic(self):
        with self.assertRaisesRegex(RuntimeError,'accounts_subscriptionpayment'):
            self.run_rehearsal('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1;UPDATE accounts_subscriptionpayment SET amount_kobo=70000;')
        self.assertEqual(sha(self.db),self.old_hash)
    def test_prepare_commit_and_rollback_preserve_original(self):
        self.mutate('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1;')
        t=self.tx();t.prepare(self.staged)
        self.assertEqual(sha(t.backup/'original.sqlite3'),self.old_hash)
        with self.assertRaises(RuntimeError):t.commit(lambda:False)
        self.assertEqual(t.load()['phase'],'rolled_back');self.assertEqual(sha(self.db),self.old_hash)
    def test_prepare_success(self):
        self.mutate('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1;')
        t=self.tx();t.prepare(self.staged);t.commit(lambda:True)
        self.assertEqual(t.load()['phase'],'committed');self.assertEqual(sha(self.db),sha(self.staged))
    def test_wrong_price_rejected(self):
        self.mutate('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=800 WHERE id=1;')
        with self.assertRaisesRegex(RuntimeError,'accounts_campusbusinesssettings'):self.tx().prepare(self.staged)
        self.assertEqual(sha(self.db),self.old_hash)
    def test_unapproved_other_row_rejected(self):
        self.mutate('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700;')
        with self.assertRaises(RuntimeError):self.tx().prepare(self.staged)
    def test_missing_plan_never_authorizes_change(self):
        self.plan.unlink();self.mutate('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1;')
        with self.assertRaises(RuntimeError):self.tx().prepare(self.staged)
    def test_invalid_plan_rejected(self):
        p=json.loads(self.plan.read_text());p['approved_mutable_projection']='all';self.plan.write_text(json.dumps(p))
        with self.assertRaises(ValueError):approved_price_projection(self.pkg)
    def test_already_approved_price_preserved(self):
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1')
        self.mutate('UPDATE accounts_campusbusinesssettings SET monthly_price_ngn=700 WHERE id=1;')
        self.tx().prepare(self.staged)

if __name__=='__main__':unittest.main()
