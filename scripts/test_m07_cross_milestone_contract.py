from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text(encoding='utf-8')
class CrossMilestoneContracts(unittest.TestCase):
    def test_scoped_control_claim_and_checkpoint(self):
        source=read('backend/cwic/task_control_m07.py')
        self.assertIn('details__lease=lease',source)
        self.assertIn('select_for_update()',source)
        self.assertIn('PROTECTED',source)
        self.assertIn('except TaskStop:',read('backend/cwic/autopilot052.py'))
        self.assertIn('check_cycle_lock()',read('backend/accounts/worker_run056y.py'))
        self.assertIn('pg_backend_pid()',read('backend/cwic/worker_lock_m07.py'))
    def test_structured_discovery_is_independently_verified(self):
        for file in ('discovery_service053.py','autonomous_opportunities056.py'):
            self.assertIn('structured_rows(raw,source.feed_url,hosts)',read('backend/cwic/'+file))
        self.assertIn('result=assess(raw',read('backend/cwic/opportunity_service054.py'))
    def test_sponsor_return_and_renewal_gates(self):
        src=read('backend/accounts/sponsorship_m05.py')
        self.assertIn('row.seats.exists()',src)
        self.assertIn('source_evidence(evidence)',src)
        self.assertIn('sponsor:renewal-draft:',src)
        self.assertIn('require_enabled(actor)',src.split('def refund_unused',1)[1])
    def test_retention_home_consent_and_partial_rescue(self):
        src=read('mobile/lib/widgets/retention_home_m03.dart')
        self.assertIn("data['opted_in']==true",src)
        self.assertIn('epoch==AuthApi.sessionGeneration',src)
        self.assertIn('RetentionHomeM03(active:widget.active)',read('mobile/lib/screens/home_screen.dart'))
        self.assertIn('timedMinutes:AcademicM02Rules.timedRescueMinutes',read('mobile/lib/services/study_mission_storage.dart'))
    def test_new_finance_and_question_access(self):
        self.assertIn('google_bank_matches(',read('backend/accounts/withdrawals_m01.py'))
        self.assertIn('@transaction.atomic\ndef score',read('backend/accounts/question_catalogue_m02.py'))
        self.assertIn('Live migration and installation are not authorized',read('scripts/Install-CampusWalk-05611B.ps1'))
