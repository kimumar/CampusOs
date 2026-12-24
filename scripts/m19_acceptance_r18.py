"""Owner-local scanner runner and exact evidence validator for an isolated Linux host.
No live DB, provider credentials, paid services, or arbitrary scanner target.
A pass attests the specified tools/tests only, not all security or production safety.
"""
import argparse, hashlib, json, os, re, shutil, socket, subprocess, sys, tempfile, time, urllib.request, uuid
from pathlib import Path
from m01_install_transaction import sha
from verify_target05612 import _unsafe
from check_m01_package import check

GITLEAKS='ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:b109bc5f8f76a38196a3e413704fc5b9e3c32360bce4e4b603bd6f45b3721dbb'
K6='ghcr.io/grafana/k6:1.5.0-with-browser@sha256:fa2d06eee516aa1b4ce125f71e19a655c1a0b29c9b1f1f2ea683b26ed504a82c'
ZAP=re.compile(r'ghcr\.io/zaproxy/zaproxy(?::[a-zA-Z0-9._-]+)?@sha256:[a-f0-9]{64}\Z')
STEPS=('gitleaks_history','gitleaks_package','k6_backend','zap_passive','zap_authenticated_active')
BASE='http://127.0.0.1:18765'

def pinned_zap(image):
    if not isinstance(image,str) or not ZAP.fullmatch(image):raise ValueError('Reviewed immutable ZAP image digest required')
    return image

def regular(path):
    path=Path(path).absolute()
    if not path.is_file() or any(_unsafe(p.lstat()) for p in (path,*path.parents)):
        raise ValueError('Unsafe or missing M19 evidence file')
    return path

def binding(package,archive_sha):
    if not re.fullmatch('[a-f0-9]{64}',archive_sha):raise ValueError('Invalid archive SHA-256')
    return {'archive_sha256':archive_sha,'candidate_manifest_sha256':sha(package/'CANDIDATE_SOURCE_SHA256.json'),'package_manifest_sha256':sha(package/'PACKAGE_CONTENT_SHA256.json')}

def validate(package,evidence,archive_sha):
    package=Path(package).resolve();evidence=Path(evidence).absolute()
    report=regular(evidence/'m19-scanner-evidence.json');r=json.loads(report.read_text())
    if r.get('schema')!=1 or r.get('binding')!=binding(package,archive_sha) or r.get('isolated_synthetic') is not True or r.get('target')!=BASE or r.get('production_authorized') is not False or r.get('passed') is not True:raise ValueError('M19 scan did not pass for exact candidate and isolated target')
    if not re.fullmatch('[a-f0-9]{40,64}',str(r.get('git_head',''))) or r.get('git_shallow') is not False:raise ValueError('Full Git history evidence required')
    images=r.get('images',{});pinned_zap(images.get('zap'))
    if images.get('gitleaks')!=GITLEAKS or images.get('k6')!=K6:raise ValueError('Scanner image identity mismatch')
    rows=r.get('steps',[])
    if not isinstance(rows,list) or len(rows)!=len(STEPS) or {x.get('step') for x in rows}!=set(STEPS):raise ValueError('Incomplete scanner checks')
    files=[report]
    for row in rows:
        name=row['step']+'.txt';path=regular(evidence/name)
        if row.get('log')!=name or type(row.get('exit_code')) is not int or row['exit_code']!=0 or sha(path)!=row.get('sha256') or path.stat().st_size<1:raise ValueError('Scanner exit/log verification failed: '+row['step'])
        files.append(path)
    return files

