"""Offline engineering audit tests. No network, repository, or live DB."""
import tempfile
import unittest
from pathlib import Path
from engineering_audit056 import audit, DIRECTORIES, unsafe_path

class EngineeringAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for directory in DIRECTORIES:
            (self.root / directory).mkdir(parents=True, exist_ok=True)

    def test_clean_and_inventory(self):
        (self.root / 'backend/example.py').write_text('x=1\n')
        report = audit(self.root)
        self.assertTrue(report['eligible_for_manual_review'])
        self.assertFalse(report['production_authorized'])
        self.assertEqual(report['files'], 1)
        self.assertEqual(len(report['sha256']['backend/example.py']), 64)

    def test_private_and_generated_paths(self):
        for path in ('backend/.env', 'backend/private.sqlite3-wal', 'mobile/android/key.properties', 'mobile/.dart_tool/config.json', 'backend/credentials.json'):
            self.assertTrue(unsafe_path(Path(path)))
        self.assertFalse(unsafe_path(Path('deploy048/.env.production.example')))
        (self.root / 'backend/private.db').write_bytes(b'private fixture')
        self.assertFalse(audit(self.root)['eligible_for_manual_review'])

    def test_secret_and_syntax_findings_no_contents(self):
        secret = 'ghp_' + 'a' * 36
        (self.root / 'backend/example.py').write_text('x = '+repr(secret)+'\n')
        (self.root / 'backend/invalid.py').write_text('def =')
        findings = audit(self.root)['findings']
        self.assertEqual({r['reason'] for r in findings}, {'GitHub token', 'Python syntax error'})
        self.assertNotIn(secret, str(findings))

    def test_symlink_refused(self):
        path = self.root / 'outside'
        path.write_text('not source')
        (self.root / 'backend/link.py').symlink_to(path)
        self.assertFalse(audit(self.root)['eligible_for_manual_review'])

    def test_legacy_tree_out_of_scope(self):
        (self.root / 'legacy').mkdir()
        (self.root / 'legacy/private.db').write_bytes(b'fixture')
        self.assertEqual(audit(self.root)['files'], 0)
        self.assertFalse(audit(self.root)['production_authorized'])

def select_bash(git_path, windows, install_roots=()):
    """Never invoke the Windows System32 WSL launcher for a Git Bash fixture."""
    import shutil
    if not windows:
        bash = shutil.which('bash')
        if not bash:
            raise RuntimeError('Bash is required for deployment safety fixtures')
        return bash
    roots = list(Path(git_path).parents[:3]) if git_path else []
    roots.extend(Path(root) for root in install_roots if root)
    for root in roots:
        # Git for Windows distribution, not an arbitrary PATH bash.exe.
        candidate = root / 'bin' / 'bash.exe'
        if candidate.is_file() and (root / 'usr' / 'bin' / 'bash.exe').is_file():
            return str(candidate)
    raise RuntimeError('Git for Windows Bash not found; install/repair Git for Windows (not WSL), then rerun the full engineering gate')


