"""Owner-host M16 staging and evidence-gated activation. No release bypass.

Use a protected directory, a reviewed isolated local daemon and a disposable
migrated staging database. The script never fabricates owner measurements or
approvals, nor starts a Campus Walk deployment. A deployed, authorized server
configured with auto mode observes a valid policy on its next request.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import hashlib
import shutil
import time
import urllib.request
from urllib.parse import urlsplit
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'backend'))
from cwic.local_model_identity_r127 import (MODEL, LICENSE, GGUF_SHA256, SOURCE, checked_manifest,
    digest, file_digest, read_json, validate_import, validate_benchmark)
from cwic.model_policy_r99 import (REQUIRED_CHECKS, accepted_policy,
    activation_directory, verify_installed)
from cwic.worker_lock_m07 import file_cycle_lock
from local_model_import_r101 import import_local


def publish(path, data):
    """Write fully before publication; never replace a previous receipt."""
    if os.path.lexists(path):
        raise ValueError('Existing evidence must be reviewed, not overwritten')
    fd, temp = tempfile.mkstemp(prefix='.cw-ai-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.flush(); os.fsync(stream.fileno())
        # Hard-link publication is atomic and refuses an existing destination.
        # Windows NTFS and standard Linux host filesystems support hard links.
        os.link(temp, path)
    finally:
        os.unlink(temp)


# Only the immutable, public publisher artifact is eligible for acquisition.
# Never send study material, tokens or account identifiers to the publisher.
DOWNLOAD_URL=SOURCE.replace('/blob/','/resolve/')
MAX_WEIGHTS=600_000_000
MIN_WEIGHTS=400_000_000


def allowed_download(url):
    p=urlsplit(url)
    host=p.hostname or ''
    return (p.scheme=='https' and p.username is None and p.password is None and p.port in (None,443)
            and (host=='huggingface.co' or host=='cas-bridge.xethub.hf.co' or host=='cdn-lfs.huggingface.co'
                 or host.endswith('.hf.co') or host.endswith('.huggingface.co')))


class ArtifactRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections=5
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed_download(newurl):raise ValueError('Untrusted artifact redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch_pinned_model(root, *, opener=None, clock=time.monotonic):
    raise ValueError('Retired Qwen2.5 path; replacement acceptance required')


def stage(root, gguf, executable, runtime_sha, models_dir, license_file,
          daemon_version, *, license_reviewed, isolation_reviewed, repetitions=1, fetch_model=False):
    raise ValueError('Retired Qwen2.5 path; replacement acceptance required')


def activate(root, executable, models_dir, *, owner_authorized, checks_reviewed,
             per_minute=2, per_day=15, days=7, now=None):
    raise ValueError('Retired Qwen2.5 path; replacement acceptance required')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['stage','activate'])
    for name in ('directory','ollama-executable','models-dir'):parser.add_argument('--'+name,required=True,type=Path)
    for name in ('gguf','license-file'):parser.add_argument('--'+name,type=Path)
    for name in ('runtime-sha256','daemon-version'):parser.add_argument('--'+name)
    for name in ('license-reviewed','isolation-reviewed','owner-authorized','checks-reviewed','fetch-pinned-model'):parser.add_argument('--'+name,action='store_true')
    parser.add_argument('--repetitions',type=int,default=1)
    args=parser.parse_args()
    try:
        root=activation_directory(args.directory)
        lock=root/'.activation.lock'
        if lock.is_symlink():raise ValueError('Unsafe activation lock')
        with file_cycle_lock(lock) as locked:
            if not locked:raise ValueError('Activation operation busy')
            if args.action=='stage':
                result=stage(root,args.gguf,args.ollama_executable,args.runtime_sha256,args.models_dir,args.license_file,args.daemon_version,license_reviewed=args.license_reviewed,isolation_reviewed=args.isolation_reviewed,repetitions=args.repetitions,fetch_model=args.fetch_pinned_model)
            else:
                result=activate(root,args.ollama_executable,args.models_dir,owner_authorized=args.owner_authorized,checks_reviewed=args.checks_reviewed)
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as exc:
        parser.exit(2,'Activation workflow rejected: '+str(exc)+'\n')

if __name__=='__main__':main()
