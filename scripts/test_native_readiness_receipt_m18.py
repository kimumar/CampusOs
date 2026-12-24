from unittest.mock import patch
import os
import json
import tempfile
import unittest
import time
from pathlib import Path
from native_readiness_receipt_m18 import build, REQUIRED, OWNER_ATTESTATION
from release_gate_m18 import validate_native_receipt
from m01_install_transaction import sha


class NativeReadinessReceiptM18Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.package=self.root/'package';self.run=self.root/('CampusWalk-M08-Cutover-'+'c'*32);self.target=self.root/'target'
        env=patch.dict(os.environ,{'LOCALAPPDATA':str(self.root)});env.start();self.addCleanup(env.stop)
        self.package.mkdir();self.run.mkdir();self.target.mkdir();(self.target/'backend').mkdir();(self.target/'backend'/'local_dev.sqlite3').write_bytes(b'synthetic-db')
        (self.package/'CANDIDATE_SOURCE_SHA256.json').write_text('{}')
        (self.package/'PACKAGE_CONTENT_SHA256.json').write_text('{}')
        (self.package/'M16_M17_M18_STATUS.json').write_text(json.dumps({'schema':1,'source_complete':True,'milestones':{n:{'source_complete':True} for n in ('m09_m15','m16','m17','m18')}}))
        self.archive_sha='a'*64
        self.apk=self.root/'app-debug.apk';self.apk.write_bytes(b'x'*2_000_000)
        self.validation=self.run/'validation.json'
        self.validation.write_text(json.dumps({'schema':2,'native_passed':True,'archive_sha256':self.archive_sha,'target':str(self.target),'apk':str(self.apk),'apk_sha256':sha(self.apk)}))
        labels=['Django system checks','Migration drift check','Disposable forward and reverse M01 database migration rehearsal','Complete Django backend test suite','CWIC and trust integration suites','Flutter static analysis','Complete Flutter test suite']
        self.log=self.run/'native.txt';self.log.write_text(''.join('=== '+label+' ===\nPASS\nEXIT CODE: 0\n' for label in labels)+'PASS: Debug APK built and verified against existing APK. Version code 2.\nVALIDATE ONLY PASSED: no live source change or APK delivery.\n')
        self.proof=self.run/'r10-database-preflight.json';self.proof.write_text(json.dumps({'schema':1,'target':str(self.target),'listener_pid':1234,'verified':True,'verified_epoch':time.time(),'method':'windows_restart_manager_and_loopback_readiness'}))
        self.cutover_proof=self.run/'r10-database-proof.json';self.cutover_proof.write_text(json.dumps({'schema':1,'target':str(self.target),'listener_pid':1234,'verified':True,'verified_epoch':time.time(),'method':'windows_restart_manager_and_loopback_readiness'}))
        self.db=self.run/'database.json';self.db.write_text(json.dumps({'schema':1,'source_database':str(self.target/'backend'/'local_dev.sqlite3'),'effective_database_identity':{'verified':True,'listener_pid':1234,'proof_sha256':sha(self.proof),'verified_at_epoch':time.time()},'source_database_sha256':'d'*64,'source_database_sha256_after':'d'*64,'source_data_version_before':1,'source_data_version_after':1,'live_database_modified':False,'installation_authorized':False,'migration':{'migration_steps':[{'returncode':0} for _ in range(4)]},'restore':{'passed':True}}))
        self.legacy=self.run/'legacy.json';self.legacy.write_text(json.dumps({'schema':1,'target':str(self.target),'exact_inventory_match':True,'live_files_changed':False}))
        (self.run/'Portable_Engineering_Tests.txt').write_text('Ran 12 tests in 0.1s\n\nOK\nEXIT CODE: 0\nRan 4 tests in 0.0s\n\nOK\nM17 RULES EXIT CODE: 0\n')
        self.postgres_output=self.run/'postgres-restore-output.txt';self.postgres_output.write_text('All recorded public table counts and sequence states match.\nIsolated restore finished.\n')
        self.postgres_backup=self.root/'backup.gpg';self.postgres_backup.write_bytes(b'encrypted-synthetic-backup')
        self.postgres=self.run/'postgres-restore-evidence.json';self.postgres.write_text(json.dumps({'schema':1,'passed':True,'production_authorized':False,'isolated_container':True,'network_disabled':True,'host_mounts':False,'postgres_image':'postgres@sha256:'+'a'*64,'archive_sha256':sha(self.postgres_backup),'output_file':self.postgres_output.name,'output_sha256':sha(self.postgres_output)}))

    def test_builds_exact_ten_check_receipt_and_release_gate_accepts_fixture(self):
        result=build(self.package,self.run,self.archive_sha,self.target,self.log,self.validation,self.db,self.legacy,self.postgres,self.postgres_backup,self.proof,self.cutover_proof,'Campus Walk Owner',OWNER_ATTESTATION)
        self.assertEqual(len(result['checks']),10)
        receipt=json.loads((self.run/'release-readiness.json').read_text())
        self.assertEqual(set(receipt['checks']),set(REQUIRED))
        accepted=validate_native_receipt(self.package,self.run,self.archive_sha,self.target)
        self.assertEqual(accepted['evidence_count'],10)
        self.assertFalse(accepted['local_installation_authorized'])
        self.assertFalse(accepted['production_authorized'])

    def test_m19_assembler_refuses_obsolete_receipt_without_writes(self):
        p=self.package/'backend/accounts/reliability_rules_m19.py';p.parent.mkdir(parents=True);p.write_text('')
        before=set(self.run.iterdir())
        with self.assertRaisesRegex(ValueError,'M19 native evidence assembler incomplete'):
            build(self.package,self.run,self.archive_sha,self.target,self.log,self.validation,self.db,self.legacy,self.postgres,self.postgres_backup,self.proof,self.cutover_proof,'Campus Walk Owner',OWNER_ATTESTATION)
        self.assertEqual(set(self.run.iterdir()),before)
    def test_owner_attestation_is_mandatory(self):
        with self.assertRaises(ValueError):
            build(self.package,self.run,self.archive_sha,self.target,self.log,self.validation,self.db,self.legacy,self.postgres,self.postgres_backup,self.proof,self.cutover_proof,'owner','yes')

    def test_missing_postgres_full_inventory_blocks(self):
        self.postgres_output.write_text('Legacy bundle lacks full inventory; not eligible for full inventory acceptance.\n')
        self.postgres.write_text(json.dumps({'schema':1,'passed':True,'production_authorized':False,'isolated_container':True,'network_disabled':True,'host_mounts':False,'postgres_image':'postgres@sha256:'+'a'*64,'archive_sha256':'b'*64,'output_file':self.postgres_output.name,'output_sha256':sha(self.postgres_output)}))
        with self.assertRaises(ValueError):
            build(self.package,self.run,self.archive_sha,self.target,self.log,self.validation,self.db,self.legacy,self.postgres,self.postgres_backup,self.proof,self.cutover_proof,'Campus Walk Owner',OWNER_ATTESTATION)

    def test_failed_native_test_blocked(self):
        self.log.write_text(self.log.read_text().replace('EXIT CODE: 0','EXIT CODE: 1',1))
        with self.assertRaises(ValueError):
            build(self.package,self.run,self.archive_sha,self.target,self.log,self.validation,self.db,self.legacy,self.postgres,self.postgres_backup,self.proof,self.cutover_proof,'Campus Walk Owner',OWNER_ATTESTATION)

