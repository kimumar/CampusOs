from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def read(s):return (ROOT/s).read_text()
class FinalContracts(unittest.TestCase):
    def test_installer_guard_and_receipt(self):
        s=read('scripts/Install-CampusWalk-M08-Unified.ps1')
        for x in ('$LiveReleaseAuthorized=$false','-ValidationReceiptPath','-Action Pause','Stop-CWManagedServer','cutover_m08.py','Start-CWManagedServer','-Outcome RollbackVerified','-Outcome Success','receipt.apk_sha256'):self.assertIn(x,s)
    def test_account_scoped_foreground_recovery(self):
        self.assertIn('AcademicRecoveryM08.tick()',read('mobile/lib/main.dart'))
        s=read('mobile/lib/services/academic_recovery_m08.dart')
        for x in ('AuthApi.sessionGeneration','auto_attempt_day','timedRescueMinutes','replaceIfCurrent','editors>0'):self.assertIn(x,s)
    def test_rewards_not_issued(self):
        s=read('backend/accounts/challenge_review_m08.py')
        for x in ('require_owner','select_for_update','source_evidence','reward_authorized\':False'):self.assertIn(x,s)
    def test_research_source_scope(self):
        self.assertIn('euraxess_rows(raw,source.feed_url,hosts)',read('backend/cwic/autonomous_opportunities056.py'))
        self.assertIn("CW_OPPORTUNITIES_EU_TOPIC_DETAILS','0'",read('backend/cwic/eu_funding_discovery_m04.py'))
    def test_supervision_no_claim_theft(self):
        s=read('backend/cwic/supervision_m08.py');self.assertIn('leases_cleared\':0',s);self.assertNotIn('lease_id=\'\'',s)
        self.assertIn("items['worker_claim_supervision_m08']",read('backend/cwic/autopilot052.py'))