def run(package,archive,expected,git_root,evidence,zap_image):
    if sys.platform!='linux':raise RuntimeError('Scanner runner requires isolated Linux CI or Linux host; not Windows host networking')
    package=Path(package).resolve();archive=regular(archive);git_root=Path(git_root).resolve();evidence=Path(evidence).absolute();pinned_zap(zap_image)
    if sha(archive)!=expected:raise ValueError('Exact archive digest mismatch')
    check(package)
    # Independently authenticate the extracted tree against the original archive, not just self-asserted manifests.
    from exact_artifact_m19_r28 import exact
    exact(archive,package,expected)
    if evidence.exists() or package in evidence.parents or git_root in evidence.parents:raise ValueError('New evidence directory outside source required')
    if not shutil.which('docker') or not shutil.which('git'):raise RuntimeError('Docker and Git required')
    env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','LANG','LC_ALL','TZ','TMPDIR','XDG_RUNTIME_DIR')}
    # Do not permit remote Docker daemons, whose loopback is not this fixture.
    if os.environ.get('DOCKER_HOST') or os.environ.get('DOCKER_CONTEXT'):raise ValueError('Explicit Docker endpoint overrides refused')
    endpoint=subprocess.check_output(['docker','context','inspect','--format','{{.Endpoints.docker.Host}}'],env=env,text=True,timeout=15).strip()
    if not endpoint.startswith('unix://'):raise ValueError('Remote Docker daemon refused')
    git=lambda *a:subprocess.check_output(['git','-C',str(git_root),*a],env=env,text=True,timeout=30).strip()
    if git('rev-parse','--is-shallow-repository')!='false':raise ValueError('Shallow Git history is not acceptable')
    head=git('rev-parse','HEAD')
    evidence.mkdir(mode=0o700)
    result={'schema':1,'binding':binding(package,expected),'isolated_synthetic':True,'target':BASE,'git_head':head,'git_shallow':False,'images':{'gitleaks':GITLEAKS,'k6':K6,'zap':zap_image},'steps':[],'passed':False,'production_authorized':False}
    def step(name,cmd,timeout=900,extra=None):
        path=evidence/(name+'.txt');print('M19 '+name,flush=True)
        container='cw18-'+uuid.uuid4().hex
        if cmd[:2]!=['docker','run']:raise ValueError('Unexpected scanner command')
        cmd=cmd[:2]+['--name',container]+cmd[2:]
        try:
            with path.open('xb') as f:
                p=subprocess.run(cmd,env={**env,**(extra or {})},stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
        finally:
            subprocess.run(['docker','rm','-f',container],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
        result['steps'].append({'step':name,'exit_code':p.returncode,'log':path.name,'sha256':sha(path)})
        if p.returncode:raise RuntimeError(name+' failed; review private redacted report')
    def execute(cmd,**kw):subprocess.run(cmd,env=env,check=True,timeout=300,**kw)
    try:
        for image in (GITLEAKS,K6,zap_image):
            execute(['docker','pull','--platform','linux/amd64',image])
            found=json.loads(subprocess.check_output(['docker','image','inspect',image],env=env,text=True,timeout=30))
            expected_digest=image.rsplit('@',1)[1]
            if len(found)!=1 or found[0].get('Os')!='linux' or found[0].get('Architecture')!='amd64' or not any(x.endswith('@'+expected_digest) for x in (found[0].get('RepoDigests') or [])):
                raise ValueError('Pulled image digest/platform verification failed')
        gl=['docker','run','--rm','--network','none','--user',f'{os.getuid()}:{os.getgid()}']
        step('gitleaks_history',gl+['--mount',f'type=bind,source={git_root},target=/repo,readonly','--mount',f'type=bind,source={package/".gitleaks.toml"},target=/rules.toml,readonly',GITLEAKS,'git','--log-opts=--all','--config','/rules.toml','--redact=100','--no-banner','/repo'])
        step('gitleaks_package',gl+['--mount',f'type=bind,source={package},target=/repo,readonly',GITLEAKS,'dir','--config','/repo/.gitleaks.toml','--redact=100','--no-banner','--max-archive-depth','2','/repo'])
        if git('rev-parse','HEAD')!=head:raise RuntimeError('Git history HEAD changed during scan')
        with tempfile.TemporaryDirectory(prefix='cw18-scanner-') as scratch:
            work=Path(scratch);db=work/'fixture.sqlite3'
            # Bind probe prevents accidentally scanning an already-running service.
            with socket.socket() as sock:sock.bind(('127.0.0.1',18765))
            appenv={'PATH':env.get('PATH',''),'HOME':scratch,'DJANGO_DEBUG':'1','DJANGO_SECRET_KEY':'synthetic-m19-ci-only','DJANGO_ALLOWED_HOSTS':'127.0.0.1,localhost','DATABASE_URL':'sqlite:///'+str(db),'EMAIL_BACKEND':'django.core.mail.backends.locmem.EmailBackend','CWIC_CANDIDATE_ENABLED':'1','CW_TRUST_ENABLED':'0','DJANGO_SETTINGS_MODULE':'config.settings','CW_STATE_DIR':str(work/'state'),'CW_MEDIA_ROOT':str(work/'media'),'CW_STATIC_ROOT':str(work/'static'),'PYTHONDONTWRITEBYTECODE':'1'}
            # All subprocesses use this isolated fixture; never use a live database.
            def manage(*a):subprocess.run([sys.executable,'-B','manage.py',*a],cwd=package/'backend',env=appenv,check=True,timeout=900,stdout=subprocess.DEVNULL)
            manage('check');manage('migrate','--noinput')
            subprocess.run([sys.executable,'-B','-c','import sys,runpy;sys.path.insert(0,".");runpy.run_path("../scripts/m19/seed_fixture.py",run_name="__main__")',str(work)],cwd=package/'backend',env=appenv,check=True,timeout=120)
            with (work/'server.txt').open('wb') as log:
                server=subprocess.Popen([sys.executable,'-B','manage.py','runserver','127.0.0.1:18765','--noreload'],cwd=package/'backend',env=appenv,stdout=log,stderr=subprocess.STDOUT)
                try:
                    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+60
                    while True:
                        if server.poll() is not None:raise RuntimeError('Fixture server exited')
                        try:
                            with opener.open(BASE+'/health/',timeout=2) as f:
                                if f.status==200:break
                        except OSError:pass
                        if time.monotonic()>deadline:raise RuntimeError('Fixture server startup timed out')
                        time.sleep(.5)
                    tokens=json.loads((work/'tokens.json').read_text());token=tokens[0]
                    with opener.open(urllib.request.Request(BASE+'/api/v1/auth/me/',headers={'Authorization':'Bearer '+token}),timeout=5) as f:
                        if f.status!=200:raise RuntimeError('Authenticated fixture unavailable')
                    step('k6_backend',['docker','run','--rm','--network','host','-e','K6_NO_USAGE_REPORT=true','--user',f'{os.getuid()}:{os.getgid()}','--mount',f'type=bind,source={work/"tokens.json"},target=/fixtures/tokens.json,readonly','--mount',f'type=bind,source={package/"scripts/m19"},target=/suite,readonly',K6,'run','/suite/backend_smoke.js'])
                    step('zap_passive',['docker','run','--rm','--network','host',zap_image,'zap-baseline.py','-t',BASE,'-m','1','-T','5'])
                    # Bounded isolated authenticated financial API surface.
                    from m19.security_surface_r38 import openapi
                    spec=work/'openapi.json';spec.write_text(json.dumps(openapi(BASE)))
                    spec.chmod(0o644)
                    step('zap_authenticated_active',['docker','run','--rm','--network','host','-e','ZAP_AUTH_HEADER_VALUE','-e','ZAP_AUTH_HEADER_SITE','--mount',f'type=bind,source={spec},target=/zap/wrk/openapi.json,readonly',zap_image,'zap-api-scan.py','-t','/zap/wrk/openapi.json','-f','openapi','-T','5'],extra={'ZAP_AUTH_HEADER_VALUE':'Bearer '+token,'ZAP_AUTH_HEADER_SITE':'127.0.0.1'})
                finally:
                    server.terminate()
                    try:server.wait(timeout=10)
                    except subprocess.TimeoutExpired:server.kill();server.wait()
        result['passed']=True
    finally:
        (evidence/'m19-scanner-evidence.json').write_text(json.dumps(result,indent=2))
    return validate(package,evidence,expected)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--package',required=True,type=Path);p.add_argument('--archive',type=Path);p.add_argument('--sha256',required=True);p.add_argument('--git-root',type=Path);p.add_argument('--evidence',required=True,type=Path);p.add_argument('--zap-image');p.add_argument('--verify-only',action='store_true')
    a=p.parse_args()
    if a.verify_only:print([str(x) for x in validate(a.package,a.evidence,a.sha256)])
    else:
        if not all((a.archive,a.git_root,a.zap_image)):p.error('Archive, Git root and reviewed ZAP image required')
        print([str(x) for x in run(a.package,a.archive,a.sha256,a.git_root,a.evidence,a.zap_image)])
