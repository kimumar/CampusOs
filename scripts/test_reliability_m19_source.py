import json, pathlib, sys, tempfile, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
from release_gate_m18 import source_readiness

class M19Source(unittest.TestCase):
    def test_new_gate_blocks_missing_m19_even_if_old_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp); f=root/'backend/accounts/reliability_rules_m19.py';f.parent.mkdir(parents=True);f.write_text('')
            (root/'M16_M17_M18_STATUS.json').write_text(json.dumps({'schema':1,'source_complete':True,'milestones':{n:{'source_complete':True} for n in ('m09_m15','m16','m17','m18')}}))
            self.assertIn('m19',source_readiness(root)['blockers'])
    def test_isolated_scanner_targets(self):
        workflow=(ROOT/'.github/workflows/campuswalk-reliability-m19.yml').read_text();suite=(ROOT/'scripts/m19/backend_smoke.js').read_text()
        for phrase in ('env -i','fixture.sqlite3','runs-on: ubuntu-latest','persist-credentials: false','--redact=100','--network none','http://127.0.0.1:18765'):
            self.assertIn(phrase,workflow)
        self.assertIn('http://127.0.0.1:18765',suite);self.assertNotIn('__ENV',suite)
    def test_no_new_activation_default(self):
        settings=(ROOT/'backend/config/settings.py').read_text()
        for flag in ('CW_M19_VERIFIED_UPDATE_BUILD','CW_M15_SPONSOR_INSTALLMENTS_ENABLED','CW_M19_EXTERNAL_MONTHLY_COST_KOBO'):
            self.assertIn(f"os.environ.get('{flag}','0')",settings)
    def test_scanner_receipt_required(self):
        source=(ROOT/'scripts/release_gate_m18.py').read_text()
        for key in ('gitleaks_history_and_package','k6_backend','zap_security','m08_to_candidate_migration'):
            self.assertIn(key,source)
