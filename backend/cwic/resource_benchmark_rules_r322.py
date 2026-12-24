"""Offline, preregistered resource evidence evaluation. No inference or live access.
Observations are independently collected, not synthesized by this evaluator.
Hash checks establish byte identity, not the truth of a reviewer statement.
"""
import hashlib
import json
import math
import statistics
from pathlib import Path

KINDS = {'student_review', 'device', 'scale', 'storage', 'network', 'battery'}
ENV = {'student_review': {'android-low-end', 'pwa-representative'},
       'device': {'android-low-end', 'pwa-representative', 'ios-representative'},
       'scale': {'isolated-backend'}, 'storage': {'android-low-end', 'pwa-representative'},
       'network': {'android-low-end', 'pwa-representative'}, 'battery': {'android-low-end', 'ios-representative'}}
FIELDS = {
    'student_review': {'clarity','usefulness','naturalness','context','trust_calibration'},
    'device': {'elapsed_ms','peak_pss_bytes','frames','slow_frames'},
    'scale': {'elapsed_ms','arrivals','completed','failed','rejected','latency_ms'},
    'storage': {'before_bytes','after_bytes'},
    'network': {'rx_before_bytes','rx_after_bytes','tx_before_bytes','tx_after_bytes'},
    'battery': {'elapsed_ms','charge_before_uah','charge_after_uah','plugged_in'},
}

def _require(ok, msg):
    if not ok:
        raise ValueError(msg)

def _int(x, lo=0, hi=10**15):
    return type(x) is int and lo <= x <= hi

def _ref(x):
    return type(x) is str and 1 <= len(x.strip()) <= 160 and x == x.strip() and not any(ord(c)<32 for c in x)

def _sha(x):
    return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)

def plan_digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()

def validate_plan(plan):
    _require(type(plan) is dict and set(plan)=={'schema','synthetic_workloads_only','trials'} and type(plan['schema']) is int and plan['schema']==1 and plan['synthetic_workloads_only'] is True, 'Invalid isolated plan')
    trials=plan['trials']; _require(type(trials) is list and 1<=len(trials)<=5000, 'Invalid trial inventory')
    ids=set()
    for t in trials:
        _require(type(t) is dict and set(t)=={'id','kind','environment','workload','arm','instrument','load'},'Invalid trial fields')
        _require(all(_ref(t[k]) for k in ('id','kind','environment','workload','arm','instrument')) and t['id'] not in ids,'Duplicate/invalid trial identity')
        _require(t['kind'] in KINDS and t['environment'] in ENV[t['kind']], 'Unapproved measurement environment')
        _require(t['arm'] in {'logical','combined','baseline'} and _int(t['load'],1,100000), 'Invalid preregistered workload')
        ids.add(t['id'])
    return {t['id']:t for t in trials}

def evidence_hash(root, path):
    _require(_ref(path) and not Path(path).is_absolute() and '..' not in Path(path).parts, 'Invalid trace path')
    root=Path(root).resolve(); file=root/path
    _require(file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(root), 'Missing/unsafe trace')
    h=hashlib.sha256()
    with file.open('rb') as stream:
        size=0
        for block in iter(lambda:stream.read(65536),b''):
            size+=len(block); _require(size<=64*1024*1024,'Trace exceeds review bound'); h.update(block)
    _require(size>0,'Empty trace')
    return h.hexdigest()

def _metrics(kind, m, load):
    _require(type(m) is dict and set(m)==FIELDS[kind],'Invalid metrics')
    if kind=='student_review':
        _require(all(_int(x,1,5) for x in m.values()), 'Ratings must be integers 1–5')
        return dict(m)
    if kind=='scale':
        latency=m['latency_ms']; _require(_int(m['elapsed_ms'],1) and all(_int(m[k]) for k in ('arrivals','completed','failed','rejected')) and m['arrivals']==load and m['arrivals']==m['completed']+m['failed']+m['rejected'], 'Unreconciled workload counts')
        _require(type(latency) is list and len(latency)==m['completed'] and all(_int(x,0,m['elapsed_ms']) for x in latency), 'Completion latency evidence mismatch')
        v=sorted(latency)
        p=lambda q:v[math.ceil(len(v)*q)-1] if v else None
        return {'arrivals':m['arrivals'],'completed':m['completed'],'failed':m['failed'],'rejected':m['rejected'],'throughput_per_second':m['completed']*1000/m['elapsed_ms'],'p50_ms':p(.5),'p95_ms':p(.95),'p99_ms':p(.99)}
    if kind=='battery':
        _require(m['plugged_in'] is False and _int(m['elapsed_ms'],1) and _int(m['charge_before_uah']) and _int(m['charge_after_uah']) and m['charge_before_uah']>=m['charge_after_uah'],'Battery trial requires unplugged nonincreasing charge counter')
        used=m['charge_before_uah']-m['charge_after_uah']; return {'elapsed_ms':m['elapsed_ms'],'device_charge_used_uah':used,'device_average_current_ua':used*3600000/m['elapsed_ms']}
    _require(all(_int(x) for x in m.values()), 'Nonnegative integer counters required')
    if kind=='device':
        _require(m['elapsed_ms']>0 and m['peak_pss_bytes']>0 and m['frames']>0 and m['slow_frames']<=m['frames'],'Invalid device counters')
        return {**m,'slow_frame_rate':m['slow_frames']/m['frames']}
    if kind=='storage': return {**m,'delta_bytes':m['after_bytes']-m['before_bytes']}
    _require(m['rx_after_bytes']>=m['rx_before_bytes'] and m['tx_after_bytes']>=m['tx_before_bytes'],'Counter reset/wrap invalidates network trial')
    return {'rx_bytes':m['rx_after_bytes']-m['rx_before_bytes'],'tx_bytes':m['tx_after_bytes']-m['tx_before_bytes']}

