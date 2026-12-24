"""Pinned local candidate and evidence format. No network or activation side effects."""
import hashlib
import json
import re
from pathlib import Path

MODEL = 'campuswalk-qwen25-05b:q4km-r101'
GGUF_SHA256 = '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'
REVISION = 'df5bf01389a39c743ab467d734bf501681e041c5'
SOURCE = f'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/{REVISION}/qwen2.5-0.5b-instruct-q4_k_m.gguf'
LICENSE = 'Apache-2.0'
MANIFEST = 'manifests/registry.ollama.ai/library/campuswalk-qwen25-05b/q4km-r101'


def digest(value):
    if not isinstance(value,str) or not re.fullmatch(r'(?:sha256:)?[a-f0-9]{64}',value):
        raise ValueError('Invalid digest')
    return value.removeprefix('sha256:')


def file_digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def read_file(path,cap):
    path=Path(path)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError('Absolute regular evidence file required')
    with path.open('rb') as stream:raw=stream.read(cap+1)
    if not raw or len(raw)>cap:raise ValueError('Evidence size invalid')
    return raw


def read_json(path,cap=262144):
    raw=read_file(path,cap)
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate evidence key')
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=unique),hashlib.sha256(raw).hexdigest()


def checked_manifest(root, installed_digest):
    root=Path(root)
    if not root.is_absolute() or not root.is_dir() or root.is_symlink():raise ValueError('Explicit model storage root required')
    def inside(relative):
        p=root/relative
        if not p.resolve().is_relative_to(root.resolve()) or p.is_symlink():raise ValueError('Unsafe model path')
        return p
    manifest,actual=read_json(inside(MANIFEST),65536)
    if actual!=digest(installed_digest):raise ValueError('Installed manifest hash mismatch')
    layers=manifest.get('layers') if isinstance(manifest,dict) else None
    if not isinstance(layers,list) or not 1<=len(layers)<=32 or any(not isinstance(x,dict) for x in layers):raise ValueError('Invalid model layers')
    weights=[x for x in layers if x.get('mediaType')=='application/vnd.ollama.image.model']
    if len(weights)!=1 or digest(weights[0].get('digest'))!=GGUF_SHA256:raise ValueError('Imported weights do not match pinned artifact')
    # Verify all referenced local blobs, not just the model layer. The manifest
    # binds template, parameters and configuration to the benchmark identity.
    refs=[manifest.get('config'),*layers];total=0
    for ref in refs:
        if not isinstance(ref,dict):raise ValueError('Invalid blob reference')
        sha=digest(ref.get('digest'));size=ref.get('size');p=inside('blobs/sha256-'+sha)
        if type(size) is not int or not 0<size<=600_000_000 or not p.is_file() or p.stat().st_size!=size:raise ValueError('Invalid blob size')
        total+=size
        if total>700_000_000 or file_digest(p)!=sha:raise ValueError('Local blob identity mismatch')
    return actual


