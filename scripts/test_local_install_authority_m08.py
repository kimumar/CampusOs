import json,tempfile,time,unittest,os
from pathlib import Path
from unittest.mock import patch
from local_install_authority_m08 import permit, require_permit,read_legacy,write_new,validate_receipt
from m01_install_transaction import sha

class LocalAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name).resolve()
        env=patch.dict(os.environ,{'LOCALAPPDATA':str(root)});env.start();self.addCleanup(env.stop)
        self.target=root/'target';self.target.mkdir();self.package=root/'package';self.package.mkdir()
        self.run=root/('CampusWalk-M08-Cutover-'+'a'*32);self.run.mkdir();self.digest='b'*64
        self.manifest=self.package/'CANDIDATE_SOURCE_SHA256.json';self.manifest.write_text('{}');self.package_manifest=self.package/'PACKAGE_CONTENT_SHA256.json';self.package_manifest.write_text('{}')
        self.apk=root/'app-debug.apk';self.apk.write_bytes(b'x'*1048576)
        self.row={'schema':2,'native_passed':True,'validated_epoch':time.time(),'archive_sha256':self.digest,'target':str(self.target),'candidate_manifest_sha256':sha(self.manifest),'package_manifest_sha256':sha(self.package_manifest),'apk':str(self.apk),'apk_sha256':sha(self.apk)}
        self.write('validation.json',self.row);self.write('legacy-approved.json',{})
        milestones={name:{'source_complete':True} for name in ('m09_m15','m16','m17','m18')}
        status={'schema':1,'source_complete':True,'milestones':milestones}
        (self.package/'M16_M17_M18_STATUS.json').write_text(json.dumps(status))
        (self.package/'VALIDATION_REPORT.json').write_text(json.dumps({'source_complete':True}))
        evidence=[]
        check_names=('django_system_check','django_migration_rehearsal','django_regression_tests','flutter_analyze','flutter_widget_tests','windows_install_acceptance','windows_recovery_acceptance','postgres_restore_rehearsal','sqlite_database_recovery_rehearsal','legacy_reconciliation_preflight')
        for i,check_name in enumerate(check_names):
            name=f'native-{i}.txt';(self.run/name).write_text(f'accepted fixture {i}')
            evidence.append({'check':check_name,'name':name,'sha256':sha(self.run/name)})
        readiness={'schema':1,'archive_sha256':self.digest,'target':str(self.target),'candidate_manifest_sha256':sha(self.manifest),'package_manifest_sha256':sha(self.package_manifest),'source_status_sha256':sha(self.package/'M16_M17_M18_STATUS.json'),'checks':{name:True for name in check_names},'evidence':evidence,'owner_attestation':'I approve this exact candidate for local installation after reviewing the attached evidence.','attested_by':'owner-test','attested_at':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
        self.write('release-readiness.json',readiness)
        self.proof={'schema':1,'verified':True,'verified_epoch':time.time(),'listener_pid':10,'target':str(self.target),'method':'windows_restart_manager_and_loopback_readiness'};self.write('r10-database-proof.json',self.proof)
    def write(self,n,v):(self.run/n).write_text(json.dumps(v))
    def grant(self):
        with patch('local_install_authority_m08.inventory',return_value={}), patch('check_m01_package.check',return_value={}):return permit(self.package,self.target,self.run,self.digest)
    def read(self):
        with patch.dict(os.environ,{'LOCALAPPDATA':str(self.run.parent)}), patch('check_m01_package.check',return_value={}):return require_permit(self.package,self.target,self.run)
    def test_valid_permit_binds_exact_evidence(self):
        p=self.grant();self.assertTrue(p['local_installation_authorized']);self.assertFalse(p['production_authorized']);self.assertEqual(self.read(),p)
    def test_stale_native_acceptance_refused(self):
        self.row['validated_epoch']-=7201;self.write('validation.json',self.row)
        with self.assertRaises(ValueError):self.grant()
        self.assertFalse((self.run/'local-authorization.json').exists())
    def test_database_proof_required(self):
        self.proof['verified']=False;self.write('r10-database-proof.json',self.proof)
        with self.assertRaises(ValueError):self.grant()
    def test_legacy_drift_before_authorization(self):
        with patch('local_install_authority_m08.inventory',return_value={'changed':'c'*64}), patch('check_m01_package.check',return_value={}):
            with self.assertRaises(ValueError):permit(self.package,self.target,self.run,self.digest)
    def test_legacy_evidence_tamper(self):
        self.grant();self.write('legacy-approved.json',{'changed':'d'*64})
        with self.assertRaises(ValueError):self.read()
    def test_apk_tamper_refused(self):
        self.grant();self.apk.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.read()
    def test_candidate_manifest_tamper(self):
        self.grant();self.manifest.write_text('{"changed":"yes"}')
        with self.assertRaises(ValueError):self.read()
    def test_package_manifest_tamper(self):
        self.grant();self.package_manifest.write_text('{"changed":"yes"}')
        with self.assertRaises(ValueError):self.read()
    def test_no_permission_without_receipt(self):
        (self.run/'validation.json').unlink()
        with self.assertRaises((ValueError,OSError)):self.grant()
    def test_release_gate_refuses_missing_native_evidence(self):
        (self.run/'release-readiness.json').unlink()
        with self.assertRaises((ValueError,OSError)):self.grant()
        self.assertFalse((self.run/'local-authorization.json').exists())
    def test_empty_legacy_inventory_supported(self):self.assertEqual(read_legacy(self.run/'legacy-approved.json'),{})
    def test_no_authorization_without_exact_evidence(self):
        s=(Path(__file__).parent/'Install-CampusWalk-M08-Unified.ps1').read_text()
        self.assertLess(s.index('-ValidationReceiptPath $receiptPath'),s.index('$authority permit'))
        self.assertLess(s.index('$authority permit'),s.index('-Action Pause'))
        self.assertLess(s.index('-Action Pause'),s.index('Stop-CWManagedServer'))
        self.assertIn('--verify-safe-abort',s)
    def test_cutover_takes_locked_backup_before_reconciliation(self):
        s=(Path(__file__).parent/'cutover_m08.py').read_text()
        i=s.index('# Acquire the exclusive handle BEFORE')
        self.assertLess(s.index('locked.copy_to',i),s.index('reconciliation.prepare()',i))
        self.assertIn("phase in (None,'prepared') and guard() and locked.digest()==original",s)
    def test_worker_resume_intents_before_launch(self):
        s=(Path(__file__).parent/'CampusWalk-WorkerGuard056y.ps1').read_text()
        self.assertLess(s.index("Write-CWResumeLaunchIntent ('task-'+$prior.Key)"),s.index('Start-ScheduledTask -TaskName $prior.Name'))
        self.assertIn('Earlier $Name launch intent is ambiguous',s)
        self.assertIn('resume-intent.json',s)
        r=(Path(__file__).parent/'Recover-CampusWalk-M08.ps1').read_text()
        self.assertIn('Original journal guard evidence changed',r)
        self.assertIn('candidate_worker_resume_intent',r)
