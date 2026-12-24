"""Exercise the non-waivable preinstallation block with synthetic local packages."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from release_gate_m18 import require_reviewed_artifacts, validate_native_receipt, inspect, ARTIFACT_GATE_PATH

class ExternalArtifactGate(unittest.TestCase):
    def setUp(self):
        self.temp=self.enterContext(tempfile.TemporaryDirectory()); self.root=Path(self.temp)
        (self.root/'handoff').mkdir(); self.report=self.root/'VALIDATION_REPORT.json'; self.marker=self.root/ARTIFACT_GATE_PATH
    def test_historical_revision_unchanged(self):
        self.report.write_text(json.dumps({'release_revision':'R276'}));require_reviewed_artifacts(self.root)
    def test_current_revision_without_marker_still_blocks(self):
        for rev in ('R277','R278','R300'):
            self.report.write_text(json.dumps({'release_revision':rev,'installation_authorized':True}))
            with self.assertRaisesRegex(ValueError,'certification pending'):require_reviewed_artifacts(self.root)
    def test_marker_cannot_be_cleared_with_a_boolean(self):
        self.report.write_text(json.dumps({'release_revision':'R276'}));self.marker.write_text('{"approved":true,"accepted":true}')
        with self.assertRaisesRegex(ValueError,'certification pending'):require_reviewed_artifacts(self.root)
    def test_all_scopes_refused_before_native_or_owner_risk_receipt(self):
        self.marker.write_text('{}')
        for scope in ('full','local_sqlite','local_sqlite_owner_risk'):
            with patch('release_gate_m18.source_readiness') as check:
                with self.assertRaisesRegex(ValueError,'certification pending'):validate_native_receipt(self.root,self.root,'a'*64,self.root,scope=scope)
                check.assert_not_called()
            with self.assertRaisesRegex(ValueError,'certification pending'):inspect(self.root,scope)
    def test_installer_blocks_before_worker_pause(self):
        s=(Path(__file__).parent/'Install-CampusWalk-M08-Unified.ps1').read_text()
        self.assertLess(s.index('APPROVED_ARTIFACT_DEFERRAL_R277.json'),s.index('-Action Pause'))
if __name__=='__main__':unittest.main()
