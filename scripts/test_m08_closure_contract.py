"""Source contracts only; separate runtime gates remain required."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def read(name):return (ROOT/name).read_text(encoding='utf-8')
class ClosureContracts(unittest.TestCase):
    def test_live_guard_retained_and_windows_rehearsal(self):
        self.assertIn('Live migration and installation are not authorized',read('scripts/Install-CampusWalk-05611B.ps1'))
        s=read('scripts/rehearse_m01_migration.py');self.assertIn('windows_exclusive_database(db)',s);self.assertIn("'windows_exclusive_handle_exercised'",s)
    def test_scoped_server_helpers(self):
        s=read('scripts/Managed-CampusWalk-Server-M08.ps1')
        for token in ('Assert-CWServerMaintenance','Get-CWVerifiedServerListener','CreationDate','ActiveHash','Stop-Process -InputObject $process','Test-CWManagedServerHealth $Profile.IP'):self.assertIn(token,s)
    def test_retention_separate_consent_and_attempt(self):
        s=read('backend/accounts/retention_push_m08.py')
        for token in ("CW_RETENTION_PUSH_ENABLED','0'",'purpose_allowed(user,PURPOSE)','opted_in=True','remote_enabled=True','timedelta(days=7)','select_for_update()','Commit reservation before network','checkpoint();project,access=credentials()'):self.assertIn(token,s)
        self.assertIn("items['student_retention_push_m08']",read('backend/cwic/autopilot052.py'))
    def test_m04_independent_verification(self):
        self.assertIn('official_url=a.opportunity.source_url',read('backend/cwic/opportunity_service054.py'))
        self.assertIn('same_page_detail(raw,official_url,hosts,title)',read('backend/cwic/opportunity_rules054.py'))
    def test_finance_reconciliation_and_worker_claim(self):
        self.assertIn('paystack_bank_matches(',read('backend/accounts/withdrawals_m01.py'))
        self.assertIn('lease_until__gt=now',read('backend/cwic/task_control_m07.py'))
        self.assertIn('lease_until__gt=finished',read('backend/cwic/task_control_m07.py'))
        self.assertIn('complete_claim(row,lease',read('backend/cwic/autopilot052.py'))
    def test_resume_and_renewal(self):
        self.assertIn('AppLifecycleState.resumed',read('mobile/lib/screens/academic_intelligence_m02.dart'))
        self.assertIn('Prior funded period must end before renewal activation',read('backend/accounts/sponsorship_m05.py'))