class ModernLocalReceiptFixture(unittest.TestCase):
    def test_complete_local_receipt_and_tamper_detection(self):
        import m19_acceptance_r18 as scanner
        from release_gate_m18 import required_native_checks
        f=NativeReadinessReceiptM18Tests();f.setUp();self.addCleanup(f.doCleanups)
        package=f.package;run=f.run
        (package/'handoff').mkdir();(package/'handoff/R18_INTEGRATION_SCOPE.json').write_text('{}')
        (package/'handoff/R20_NATIVE_MIGRATION_CONTRACT.json').write_text('{}')
        plan=['accounts.0033_example'];(package/'handoff/R17_COMPLETED_M08_BASELINE.json').write_text(json.dumps({'expected_new_migrations':plan}))
        m19=package/'backend/accounts/reliability_rules_m19.py';m19.parent.mkdir(parents=True);m19.write_text('')
        status=package/'M16_M17_M18_STATUS.json';data=json.loads(status.read_text());data['milestones']['m19']={'source_complete':True};status.write_text(json.dumps(data))
        f.log.write_text(f.log.read_text().replace('Disposable forward and reverse M01 database migration rehearsal','Disposable M08-to-candidate migration and transactional rollback rehearsal'))
        data=json.loads(f.db.read_text());data['snapshot_consistent']=True;f.db.write_text(json.dumps(data))
        migration=run/'m08-to-candidate-rehearsal.json';migration.write_text(json.dumps({'schema':1,'migration_plan':plan,'fixture':'owner_snapshot','forward_migration_passed':True,'rollback_verified':True,'windows_exclusive_handle_exercised':True,'live_database_modified':False,'exact_migration_history_verified':True,'new_migrations':1}))
        evidence=f.root/'synthetic-scanner-fixture';evidence.mkdir();rows=[]
        for step in scanner.STEPS:
            path=evidence/(step+'.txt');path.write_text('SYNTHETIC TEST FIXTURE ONLY; not a real scan')
            rows.append({'step':step,'log':path.name,'exit_code':0,'sha256':sha(path)})
        (evidence/'m19-scanner-evidence.json').write_text(json.dumps({'schema':1,'binding':scanner.binding(package,f.archive_sha),'isolated_synthetic':True,'target':scanner.BASE,'production_authorized':False,'passed':True,'git_head':'a'*40,'git_shallow':False,'images':{'gitleaks':scanner.GITLEAKS,'k6':scanner.K6,'zap':'ghcr.io/zaproxy/zaproxy@sha256:'+'b'*64},'steps':rows}))
        result=build(package,run,f.archive_sha,f.target,f.log,f.validation,f.db,f.legacy,None,None,f.proof,f.cutover_proof,'fixture',OWNER_ATTESTATION,scope='local_sqlite',m19_evidence=evidence,migration_report=migration)
        self.assertEqual(len(result['checks']),13)
        self.assertNotIn('postgres_restore_rehearsal',required_native_checks(package,'local_sqlite'))
        self.assertEqual(validate_native_receipt(package,run,f.archive_sha,f.target,scope='local_sqlite')['evidence_count'],13)
        (run/'zap_passive.txt').write_text('tampered')
        with self.assertRaises(ValueError):validate_native_receipt(package,run,f.archive_sha,f.target,scope='local_sqlite')

if __name__=='__main__':unittest.main()