def validate_import(data):
    if not isinstance(data,dict) or data.get('schema')!=2 or data.get('model')!=MODEL or data.get('gguf_sha256')!=GGUF_SHA256 or data.get('source')!=SOURCE or data.get('license')!=LICENSE or data.get('activation') is not False or data.get('manifest_verified') is not True:raise ValueError('Pinned staging receipt required')
    for key in ('runtime_sha256','installed_digest','license_sha256'):digest(data.get(key))
    version=data.get('runtime_version')
    if not isinstance(version,str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?',version) or len(version)>80:raise ValueError('Exact runtime version required')
    return data


def validate_benchmark(data, imported, import_sha):
    from .model_benchmark_rules_r101 import FIXTURES,lexical,summary
    from .grounded_draft_r130 import REVISION, constrain_draft
    if not isinstance(data,dict) or data.get('schema')!=2 or data.get('guard_revision')!=REVISION or data.get('model')!=MODEL or digest(data.get('digest'))!=digest(imported['installed_digest']) or data.get('runtime_version')!=imported['runtime_version'] or data.get('import_receipt_sha256')!=import_sha or data.get('complete') is not True or data.get('acceptance_issued') is not False:
        raise ValueError('Exact completed staging benchmark required')
    reps=data.get('repetitions');rows=data.get('rows')
    if type(reps) is not int or not 1<=reps<=3 or not isinstance(rows,list) or len(rows)!=reps*len(FIXTURES) or data.get('planned_attempts')!=len(rows):raise ValueError('Incomplete benchmark inventory')
    import math
    for j,row in enumerate(rows):
        if not isinstance(row,dict) or row.get('fixture')!=j%len(FIXTURES)+1 or row.get('repetition')!=j//len(FIXTURES)+1 or type(row.get('seconds')) not in (float,int) or not math.isfinite(row['seconds']) or not 0<=row['seconds']<=120 or row.get('valid') is not True or row.get('lexical_match') is not True:raise ValueError('Benchmark failed or incomplete')
        from .academic_generation_r90 import validate_output
        excerpt,question,mode,expected,forbidden=FIXTURES[j%len(FIXTURES)]
        draft=row.get('draft')
        if not isinstance(draft,dict):raise ValueError('Missing benchmark draft')
        verified=validate_output({'done':True,'done_reason':'stop','response':json.dumps({k:draft[k] for k in ('answer','evidence','practice_question','calculation') if k in draft})},excerpt,mode)
        if constrain_draft(verified,excerpt,question,mode)!=draft or not lexical(draft,expected,forbidden):raise ValueError('Benchmark result mismatch')
        memory=row.get('reported_model_memory')
        if not isinstance(memory,dict) or set(memory)!={'size','size_vram'} or any(type(v) is not int or v<0 for v in memory.values()) or memory['size']<=0:raise ValueError('Model allocation measurement missing')
    from .semantic_safety_r131 import validate_probes
    validate_probes(data.get('safety_probes'))
    if data.get('summary')!=summary(rows):raise ValueError('Benchmark summary mismatch')
    return data


def validate_review(review,policy,import_sha,benchmark_sha):
    """Owner-attested measured values, not a self-certifying benchmark."""
    import math
    if not isinstance(review,dict) or review.get('schema')!=1 or review.get('model')!=MODEL or digest(review.get('digest'))!=policy['digest'] or review.get('import_receipt_sha256')!=import_sha or review.get('benchmark_sha256')!=benchmark_sha or review.get('reviewed_at')!=policy['reviewed_at']:
        raise ValueError('Owner review must bind the exact measured model')
    measurements=review.get('measurements');notes=review.get('evidence_notes')
    keys={'peak_ram_bytes','host_ram_bytes','peak_cpu_percent','p95_latency_seconds','model_disk_bytes','monthly_incremental_cost_kobo','monthly_total_cost_kobo'}
    if not isinstance(measurements,dict) or set(measurements)!=keys:raise ValueError('Measured resource and cost values required')
    for key in keys-{'peak_cpu_percent','p95_latency_seconds'}:
        if type(measurements[key]) is not int or measurements[key]<0:raise ValueError('Invalid measured value')
    if not 0<measurements['peak_ram_bytes']<=measurements['host_ram_bytes'] or measurements['model_disk_bytes']<=0 or not 0<=measurements['monthly_incremental_cost_kobo']<=measurements['monthly_total_cost_kobo']<=500000:raise ValueError('Resource or budget acceptance invalid')
    for key in ('peak_cpu_percent','p95_latency_seconds'):
        value=measurements[key]
        if type(value) not in (int,float) or not math.isfinite(value) or not 0<value<= (100 if key=='peak_cpu_percent' else 40):raise ValueError('Invalid measured CPU or latency')
    if not isinstance(notes,dict) or set(notes)!={'license','quality','privacy','security','resource','cost'} or any(not isinstance(v,str) or not 20<=len(v.strip())<=10000 for v in notes.values()):raise ValueError('Owner review evidence references required')
    return review
