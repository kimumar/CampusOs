import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class HostSupervisionM17SourceTests(unittest.TestCase):
    def test_database_fencing_model_and_migration_exist(self):
        models=(ROOT/'backend/cwic/models.py').read_text()
        migration=(ROOT/'backend/cwic/migrations/0046_host_supervision_fencing_m17.py').read_text()
        self.assertIn('class HostSupervisorLeaseM17',models)
        self.assertIn('lease_fencing_token',models)
        self.assertIn('lease_host_fencing_token',models)
        self.assertIn('CreateModel',migration)
        self.assertIn('cwic_host_m17_fence_positive',migration)

    def test_claim_and_completion_are_fenced(self):
        control=(ROOT/'backend/cwic/task_control_m07.py').read_text()
        autopilot=(ROOT/'backend/cwic/autopilot052.py').read_text()
        self.assertIn("lease_fencing_token=F('lease_fencing_token')+1",control)
        self.assertIn('HostSupervisorLeaseM17.objects.select_for_update',control)
        self.assertIn('complete_claim(row,lease',autopilot)
        self.assertIn('release_claim(row,lease',autopilot)
        self.assertIn('lease_fencing_token=row.lease_fencing_token',control)
        self.assertIn('lease_host_fencing_token=row.lease_host_fencing_token',control)

    def test_independent_agent_and_windows_registration_exist(self):
        service=(ROOT/'backend/cwic/host_supervision_m17.py').read_text()
        command=(ROOT/'backend/cwic/management/commands/cwic_host_supervisor_m17.py').read_text()
        register=(ROOT/'scripts/Register-CampusWalk-HostSupervisor-M17.ps1').read_text()
        self.assertIn('def heartbeat_once',service)
        self.assertIn('def reconcile_inherited_workers',service)
        self.assertIn('--loop',command)
        self.assertIn('Register-ScheduledTask',register)
        self.assertNotIn('Stop-Process',register)
        self.assertNotIn('os.kill(',service)

    def test_fencing_is_opt_in_until_all_hosts_are_ready(self):
        settings=(ROOT/'backend/config/settings.py').read_text()
        service=(ROOT/'backend/cwic/host_supervision_m17.py').read_text()
        control=(ROOT/'backend/cwic/task_control_m07.py').read_text()
        self.assertIn("CW_M17_HOST_FENCING_REQUIRED = os.environ.get('CW_M17_HOST_FENCING_REQUIRED','0') == '1'",settings)
        self.assertIn("getattr(settings,'CW_M17_HOST_FENCING_REQUIRED',False)",control)
        self.assertIn('def host_fencing_required',service)
        self.assertIn("connection.vendor!='postgresql'",control)
        self.assertIn("connection.vendor != 'postgresql'",service)

if __name__=='__main__':unittest.main()
