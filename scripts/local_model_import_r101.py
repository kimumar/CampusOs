"""Explicit offline staging import. No download, no automatic activation.
Run on an isolated operator-managed host with Ollama listening only on loopback
and outbound traffic blocked. The GGUF must already be present and reviewed.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.local_model_identity_r127 import (MODEL,GGUF_SHA256,SOURCE,LICENSE,file_digest,checked_manifest,read_file,validate_import)
from cwic.optional_transport_r123 import BoundedResponse
from cwic.bounded_read_r97 import bounded_model_body
from cwic.worker_lock_m07 import file_cycle_lock
from cwic.resource_limits_r98 import check_capacity
from cwic.pressure_r116 import host_memory_percent
from cwic.effective_pressure_r124 import pressure_scopes

class LocalConnection(http.client.HTTPConnection):
    response_class=BoundedResponse


def verify_artifact(path):
    path=Path(path)
    if not path.is_absolute() or not path.is_file() or path.is_symlink() or not 400_000_000<=path.stat().st_size<=600_000_000:raise ValueError('Absolute, regular, expected-size local GGUF required')
    with path.open('rb') as stream:
        if stream.read(4)!=b'GGUF':raise ValueError('Invalid model format')
    if file_digest(path)!=GGUF_SHA256:raise ValueError('Pinned model digest mismatch')
    return path


def local_json(endpoint):
    conn=LocalConnection('127.0.0.1',11434,timeout=5)
    try:
        conn.request('GET',endpoint);r=conn.getresponse();raw=bounded_model_body(r,65536,deadline_seconds=8)
        if r.status!=200 or len(raw)>65536:raise ValueError('Local runtime inventory unavailable')
        return json.loads(raw)
    finally:conn.close()


def import_local(path, executable, runtime_sha256, *, reviewed=False, isolated=False, staging=False, models_dir=None, license_file=None, daemon_version=None):
    raise ValueError('Retired Qwen2.5 importer; no legacy import permitted')


def _import_locked(path,executable,runtime_sha256,model_root,license_file,daemon_version):
    raise ValueError('Retired Qwen2.5 importer; no legacy import permitted')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('gguf','ollama-executable','runtime-sha256','models-dir','license-file','daemon-version','receipt'):p.add_argument('--'+name,required=True)
    for name in ('license-reviewed','offline-isolation-reviewed','staging-only'):p.add_argument('--'+name,action='store_true')
    a=p.parse_args()
    try:
        out=Path(a.receipt)
        if not out.is_absolute() or out.exists():raise ValueError('New absolute receipt path required')
        result=import_local(a.gguf,a.ollama_executable,a.runtime_sha256,reviewed=a.license_reviewed,isolated=a.offline_isolation_reviewed,staging=a.staging_only,models_dir=a.models_dir,license_file=a.license_file,daemon_version=a.daemon_version)
        with out.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,RuntimeError,http.client.HTTPException,subprocess.SubprocessError) as e:p.exit(2,'Import not accepted: '+str(e)+'\n')
