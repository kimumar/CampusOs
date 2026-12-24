import hashlib,json,sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from cutover_m08 import live_guard,valid_pause_state
from cutover_recovery_m08 import advance,assess,recover_before_restart,finalize_receipt
from m01_install_transaction import OfflineTransaction,sha
from verify_target05612 import verify
from flutter_lock_m08 import check,REQUIRED
from postgres_transfer_m08 import validate_destination,table_digest
ROOT=Path(__file__).resolve().parents[1]

class CriticalFixtures(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.target=self.root/'target';self.pkg=self.root/'pkg';self.target.mkdir();self.pkg.mkdir()
        (self.target/'app.py').write_text('old');(self.pkg/'app.py').write_text('new')
        self.base={'app.py':sha(self.target/'app.py')};self.candidate={'app.py':sha(self.pkg/'app.py')}
        self.db=self.target/'db.sqlite3';self.staged=self.root/'staged.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('create table records(id int)');c.execute('insert into records values(1)')
        self.staged.write_bytes(self.db.read_bytes())
        self.state=self.root/'workers.json';self.lock=self.root/'maintenance.json'
        tasks=[dict(Key=k,Name=n,Script=str(self.target/'scripts'/f),TaskPath='',Present=False,WasEnabled=False,WasRunning=False) for k,n,f in [('daily','CampusWalk-CampusGigs-Daily','Run-CampusGigs-Daily.ps1'),('weekly','CampusWalk-CampusGigs-Weekly','Run-CampusGigs-Weekly.ps1'),('autopilot','CampusWalk-CWIC-Autopilot','Run-CampusWalk-Autopilot.ps1')]]
        self.saved=dict(version=1,product='Campus Walk',project_root=str(self.target),tasks=tasks,runtime=dict(Present=False,Python='',Launcher='',Profile='',RunningKinds=[]))
        self.owner=dict(product='Campus Walk',reason='installation',state_file=str(self.state))
        self.state.write_text(json.dumps(self.saved));self.lock.write_text(json.dumps(self.owner))
        self.guard=lambda:True;self.guard.fingerprints={'worker_state':sha(self.state),'maintenance_lock':sha(self.lock)};self.guard.strict_inventory=True
        self.tx=OfflineTransaction(self.target,self.pkg,self.root/'backup','db.sqlite3',self.base,self.candidate,self.guard)
    def test_guard_rejects_missing_snapshot(self):
        self.assertFalse(valid_pause_state(dict(product='Campus Walk',project_root=str(self.target)),self.owner,self.target,self.state))
        self.assertTrue(valid_pause_state(self.saved,self.owner,self.target,self.state))
        self.saved['tasks'].pop();self.assertFalse(valid_pause_state(self.saved,self.owner,self.target,self.state))
    def test_guard_does_not_accept_json_alone(self):
        import os
        if os.name!='nt':self.assertFalse(live_guard(self.target,self.state,self.lock)())
    def test_unknown_source_refused_preserved(self):
        rogue=self.target/'old.py';rogue.write_text('unknown')
        self.assertFalse(verify(self.target,self.base,strict_inventory=True,runtime_files=('db.sqlite3',))['expected_paths_match'])
        with self.assertRaises(RuntimeError):self.tx.prepare(self.staged)
        self.assertEqual(rogue.read_text(),'unknown')
    def test_explicit_runtime_file_allowed(self):
        self.assertTrue(verify(self.target,self.base,strict_inventory=True,runtime_files=('db.sqlite3',))['expected_paths_match'])
    def test_interrupted_recovery(self):
        self.tx.prepare(self.staged);j=self.tx.load();j['phase']='applying';self.tx.save(j);(self.target/'app.py').write_text('new')
        self.assertEqual(recover_before_restart(self.tx)['disposition'],'verified_baseline_before_restart')
    def test_recovery_refuses_extra_file(self):
        self.tx.prepare(self.staged);j=self.tx.load();j['phase']='applying';self.tx.save(j);(self.target/'rogue.py').write_text('unknown')
        with self.assertRaises(RuntimeError):recover_before_restart(self.tx)
    def ready(self):
        self.tx.prepare(self.staged);self.tx.commit(lambda:True)
        for phase in ('candidate_restart_intent','candidate_healthy','candidate_worker_resume_intent'):advance(self.tx,phase)
        evidence=self.root/'resume.json';evidence.write_text(json.dumps(dict(product='Campus Walk',project_root=str(self.target),outcome='Success',worker_state_sha256=sha(self.state),tasks=self.saved['tasks'])))
        apk=self.root/'test.apk';apk.write_bytes(b'fixture only');return evidence,apk
    def test_completion_preserves_new_db_rows_and_receipt(self):
        evidence,apk=self.ready()
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('insert into records values(2)')
        before=sha(self.db);receipt=self.root/'complete.json';r=finalize_receipt(self.tx,self.state,self.lock,evidence,receipt,archive_sha='a'*64,apk=apk,apk_sha=sha(apk))
        self.assertEqual(r['outcome'],'Success');self.assertEqual(sha(self.db),before);self.assertEqual(self.tx.load()['phase'],'candidate_completed');self.assertTrue(receipt.exists())
    def test_completion_refuses_changed_worker_evidence(self):
        evidence,apk=self.ready();v=json.loads(evidence.read_text());v['tasks'][0]['WasEnabled']=True;evidence.write_text(json.dumps(v))
        with self.assertRaises(RuntimeError):finalize_receipt(self.tx,self.state,self.lock,evidence,self.root/'complete.json',archive_sha='a'*64,apk=apk,apk_sha=sha(apk))
    def test_completion_accepts_same_project_directory_with_trailing_separator(self):
        import os
        evidence,apk=self.ready()
        row=json.loads(evidence.read_text())
        row['project_root']=str(self.target)+os.sep
        evidence.write_text(json.dumps(row))
        result=finalize_receipt(self.tx,self.state,self.lock,evidence,self.root/'complete.json',archive_sha='a'*64,apk=apk,apk_sha=sha(apk))
        self.assertEqual(result['outcome'],'Success')
        self.assertEqual(result['target'],str(self.target.resolve()))

    def test_completion_rejects_different_project_directory_with_specific_error(self):
        evidence,apk=self.ready()
        other=self.root/'different-target';other.mkdir()
        row=json.loads(evidence.read_text())
        row['project_root']=str(other)
        evidence.write_text(json.dumps(row))
        with self.assertRaisesRegex(RuntimeError,'project-root identity mismatch'):
            finalize_receipt(self.tx,self.state,self.lock,evidence,self.root/'complete.json',archive_sha='a'*64,apk=apk,apk_sha=sha(apk))
    def test_receipt_write_before_journal_can_be_reconciled(self):
        evidence,apk=self.ready();receipt=self.root/'complete.json';j=self.tx.load();kw=dict(archive_sha='a'*64,apk=apk,apk_sha=sha(apk));first=finalize_receipt(self.tx,self.state,self.lock,evidence,receipt,**kw);self.tx.save(j)
        self.assertEqual(finalize_receipt(self.tx,self.state,self.lock,evidence,receipt,**kw),first)
    def test_completed_receipt_retry_and_tamper_refusal(self):
        evidence,apk=self.ready();receipt=self.root/'complete.json';kw=dict(archive_sha='a'*64,apk=apk,apk_sha=sha(apk))
        first=finalize_receipt(self.tx,self.state,self.lock,evidence,receipt,**kw)
        self.assertEqual(finalize_receipt(self.tx,self.state,self.lock,evidence,receipt,**kw),first)
        receipt.write_text('{}')
        with self.assertRaises(RuntimeError):finalize_receipt(self.tx,self.state,self.lock,evidence,receipt,**kw)
    def test_post_restart_recovery_refuses_rollback(self):
        self.ready()
        with self.assertRaises(RuntimeError):recover_before_restart(self.tx)
    def test_missing_billing_lock_fails_gate(self):
        p=self.root/'missing-billing.lock';p.write_text('packages:\n  example:\n    version: 1.0.0\n')
        with self.assertRaises(ValueError):check(p)
    def test_fixture_lock_schema(self):
        p=self.root/'pubspec.lock';p.write_text('packages:\n'+''.join(f'  {n}:\n    dependency: "direct main"\n    description:\n      name: {n}\n      sha256: "'+('a'*64)+f'"\n      url: "https://pub.dev"\n    source: hosted\n    version: "{v}"\n' for n,v in REQUIRED.items())+'sdks:\n');self.assertTrue(check(p))
        p.write_text(p.read_text().replace('3.3.1','3.3.0'))
        with self.assertRaises(ValueError):check(p)
    def test_transfer_destination(self):
        self.assertEqual(validate_destination('postgresql://user:synthetic@127.0.0.1/cw_rehearsal_abcd1234'),'cw_rehearsal_abcd1234')
        for url in ('postgresql://user:synthetic@remote.example/cw_rehearsal_abcd1234','postgresql://user:synthetic@127.0.0.1/production','postgresql://user:synthetic@127.0.0.1/cw_rehearsal_abcd1234?options=x'):
            with self.assertRaises(ValueError):validate_destination(url)
    def test_row_digest_order_and_duplicates(self):
        self.assertEqual(table_digest([[1],[2]],json.JSONEncoder),table_digest([[2],[1]],json.JSONEncoder));self.assertNotEqual(table_digest([[1],[1]],json.JSONEncoder),table_digest([[1]],json.JSONEncoder))

    def test_receipt_publication_never_overwrites(self):
        from cutover_recovery_m08 import create_receipt_once
        p=self.root/'exclusive.json';p.write_bytes(b'first')
        with self.assertRaises(FileExistsError):create_receipt_once(p,b'second')
        self.assertEqual(p.read_bytes(),b'first')
    def test_completed_retry_does_not_write_journal(self):
        from unittest.mock import patch
        evidence,apk=self.ready();p=self.root/'complete.json';kw=dict(archive_sha='a'*64,apk=apk,apk_sha=sha(apk))
        first=finalize_receipt(self.tx,self.state,self.lock,evidence,p,**kw)
        with patch.object(self.tx,'save',side_effect=AssertionError('Unexpected journal write')):
            self.assertEqual(finalize_receipt(self.tx,self.state,self.lock,evidence,p,**kw),first)
