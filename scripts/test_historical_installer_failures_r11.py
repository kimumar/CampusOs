import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class HistoricalInstallerFailureGuards(unittest.TestCase):
    def test_transcript_and_native_tee_use_distinct_log_paths(self):
        text=(ROOT/'scripts/Install-CampusWalk-05611B.ps1').read_text(encoding='utf-8')
        self.assertIn('Start-Transcript -Path $LogPath',text)
        self.assertIn('$NativeLogPath = Join-Path $LogDirectory',text)
        self.assertIn('Tee-Object -FilePath $NativeLogPath',text)
        self.assertNotIn('Tee-Object -FilePath $LogPath',text)
    def test_managed_server_exit_is_waited_before_exclusive_database_open(self):
        text=(ROOT/'scripts/Managed-CampusWalk-Server-M08.ps1').read_text(encoding='utf-8')
        stop=text.split('function Stop-CWManagedServer',1)[1].split('function Confirm-CWCandidateDatabase',1)[0]
        self.assertIn('Get-Process -Id $p.ProcessId',stop)
        self.assertIn('Managed server process did not exit',stop)
        self.assertIn('stillRunning.StartTime.ToUniversalTime()',stop)
    def test_old_05611b_installer_cannot_bypass_unified_gate(self):
        text=(ROOT/'scripts/Install-CampusWalk-05611B.ps1').read_text(encoding='utf-8')
        self.assertIn('Live migration and installation are not authorized',text)
