from unittest.mock import patch
import os
import json
import tempfile
import unittest
from pathlib import Path
from release_gate_m18 import source_readiness, validate_native_receipt, required_native_checks, REQUIRED_NATIVE_CHECKS, M19_NATIVE_CHECKS
from m01_install_transaction import sha

class ReleaseGateM18Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);root=Path(t.name)
        env=patch.dict(os.environ,{'LOCALAPPDATA':str(root)});env.start();self.addCleanup(env.stop)
        self.package=root/'package';self.package.mkdir();self.run=root/('CampusWalk-M08-Cutover-'+'b'*32);self.run.mkdir();self.target=root/'target';self.target.mkdir()
        (self.package/'CANDIDATE_SOURCE_SHA256.json').write_text('{}')
        (self.package/'PACKAGE_CONTENT_SHA256.json').write_text('{}')
        self.status=self.package/'M16_M17_M18_STATUS.json'
        self.report=self.package/'VALIDATION_REPORT.json'
        self.set_source(True)
        self.archive_sha='a'*64
        evidence=[]
        check_names=('django_system_check','django_migration_rehearsal','django_regression_tests','flutter_analyze','flutter_widget_tests','windows_install_acceptance','windows_recovery_acceptance','postgres_restore_rehearsal','sqlite_database_recovery_rehearsal','legacy_reconciliation_preflight')
        for i,check_name in enumerate(check_names):
            p=self.run/f'evidence-{i}.txt';p.write_text(f'accepted {i}')
            evidence.append({'check':check_name,'name':p.name,'sha256':sha(p)})
        self.receipt={'schema':1,'archive_sha256':self.archive_sha,'target':str(self.target),'candidate_manifest_sha256':sha(self.package/'CANDIDATE_SOURCE_SHA256.json'),'package_manifest_sha256':sha(self.package/'PACKAGE_CONTENT_SHA256.json'),'source_status_sha256':sha(self.status),'checks':{name:True for name in ('django_system_check','django_migration_rehearsal','django_regression_tests','flutter_analyze','flutter_widget_tests','windows_install_acceptance','windows_recovery_acceptance','postgres_restore_rehearsal','sqlite_database_recovery_rehearsal','legacy_reconciliation_preflight')},'evidence':evidence,'owner_attestation':'I approve this exact candidate for local installation after reviewing the attached evidence.','attested_by':'owner','attested_at':'2026-12-07T17:00:00+01:00'}
        (self.run/'release-readiness.json').write_text(json.dumps(self.receipt))
    def set_source(self,complete):
        (self.status).write_text(json.dumps({'schema':1,'source_complete':complete,'milestones':{n:{'source_complete':complete} for n in ('m09_m15','m16','m17','m18')}}))
        self.report.write_text(json.dumps({'source_complete':complete}))
    def test_incomplete_source_blocks(self):
        self.set_source(False)
        self.assertFalse(source_readiness(self.package)['source_complete'])
        with self.assertRaises(ValueError):validate_native_receipt(self.package,self.run,self.archive_sha,self.target)
    def test_exact_complete_evidence_passes_only_readiness_check(self):
        result=validate_native_receipt(self.package,self.run,self.archive_sha,self.target)
        self.assertEqual(result['evidence_count'],10)
        self.assertFalse(result['local_installation_authorized'])
        self.assertFalse(result['production_authorized'])
    def test_explicit_milestone_gate_cannot_be_hidden_by_aggregate(self):
        data=json.loads(self.status.read_text());data['individual_milestone_closure']={f'm{i:02d}':{'source_complete':True} for i in range(1,20)}
        data['individual_milestone_closure']['m15']['source_complete']=False;self.status.write_text(json.dumps(data))
        self.assertIn('m15',source_readiness(self.package)['blockers'])
        del data['individual_milestone_closure']['m15'];self.status.write_text(json.dumps(data))
        self.assertIn('individual_milestone_inventory_invalid',source_readiness(self.package)['blockers'])
    def test_candidate_hash_mismatch_blocks(self):
        self.receipt['candidate_manifest_sha256']='0'*64;(self.run/'release-readiness.json').write_text(json.dumps(self.receipt))
        with self.assertRaises(ValueError):validate_native_receipt(self.package,self.run,self.archive_sha,self.target)
    def test_evidence_tamper_blocks(self):
        (self.run/'evidence-0.txt').write_text('tampered')
        with self.assertRaises(ValueError):validate_native_receipt(self.package,self.run,self.archive_sha,self.target)
    def test_duplicate_evidence_filename_rejected(self):
        self.receipt['evidence'][1]['name']=self.receipt['evidence'][0]['name']
        self.receipt['evidence'][1]['sha256']=self.receipt['evidence'][0]['sha256']
        (self.run/'release-readiness.json').write_text(json.dumps(self.receipt))
        with self.assertRaisesRegex(ValueError,'duplicate native evidence'):validate_native_receipt(self.package,self.run,self.archive_sha,self.target)
    def test_m19_requirement_inventory_matches_gate(self):
        self.assertEqual(required_native_checks(self.package),REQUIRED_NATIVE_CHECKS)
        p=self.package/'backend/accounts/reliability_rules_m19.py';p.parent.mkdir(parents=True);p.write_text('')
        self.assertEqual(required_native_checks(self.package),REQUIRED_NATIVE_CHECKS+M19_NATIVE_CHECKS)
    def test_installer_source_gate_precedes_worker_pause(self):
        installer=(Path(__file__).parent/'Install-CampusWalk-M08-Unified.ps1').read_text()
        self.assertLess(installer.index('release_gate_m18.py'),installer.index('-Action Pause'))
        self.assertIn('No workers paused',installer)
    def test_recovery_inspector_precedes_recovery_authority(self):
        recovery=(Path(__file__).parent/'Recover-CampusWalk-M08.ps1').read_text()
        self.assertLess(recovery.index('recovery_inspector_m18.py'),recovery.index('local_install_authority_m08.py'))

if __name__=='__main__':unittest.main()
