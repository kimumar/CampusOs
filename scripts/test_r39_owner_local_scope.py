"""Synthetic receipt fixtures only; no real Windows/device/scanner acceptance claimed."""
import json, unittest
from pathlib import Path
from unittest.mock import patch
import test_native_readiness_receipt_m18 as fixture_module
from release_gate_m18 import (OWNER_RISK_SCOPE, OWNER_RISK_ATTESTATION, DEFERRED_SCANS,
                              required_native_checks, validate_native_receipt, source_readiness)
from native_readiness_receipt_m18 import build, OWNER_ATTESTATION
from m01_install_transaction import sha

class OwnerLocalScopeTests(unittest.TestCase):
    def setUp(self):
        f=self.f=fixture_module.NativeReadinessReceiptM18Tests();f.setUp();self.addCleanup(f.doCleanups)
        p=f.package;r=f.run
        (p/'handoff').mkdir();(p/'handoff/R18_INTEGRATION_SCOPE.json').write_text('{}')
        (p/'handoff/R39_OWNER_LOCAL_RISK_SCOPE.json').write_text(json.dumps({'scope':OWNER_RISK_SCOPE}))
        (p/'handoff/R20_NATIVE_MIGRATION_CONTRACT.json').write_text('{}')
        plan=['accounts.0033_example'];(p/'handoff/R17_COMPLETED_M08_BASELINE.json').write_text(json.dumps({'expected_new_migrations':plan}))
        m19=p/'backend/accounts/reliability_rules_m19.py';m19.parent.mkdir(parents=True);m19.write_text('')
        status=p/'M16_M17_M18_STATUS.json';data=json.loads(status.read_text());data['source_complete']=False;data['milestones']['m19']={'source_complete':False};status.write_text(json.dumps(data))
        f.log.write_text(f.log.read_text().replace('Disposable forward and reverse M01 database migration rehearsal','Disposable M08-to-candidate migration and transactional rollback rehearsal'))
        data=json.loads(f.db.read_text());data['snapshot_consistent']=True;f.db.write_text(json.dumps(data))
        self.migration=r/'m08-to-candidate-rehearsal.json';self.migration.write_text(json.dumps({'schema':1,'migration_plan':plan,'fixture':'owner_snapshot','forward_migration_passed':True,'rollback_verified':True,'windows_exclusive_handle_exercised':True,'live_database_modified':False,'exact_migration_history_verified':True,'new_migrations':1}))
    def assemble(self,attestation=OWNER_RISK_ATTESTATION):
        f=self.f
        return build(f.package,f.run,f.archive_sha,f.target,f.log,f.validation,f.db,f.legacy,None,None,f.proof,f.cutover_proof,'fixture',attestation,scope=OWNER_RISK_SCOPE,migration_report=self.migration)
    def validate(self,scope=OWNER_RISK_SCOPE):
        f=self.f;return validate_native_receipt(f.package,f.run,f.archive_sha,f.target,scope=scope)
    def test_explicit_scope_preserves_source_and_scanner_truth(self):
        self.assemble();f=self.f
        result=self.validate();self.assertEqual(result['evidence_count'],10)
        self.assertFalse(result['production_authorized']);self.assertFalse(result['local_installation_authorized'])
        self.assertFalse(source_readiness(f.package)['source_complete'])
        receipt=json.loads((f.run/'release-readiness.json').read_text())
        self.assertEqual(set(receipt['owner_risk']['deferred_checks']),set(DEFERRED_SCANS))
        self.assertTrue(set(DEFERRED_SCANS).isdisjoint(receipt['checks']))
        self.assertIn('m08_to_candidate_migration',receipt['checks'])
        self.assertTrue(set(DEFERRED_SCANS)<=set(required_native_checks(f.package,'local_sqlite')))
        with self.assertRaises(ValueError):self.validate('local_sqlite')
        with self.assertRaises(ValueError):self.validate('full')
    def test_wrong_attestation_rejected(self):
        with self.assertRaises(ValueError):self.assemble(OWNER_ATTESTATION)
    def test_failed_native_log_rejected(self):
        self.f.log.write_text(self.f.log.read_text().replace('EXIT CODE: 0','EXIT CODE: 1',1))
        with self.assertRaises(ValueError):self.assemble()
    def test_migration_rollback_failure_rejected(self):
        data=json.loads(self.migration.read_text());data['rollback_verified']=False;self.migration.write_text(json.dumps(data))
        with self.assertRaises(ValueError):self.assemble()
    def test_tampered_risk_disclosure_rejected(self):
        self.assemble();p=self.f.run/'release-readiness.json';row=json.loads(p.read_text());row['owner_risk']['deferred_checks']=[];p.write_text(json.dumps(row))
        with self.assertRaises(ValueError):self.validate()
    def test_tampered_native_migration_rejected(self):
        self.assemble();self.migration.write_text('{}')
        with self.assertRaises(ValueError):self.validate()
    def test_missing_scope_marker_rejected(self):
        (self.f.package/'handoff/R39_OWNER_LOCAL_RISK_SCOPE.json').unlink()
        with self.assertRaises(ValueError):self.assemble()
    def test_scan_pass_claim_rejected(self):
        self.assemble();p=self.f.run/'release-readiness.json';row=json.loads(p.read_text());row['checks']['zap_security']=True;p.write_text(json.dumps(row))
        with self.assertRaises(ValueError):self.validate()
    def test_coordinator_preserves_mandatory_checks_before_pause(self):
        s=(Path(__file__).parent/'Install-CampusWalk-M08-Unified.ps1').read_text()
        pause=s.index('-Action Pause')
        for token in ('database_recovery_m18.py','legacy_reconciliation_acceptance_m18.py','native_preflight_m08.py','native_readiness_receipt_m18.py','permit --package'):
            self.assertLess(s.index(token),pause)
        self.assertIn('OwnerRiskLocal -and !$LocalSQLiteAcceptance',s)

if __name__=='__main__':unittest.main()
