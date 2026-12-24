"""Portable checks for the review-evidence handoff, not a CI/runtime acceptance test."""
import hashlib, subprocess, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class RuntimeReviewEvidence(unittest.TestCase):
    def test_script_shell_syntax(self):
        subprocess.run(['bash','-n',str(ROOT/'scripts/resolve_production_lock_m08.sh')],check=True)
    def test_downloaded_manifest_is_portable(self):
        # Execute the exact checksum command against deliberately synthetic files.
        line=next(l for l in (ROOT/'scripts/resolve_production_lock_m08.sh').read_text().splitlines() if 'sha256sum requirements-linux' in l)
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp);a=parent/'runner';b=parent/'download';a.mkdir();b.mkdir()
            for name in ('requirements-linux-x86_64.lock','resolution.json','wheel-inventory.json'):
                data=('synthetic '+name).encode();(a/name).write_bytes(data);(b/name).write_bytes(data)
            subprocess.run(['bash','-eu','-c','out="$1"; '+line,'bash',str(a)],check=True)
            (b/'sha256.txt').write_bytes((a/'sha256.txt').read_bytes())
            subprocess.run(['sha256sum','-c','sha256.txt'],cwd=b,check=True,capture_output=True)
            (b/'wheel-inventory.json').write_text('modified')
            self.assertNotEqual(subprocess.run(['sha256sum','-c','sha256.txt'],cwd=b,capture_output=True).returncode,0)
    def test_failed_resolution_is_not_success(self):
        # Exercise pipefail with an isolated failing resolver surrogate. No CI
        # run or actual wheel resolution is represented by this test.
        with tempfile.TemporaryDirectory() as tmp:
            result=subprocess.run(['bash','-c','set -euo pipefail; (echo failed-resolution; exit 7) 2>&1 | tee "$1/log"','bash',tmp],capture_output=True)
            self.assertEqual(result.returncode,7);self.assertIn('failed-resolution',(Path(tmp)/'log').read_text())
    def test_workflow_preserves_review_and_failed_execution_logs(self):
        workflow=(ROOT/'.github/workflows/campuswalk-lock-evidence.yml').read_text();python=workflow.split('  flutter-lock:',1)[0]
        for name in ('wheel-inventory.json','resolution.json','sha256.txt','source-commit.txt','python-version.txt','requirements-input-sha256.txt','lock-resolution.log','django-acceptance.txt'):
            self.assertIn(name,python)
        self.assertIn('if: always()',python);self.assertIn('set -euo pipefail',python);self.assertIn('python-version: \'3.12\'',python)
        self.assertIn('manage.py makemigrations --check --dry-run',python);self.assertIn('manage.py test --verbosity 1',python)
        self.assertNotIn('continue-on-error: true',python)
    def test_ci_still_requires_reviewed_hash_lock(self):
        workflow=(ROOT/'.github/workflows/campuswalk-ci.yml').read_text();self.assertIn('requirements-linux-x86_64.lock --check-versions',workflow);self.assertIn('--require-hashes --only-binary=:all:',workflow)
        self.assertIn('postgres:16',workflow);self.assertIn('flutter test --no-pub',workflow)

if __name__=='__main__':unittest.main()