def evaluate_resource_trials(plan, batch, evidence_root, expected_candidate):
    """Report each planned trial, retain failed/missing trials. No acceptance issued."""
    trials=validate_plan(plan)
    _require(_sha(expected_candidate) and type(batch) is dict and set(batch)=={'schema','plan_sha256','candidate_sha256','observations'} and type(batch['schema']) is int and batch['schema']==1 and batch['plan_sha256']==plan_digest(plan) and batch['candidate_sha256']==expected_candidate,'Plan/candidate binding differs')
    rows=batch['observations']; _require(type(rows) is list and len(rows)<=len(trials),'Invalid observation batch')
    found={}; trace_paths=set()
    for row in rows:
        _require(type(row) is dict and set(row)=={'id','status','reviewer','device_reference','trace_path','trace_sha256','metrics','failure_reason'},'Invalid observation fields')
        ident=row['id']; _require(type(ident) is str and ident in trials and ident not in found,'Unregistered/duplicate trial')
        _require(_ref(row['reviewer']) and _ref(row['device_reference']) and _sha(row['trace_sha256']) and _ref(row['trace_path']) and row['trace_path'] not in trace_paths and evidence_hash(evidence_root,row['trace_path'])==row['trace_sha256'],'Independent trace required')
        trace_paths.add(row['trace_path']); t=trials[ident]
        _require(row['status'] in {'observed','failed'},'Invalid status')
        if row['status']=='observed':
            _require(row['failure_reason'] is None,'Observed trial cannot claim failure')
            result=_metrics(t['kind'],row['metrics'],t['load'])
        else:
            _require(row['metrics'] is None and _ref(row['failure_reason']),'Failed trial must remain failed')
            result=None
        found[ident]={'id':ident,'status':row['status'],'reviewer_reference':row['reviewer'],'device_reference':row['device_reference'],'trace_sha256':row['trace_sha256'],'result':result,'failure_reason':row['failure_reason']}
    cohorts={}
    for t in trials.values():
        key='|'.join((t['kind'],t['environment'],t['arm'],t['workload'],t['instrument'],str(t['load'])))
        cohort=cohorts.setdefault(key,{'registered':0,'observed':0,'failed':0,'missing':0,'results':[],'device_references':set()});cohort['registered']+=1
        r=found.get(t['id']);state=r['status'] if r else 'missing';cohort[state]+=1
        if state=='observed':cohort['results'].append(r['result']);cohort['device_references'].add(r['device_reference'])
    for c in cohorts.values():
        # Do not pool different hardware/workload/arms or hide failed trials.
        values=c.pop('results');c['device_references']=sorted(c['device_references']);c['complete']=c['observed']==c['registered']
        c['median']=({k:statistics.median(v[k] for v in values) for k in values[0] if all(v[k] is not None for v in values)} if c['complete'] and values and len(c['device_references'])==1 else None)
    return {'plan_sha256':plan_digest(plan),'candidate_sha256':expected_candidate,'registered':len(trials),'observed':sum(r['status']=='observed' for r in found.values()),'failed':sum(r['status']=='failed' for r in found.values()),'missing':len(trials)-len(found),'trials':[{'trial':t,**found.get(t['id'],{'id':t['id'],'status':'missing','result':None})} for t in trials.values()],'cohorts':cohorts,'acceptance_issued':False,'activation':False,'limitations':'Independent review of actual instrument traces, device identities and workloads still required; charge use is device-wide, not attributed app energy. No model, corpus or production acceptance inferred.'}
