"""After an independently verified local cutover, stage and activate private AI.
Requires protected owner configuration, verified runtime, isolated staging DB,
real acceptance review and cost evidence. Never changes the cutover receipt,
starts production, or enables an unreviewed model. Retry only this step after
review; never repeat a successful application cutover to obtain AI activation.
"""
import argparse
from contextlib import contextmanager, closing
import json
import os
from pathlib import Path
import sys
import sqlite3
import subprocess
from zipfile import BadZipFile
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.managed_ai_location_r130 import managed_root
from cwic.grounded_draft_r130 import REVISION
from cwic.local_model_identity_r127 import read_json, file_digest, digest
from cwic.model_identity_r180 import MODEL, checked_bundle, validate_runtime_version
from verify_cutover_completion_r38 import verify
from local_ai_activation_r129 import activate
from verify_cutover_completion_r38 import verify

FIELDS={'schema','target','ollama_executable','runtime_sha256','daemon_version','models_dir','license_file','staging_database','gguf','fetch_pinned_model','license_reviewed','isolation_reviewed','owner_authorized','checks_reviewed'}  # historical plan shape; not an active installer


def config(root,target):
    raise ValueError('Legacy single-GGUF managed AI plan retired; use the pinned Qwen3.5-4B Ollama bundle staging path')
    data,_=read_json(root/'managed-plan.json',32768)
    if not isinstance(data,dict) or set(data) not in (FIELDS,FIELDS|{'fetch_pinned_runtime'}) or type(data['schema']) is not int or data['schema']!=1 or data['target']!=str(target):raise ValueError('Exact managed AI plan required')
    for field in ('fetch_pinned_model','license_reviewed','isolation_reviewed','owner_authorized','checks_reviewed'):
        if type(data[field]) is not bool:raise ValueError('Explicit boolean attestation required')
    if not data['owner_authorized'] or not data['license_reviewed'] or not data['isolation_reviewed']:raise ValueError('Owner, licence and isolation authorization required')
    fetch=data.get('fetch_pinned_runtime',False)
    if type(fetch) is not bool:raise ValueError('Explicit runtime acquisition authorization required')
    if fetch:
        from managed_ollama_r131 import VERSION
        if data['ollama_executable'] is not None or data['runtime_sha256'] is not None or data['daemon_version']!=VERSION:raise ValueError('Pinned runtime plan must not specify a different executable')
    else:digest(data['runtime_sha256'])
    for name in ('ollama_executable','models_dir','license_file','staging_database','gguf'):
        if (name=='gguf' or (fetch and name=='ollama_executable')) and data[name] is None:continue
        if not isinstance(data[name],str):raise ValueError('Absolute host path required')
        p=Path(data[name]);
        if not p.is_absolute() or not p.exists() or any(x.is_symlink() for x in (p,*p.parents)):raise ValueError('Absolute unlinked host path required: '+name)
        data[name]=p
    if fetch:
        from managed_ollama_r131 import unlinked
        for name in ('models_dir','license_file','staging_database'):
            p=unlinked(data[name])
            if not p.resolve().is_relative_to(root.resolve()):raise ValueError('Managed runtime data must stay in protected AI directory')
        if data['gguf'] is not None:unlinked(data['gguf'])
    db=data['staging_database']
    if not db.is_file() or not db.resolve().is_relative_to(root.resolve()) or db.resolve()==(target/'backend/local_dev.sqlite3').resolve():raise ValueError('Separate staging database inside protected AI directory required')
    # Verify no ordinary student accounts were copied to benchmark storage.
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as conn:
        if conn.execute('SELECT 1 FROM accounts_studentuser WHERE NOT (is_staff=1 AND is_superuser=1) LIMIT 1').fetchone():raise ValueError('Staging database contains ordinary students')
    if not data['models_dir'].is_dir() or (not fetch and (not data['ollama_executable'].is_file() or file_digest(data['ollama_executable'])!=data['runtime_sha256'])):raise ValueError('Runtime identity mismatch')
    return data


@contextmanager
def staging_environment(db):
    # The benchmark command uses its own migrated, budget-attested database;
    # do not inherit the installed production/database connection.
    changes={'CW_ACADEMIC_LOCAL_AI_R90':'0','DATABASE_URL':'sqlite:///'+quote(db.as_posix(),safe='/:') ,'DJANGO_DEBUG':'1','CWIC_CANDIDATE_ENABLED':'1','DJANGO_SETTINGS_MODULE':'config.settings'}
    old={k:os.environ.get(k) for k in changes}
    try:
        os.environ.update(changes);yield
    finally:
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v


def check_staging_budget(db):
    with staging_environment(db):
        subprocess.run([sys.executable,'-B','-c','import django; django.setup(); from accounts.optional_cost_r98 import require_optional_budget; from cwic.resource_limits_r98 import optional_resource_check; require_optional_budget(); optional_resource_check()'],cwd=ROOT/'backend',check=True,timeout=30,stdin=subprocess.DEVNULL)


def acquire_runtime(root):
    if os.name!='nt':raise ValueError('Automatic runtime acquisition is Windows-only')
    from managed_ollama_r131 import provision
    from managed_ollama_firewall_r131 import enforce_windows_isolation
    identity=provision(root)
    enforce_windows_isolation(identity['ollama_executable'])
    return identity


def run_managed(package, run, target, archive_sha, *, root=None):
    # The old single-GGUF installer is retired. M38C owns the new host installer.
    return {'status':'replacement_acceptance_required','live_activation_observed':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('package','run','target','sha256'):parser.add_argument('--'+name,required=True)
    parser.add_argument('--print-directory',action='store_true')
    a=parser.parse_args()
    try:
        if a.print_directory:print(str(managed_root(a.target)));return
        print(json.dumps(run_managed(a.package,a.run,a.target,a.sha256),allow_nan=False))
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,AttributeError,sqlite3.Error,subprocess.SubprocessError, BadZipFile) as exc:
        print(json.dumps({'status':'rejected','failure_type':type(exc).__name__,'live_activation_observed':False}));raise SystemExit(2)

if __name__=='__main__':main()
