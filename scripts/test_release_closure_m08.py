import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from export_release_source_m08 import export
ROOT=Path(__file__).resolve().parents[1]

class ExportTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.pkg=self.root/'package';self.pkg.mkdir();self.dest=self.root/'export'
    def make(self, path='backend/a.py', content=b'x=1\n'):
        p=self.pkg/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content)
        (self.pkg/'CANDIDATE_SOURCE_SHA256.json').write_text(json.dumps({path:hashlib.sha256(content).hexdigest()}))
    def run_export(self):
        with patch('export_release_source_m08.check'),patch('export_release_source_m08.audit',return_value={'findings':[]}):return export(self.pkg,self.dest)
    def test_exact_export(self):
        self.make();(self.pkg/'private-history.zip').write_bytes(b'not source');r=self.run_export();self.assertEqual((self.dest/'backend/a.py').read_bytes(),b'x=1\n');self.assertFalse((self.dest/'private-history.zip').exists());self.assertFalse(r['production_authorized'])
    def test_existing_destination_unchanged(self):
        self.make();self.dest.mkdir();(self.dest/'keep').write_text('keep');self.assertRaises(ValueError,self.run_export);self.assertEqual((self.dest/'keep').read_text(),'keep')
    def test_private_candidate_refused(self):
        self.make('backend/.env',b'fixture');self.assertRaises(ValueError,self.run_export);self.assertFalse(self.dest.exists())
    def test_changed_bytes_refused(self):
        self.make();(self.pkg/'backend/a.py').write_bytes(b'x=2');self.assertRaises(ValueError,self.run_export)
    def test_secret_refused(self):
        self.make(content=b'x="ghp_'+b'a'*36+b'"');self.assertRaises(ValueError,self.run_export)
    def test_receipt_path_forwarded_and_checked(self):
        scoped=(ROOT/'scripts/Invoke-CampusWalk-ScopedValidation.ps1').read_text();unified=(ROOT/'scripts/Install-CampusWalk-M08-Unified.ps1').read_text();self.assertIn("'-ValidationReceiptPath',$Receipt",scoped);self.assertIn('$opts.ValidationReceiptPath=$ValidationReceiptPath',unified);self.assertLess(scoped.index('WORKERS RESTORED'),scoped.index('Private validated debug APK retained'));self.assertIn('$LiveReleaseAuthorized=$false',unified)
    def test_worker_restore_only_before_shared_static(self):
        deploy=(ROOT/'deploy048/deploy.sh').read_text()
        self.assertLess(deploy.index('cw_restore_armed=1'),deploy.index('snapshot048.sh once'))
        self.assertLess(deploy.index('journal bind-runtime'),deploy.index('journal advance "$sha" switch_intent'))
        self.assertLess(deploy.index('journal advance "$sha" switch_intent'),deploy.index('web python manage.py collectstatic'))
        self.assertLess(deploy.index('web python manage.py collectstatic'),deploy.index('compose up -d --no-deps --wait --wait-timeout 180 web proxy backup'))
        self.assertIn('journal recovery-values "$sha" >/dev/null 2>&1',deploy)
        self.assertLess(deploy.index('release_gate056.py production'),deploy.index('source "$root/deploy048/worker-restore'))

class WorkerRestoreFixtures(unittest.TestCase):
    def fixture(self, scenario):
        import os,shutil,subprocess
        from test_engineering056 import select_bash
        roots=[Path(os.environ[k])/'Git' for k in ('ProgramFiles','ProgramFiles(x86)','ProgramW6432') if os.environ.get(k)]
        if os.environ.get('LOCALAPPDATA'):roots.append(Path(os.environ['LOCALAPPDATA'])/'Programs/Git')
        bash=select_bash(shutil.which('git'),os.name=='nt',roots)
        # All Docker and Compose operations are mocked as shell functions.
        script=r'''
set -eu
source deploy048/worker-restore-pre-switch-m08.sh
old=aaaaaaaaaaaa
worker=bbbbbbbbbbbb
other=cccccccccccc
scenario=$1
mock_running=true
compose(){
    local service=${@: -1}
    case "$service" in
      web) echo "$old";;
      worker) if [[ "$scenario" == changed && "$mock_running" == false ]]; then echo "$other"; else echo "$worker"; fi;;
      autopilot|supervisor) :;;
      *) return 1;;
    esac
}
docker(){
    [[ "$1" == --host && "$2" == unix:///var/run/docker.sock ]] || return 1
    shift 2
    if [[ "$1" == start ]]; then
        [[ "$2" == "$worker" ]] || return 1
        echo STARTED >&2; mock_running=true; return
    fi
    [[ "$1" == inspect ]] || return 1
    if [[ "$4" == "$old" ]]; then
        if [[ "$scenario" == unhealthy ]]; then echo unhealthy; else echo healthy; fi
    else echo "$mock_running"; fi
}
cw_capture_worker_ids
[[ ${#CW_PREVIOUS_WORKERS[@]} == 1 ]]
mock_running=false
if cw_restore_pre_switch_workers; then echo restored; else echo refused; fi
'''
        # Avoid inherited shell initialization; fixture functions cannot invoke real Docker.
        env={k:v for k,v in os.environ.items() if k not in ('BASH_ENV','ENV','CDPATH','SHELLOPTS','BASHOPTS') and not k.startswith('BASH_FUNC_')}
        return subprocess.run([bash,'--noprofile','--norc','-c',script,'fixture',scenario],cwd=ROOT,env=env,capture_output=True,text=True,timeout=20)
    def test_restore_unchanged_worker(self):
        r=self.fixture('healthy');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('restored',r.stdout);self.assertIn('STARTED',r.stderr)
    def test_changed_identity_no_restart(self):
        r=self.fixture('changed');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('refused',r.stdout);self.assertNotIn('STARTED',r.stderr)
    def test_unhealthy_web_no_restart(self):
        r=self.fixture('unhealthy');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('refused',r.stdout);self.assertNotIn('STARTED',r.stderr)