class DeploymentSafetyTests(unittest.TestCase):
    def setUp(self):
        import os, shutil, sys
        self.source = Path(__file__).resolve().parent.parent
        git = shutil.which('git')
        if not git:
            self.fail('Git is required for deployment safety fixtures')
        self.git = git
        roots = [Path(os.environ[k]) / 'Git' for k in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432') if os.environ.get(k)]
        if os.environ.get('LOCALAPPDATA'):
            roots.append(Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Git')
        self.bash = select_bash(git, os.name == 'nt', roots)
        self.temp = tempfile.TemporaryDirectory(prefix='cw shell fixture ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / 'repo'; self.repo.mkdir()
        self.tools = self.root / 'tools'; self.tools.mkdir()
        self.marker = self.root / 'docker-called'
        self.gpg_marker = self.root / 'gpg-called'
        self.env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_') and k not in ('BASH_ENV','ENV','CDPATH','SHELLOPTS','BASHOPTS') and not k.startswith('BASH_FUNC_')}
        empty_config = self.root / 'empty-gitconfig'; empty_config.touch()
        self.env.update(CW_TEST_PYTHON=Path(sys.executable).as_posix(), CW_TEST_GIT=Path(git).as_posix(), GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=str(empty_config), GIT_TERMINAL_PROMPT='0')
        # Files must have LF shebangs even on Windows. Paths are resolved by the
        # selected Bash, not by Windows PATH separators or a WSL mount mapping.
        self.stub('python3', 'exec "$CW_TEST_PYTHON" "$@"')
        self.stub('git', 'exec "$CW_TEST_GIT" "$@"')
        self.stub('docker', 'printf called > "$CW_TEST_MARKER"; exit 99')
        self.stub('gpg', 'printf called > "$CW_TEST_GPG_MARKER"; exit 99')

    def stub(self, name, body):
        p = self.tools / name
        p.write_bytes(('#!/bin/sh\n' + body + '\n').encode('ascii'))
        p.chmod(0o700)

    def run_shell(self, *args):
        import subprocess
        # Shell-local absolute paths and executable stubs avoid touching Docker,
        # GPG, or the Microsoft Store Python alias on either platform.
        setup = r'''
set -eu
tools=$(cd ../tools && pwd -P)
export PATH="$tools:/usr/bin:/bin:$PATH"
export CW_TEST_MARKER="$PWD/../docker-called"
export CW_TEST_GPG_MARKER="$PWD/../gpg-called"
for tool in docker gpg python3 git; do
  [[ $(command -v "$tool") == "$tools/$tool" ]] || { echo "Fixture tool isolation failed: $tool" >&2; exit 97; }
done
exec "$BASH" --noprofile --norc "$@"
'''
        return subprocess.run([self.bash, '--noprofile', '--norc', '-c', setup, 'cw-fixture', *args], cwd=self.repo, env=self.env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)

    def assert_denied(self, result, message, stream):
        self.assertFalse(self.marker.exists(), 'Docker was reached before the guard')
        self.assertFalse(self.gpg_marker.exists(), 'GPG was reached before the guard')
        diagnostics = f'fixture exit={result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}'
        self.assertEqual(result.returncode, 2, diagnostics)
        self.assertIn(message, getattr(result, stream), diagnostics)

    def test_deployment_gate_precedes_any_deploy_action(self):
        import subprocess, shutil
        p = self.repo
        (p/'deploy048').mkdir(); (p/'backend/cwic').mkdir(parents=True)
        shutil.copyfile(self.source/'deploy048/deploy.sh',p/'deploy048/deploy.sh')
        (p/'backend/cwic/release_gate056.py').write_bytes(b'print("synthetic gate denied"); raise SystemExit(2)\n')
        def git(*args):
            return subprocess.run([self.git, *args],cwd=p,env=self.env,check=True,capture_output=True,text=True).stdout.strip()
        git('init','-q'); git('config','core.autocrlf','false'); git('add','.')
        git('-c','user.name=Test','-c','user.email=test@example.test','-c','commit.gpgsign=false','commit','-qm','fixture')
        sha=git('rev-parse','HEAD')
        self.assert_denied(self.run_shell('deploy048/deploy.sh','deploy',sha),'synthetic gate denied','stdout')

    def test_wrong_restore_digest_precedes_docker(self):
        import shutil
        (self.repo/'fixture.gpg').write_bytes(b'synthetic ciphertext')
        shutil.copyfile(self.source/'scripts/restore_rehearsal056.sh', self.repo/'restore.sh')
        self.assert_denied(self.run_shell('restore.sh','--isolated-rehearsal','fixture.gpg','0'*64),'digest mismatch','stderr')


class ShellDiscoveryTests(unittest.TestCase):
    def test_windows_prefers_git_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'Git'
            for name in ('cmd/git.exe','bin/bash.exe','usr/bin/bash.exe'):
                p=root/name; p.parent.mkdir(parents=True,exist_ok=True); p.touch()
            self.assertEqual(select_bash(root/'cmd/git.exe',True),str(root/'bin/bash.exe'))
    def test_windows_rejects_unpaired_bash_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'bin').mkdir(); (root/'bin/bash.exe').touch()
            with self.assertRaisesRegex(RuntimeError,'Git for Windows'):
                select_bash(None,True,[root])
