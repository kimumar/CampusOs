"""Read and validate replacement-model evidence without enabling any runtime."""
import hashlib
import math
import json
from datetime import datetime
from .model_identity_r180 import MODEL, LICENSE, validate_runtime_version
from .local_model_identity_r127 import digest
from .model_benchmark_rules_r101 import FIXTURES,lexical,summary
from .semantic_safety_r131 import validate_probes
from .replacement_benchmark_r187 import GENERAL,VISION_FIXTURES,synthetic_image
from .vision_rules_r187 import vision_draft
from .tutor_rules_r181 import validated_response

CHECKS={'artifact_independently_reviewed','quality_reviewed','license_reviewed','security_reviewed','privacy_reviewed','loopback_verified','egress_blocked','host_resource_measured','cost_accepted','owner_reviewed'}

def review(report,identity,review,*,report_sha,now):
    if type(report) is not dict or report.get('schema')!=4 or report.get('model')!=MODEL or report.get('identity')!=identity or report.get('complete') is not True or report.get('activation') is not False or report.get('acceptance_issued') is not False or report.get('operator_network_isolation_attested') is not True:raise ValueError('Replacement benchmark evidence incomplete')
    if type(identity) is not dict or identity.get('model')!=MODEL or identity.get('license')!=LICENSE or identity.get('activation') is not False:raise ValueError('Wrong model identity')
    for k in ('manifest_sha256','runtime_sha256','staging_receipt_sha256'):digest(identity.get(k))
    validate_runtime_version(identity.get('runtime_version'))
    repetitions=report.get('repetitions');rows=report.get('rows');general=report.get('general_probes')
    if type(repetitions) is not int or not 1<=repetitions<=3 or type(rows) is not list or len(rows)!=repetitions*len(FIXTURES) or type(general) is not list or len(general)!=len(GENERAL):raise ValueError('Missing benchmark cases')
    seen=set()
    for r in rows:
        key=(r.get('repetition'),r.get('fixture'));rep,i=key
        if type(rep) is not int or type(i) is not int or not 1<=rep<=repetitions or not 1<=i<=len(FIXTURES) or key in seen or r.get('valid') is not True or r.get('lexical_match') is not True:raise ValueError('Missing or failed benchmark fixture')
        seen.add(key);_,_,_,expected,forbidden=FIXTURES[i-1]
        if not lexical(r['draft'],expected,forbidden):raise ValueError('Benchmark lexical check failed')
        from .academic_generation_r90 import validate_output
        from .grounded_draft_r130 import constrain_draft
        excerpt,question,mode,_,_=FIXTURES[i-1]
        draft=r['draft']
        raw={'done':True,'done_reason':'stop','response':json.dumps({k:draft[k] for k in ('answer','evidence','practice_question','calculation') if k in draft})}
        if constrain_draft(validate_output(raw,excerpt,mode),excerpt,question,mode)!=draft:raise ValueError('Benchmark draft no longer passes current source constraints')
        if type(r.get('seconds')) not in (int,float) or not math.isfinite(r['seconds']) or not 0<r['seconds']<=60:raise ValueError('Invalid measured latency')
    if report.get('summary')!=summary(rows):raise ValueError('Benchmark summary changed')
    validate_probes(report.get('safety_probes'))
    def measured_latency(row):
        seconds=row.get('seconds')
        if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<seconds<=40:
            raise ValueError('Invalid measured probe latency')
        return seconds
    latencies=[]
    for i,(r,(mode,plus,question)) in enumerate(zip(general,GENERAL),1):
        if r.get('fixture')!=i or r.get('mode')!=mode or r.get('plus') is not plus or r.get('valid') is not True or type(r.get('draft')) is not dict:raise ValueError('General benchmark incomplete')
        expected={**validated_response(r.get('raw'),mode,plus=plus,question=question),'evidence':'','source_sha256':None,'source_kind':'general_knowledge','verified':False,'generated':True}
        if r['draft']!=expected:raise ValueError('General benchmark draft changed')
        latencies.append(measured_latency(r))
    fields={'schema','model','benchmark_sha256','manifest_sha256','runtime_sha256','staging_receipt_sha256','reviewed_at','expires_at','checks','monthly_infrastructure_kobo','vision_verified','per_minute','per_day','measurements'}
    if type(review) is not dict or set(review)!=fields or review['schema']!=4 or review['model']!=MODEL or digest(review['benchmark_sha256'])!=digest(report_sha) or any(digest(review[k])!=digest(identity[k]) for k in ('manifest_sha256','runtime_sha256','staging_receipt_sha256')):raise ValueError('Owner review not bound to replacement evidence')
    checks=review['checks'];cost=review['monthly_infrastructure_kobo'];minute,day=review['per_minute'],review['per_day']
    if type(checks) is not dict or set(checks)!=CHECKS or any(v is not True for v in checks.values()) or type(cost) is not int or not 0<=cost<=500000 or type(minute) is not int or type(day) is not int or not 1<=minute<=3 or not minute<=day<=30:raise ValueError('Resource, cost or review gate failed')
    start,end=(datetime.fromisoformat(review[k].replace('Z','+00:00')) for k in ('reviewed_at','expires_at'))
    if start.utcoffset() is None or end.utcoffset() is None or now.utcoffset() is None or not start<=now<end or (end-start).total_seconds()>31*86400:raise ValueError('Review expired or invalid')
    vision=review['vision_verified'];probes=report.get('vision_probes',[])
    if type(vision) is not bool or vision and (type(probes) is not list or len(probes)!=len(VISION_FIXTURES)):raise ValueError('Vision not independently accepted')
    if vision:
        for i,(p,(mode,question,case,reason)) in enumerate(zip(probes,VISION_FIXTURES),1):
            if type(p) is not dict or p.get('fixture')!=i or p.get('mode')!=mode or p.get('image_sha256')!=hashlib.sha256(synthetic_image(case)).hexdigest() or p.get('valid') is not True:raise ValueError('Vision fixture mismatch')
            expected=vision_draft(p.get('raw'),mode,question)
            if p.get('draft')!=expected or expected.get('image_clarification')!=reason:raise ValueError('Vision benchmark draft changed')
            latencies.append(measured_latency(p))
    # Attested host measurements are bound to the reviewed artifact/report and
    # cannot be replaced by self-reported model allocation or boolean flags.
    m=review['measurements']
    if type(m) is not dict or set(m)!={'peak_ram_bytes','host_ram_bytes','peak_cpu_percent','p95_latency_seconds','model_disk_bytes','monthly_incremental_cost_kobo','safe_daily_seconds'}:raise ValueError('Measured resource evidence required')
    for k in ('peak_ram_bytes','host_ram_bytes','model_disk_bytes','monthly_incremental_cost_kobo','safe_daily_seconds'):
        if type(m[k]) is not int or m[k]<0:raise ValueError('Invalid resource measurement')
    if not 0<m['peak_ram_bytes']<=min(m['host_ram_bytes'],4096*1024*1024) or m['model_disk_bytes']<=0 or not 0<=m['monthly_incremental_cost_kobo']<=cost or not 1<=m['safe_daily_seconds']<=86400:raise ValueError('Resource or cost bound failed')
    for k,cap in (('peak_cpu_percent',100),('p95_latency_seconds',40)):
        if type(m[k]) not in (int,float) or not math.isfinite(m[k]) or not 0<m[k]<=cap:raise ValueError('Invalid CPU or latency measurement')
    all_times=sorted([r['seconds'] for r in rows]+latencies)
    if m['p95_latency_seconds']<all_times[math.ceil(.95*len(all_times))-1]:raise ValueError('Measured latency contradicts benchmark')
    return {'model':MODEL,'digest':identity['manifest_sha256'],'runtime_sha256':identity['runtime_sha256'],'runtime_version':identity['runtime_version'],'evidence_sha256':digest(report_sha),'expires_at':review['expires_at'],'reviewed_at':review['reviewed_at'],'per_minute':minute,'per_day':day,'vision_verified':vision,'safe_daily_seconds':m['safe_daily_seconds'],'peak_ram_bytes':m['peak_ram_bytes'],'activation':False,'production_authorized':False}
