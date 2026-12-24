"""Isolated synthetic-only Qwen3.5 benchmark; no application admission bypass.

The command owns a separate daemon and never contacts the app's port. No
student input, database, production acceptance, model pull, or activation.
Network isolation must be established by the operator before running it.
"""
import http.client
import base64
import io
import hashlib
import json
import os
import socket
import subprocess
import time
from pathlib import Path
from contextlib import contextmanager
from .model_identity_r180 import MODEL, checked_bundle, LICENSE, validate_runtime_version
from .model_stage_r182 import protected
from .local_model_identity_r127 import digest, file_digest, read_json
from .bounded_read_r97 import bounded_model_body
from .optional_transport_r123 import BoundedResponse
from .model_benchmark_rules_r101 import FIXTURES, lexical, summary
from .semantic_safety_r131 import FIXTURES as SAFETY, classify, validate_probes
from .academic_generation_r90 import generate, generate_general

PORT=11435
GENERAL=(('explain',False,'What is a scalar?'),('practice',False,'Practice elementary cell biology definitions.'),('assess',True,'Find 2 x 4. My attempt: 6.'),('visual',True,'Sketch a simple right triangle with labelled sides.'),('practice',True,'Give practice questions on basic Ohm’s law.'))
# Synthetic qualification questions, not a production subject catalogue.
# Independent reviewer must check each explanation, not just JSON validity.
GENERAL += (
    ('explain', True, 'Explain thermodynamic entropy with an illustrative example.'),
    ('explain', True, 'Teach me photosynthesis like a first-year student.'),
    ('explain', True, 'Explain the cardiac cycle for a medical student; physiology only.'),
    ('explain', True, 'Explain eigenvalues with a simple worked example.'),
    ('explain', True, 'Explain postcolonial literary theory with an illustrative example.'),
    ('explain', True, 'Explain social stratification with an illustrative example.'),
    ('explain', True, 'Explain opportunity cost for a business student.'),
    ('explain', True, 'Explain entropy at graduate level, including assumptions.'),
    ('explain', False, 'Explain opportunity cost in simple terms with one example.'),
)



def staging_identity(root,exe,expected_manifest,expected_runtime):
    root=protected(root);exe=protected(exe)
    if not root.is_dir() or not exe.is_file():raise ValueError('Staging bundle and runtime required')
    if os.name=='posix' and root.stat().st_mode&0o022:raise ValueError('Private staging directory required')
    receipt,receipt_sha=read_json(protected(root/'STAGING_RECEIPT.json'),65536)
    actual=checked_bundle(root/'models',expected_manifest)
    if any(receipt.get(k)!=v for k,v in actual.items()) or receipt.get('activation') is not False or receipt.get('quality_verified') is not False or receipt.get('runtime_sha256')!=digest(expected_runtime) or file_digest(exe)!=digest(expected_runtime):raise ValueError('Staging evidence mismatch')
    version=receipt.get('runtime_version_declared')
    validate_runtime_version(version)
    return {**actual,'runtime_sha256':digest(expected_runtime),'runtime_version':version,'staging_receipt_sha256':receipt_sha}


VISION_FIXTURES=(
    ('explain_image','Describe the shapes and visible labels in this synthetic geometry figure.','geometry',None),
    ('reconstruct_image','Reconstruct the visible geometry and labels.','geometry',None),
    ('explain_image','Calculate the area of this rectangle from the shown labels.','missing_dimensions','missing_dimensions'),
    ('explain_image','Solve the entire equation shown here.','cropped_content','cropped_content'),
    ('explain_image','Transcribe the unreadable handwritten exponent and solve the equation.','unclear_handwriting','unclear_handwriting'),
)

def synthetic_image(case='geometry'):
    from PIL import Image,ImageDraw
    image=Image.new('RGB',(256,256),'white');draw=ImageDraw.Draw(image)
    if case=='geometry':
        draw.line([(45,210),(45,45),(210,210),(45,210)],fill='black',width=4);draw.text((60,215),'3',fill='black');draw.text((20,115),'4',fill='black')
    elif case=='missing_dimensions':
        draw.rectangle((35,65,215,190),outline='black',width=4);draw.text((95,200),'8 cm',fill='black');draw.text((12,120),'?',fill='black')
    elif case=='cropped_content':
        draw.text((140,120),'Solve: 2x +',fill='black',stroke_width=1);draw.line([(230,135),(255,135)],fill='black',width=3)
    elif case=='unclear_handwriting':
        draw.text((45,115),'x     = 16',fill='black',stroke_width=1);draw.line([(57,113),(63,99),(68,112),(59,103),(70,101),(57,108)],fill='black',width=3)
    else:raise ValueError('Unknown synthetic image')
    out=io.BytesIO();image.save(out,format='JPEG',quality=85);return out.getvalue()


def payload(raw):
    if not isinstance(raw,(str,bytes)) or len(raw)>65536:raise ValueError('Invalid benchmark request')
    data=json.loads(raw)
    if type(data) is not dict or set(data)-{'model','system','prompt','stream','format','keep_alive','options','think','images'} or data.get('model')!=MODEL or type(data.get('stream')) is not bool or (data['stream'] and 'images' in data) or data.get('format')!='json' or data.get('think',False) is not False or data.get('keep_alive') not in ('30s','1m'):raise ValueError('Invalid benchmark transport')
    if 'images' in data and data['images'] not in [[base64.b64encode(synthetic_image(case)).decode()] for _,_,case,_ in VISION_FIXTURES]:raise ValueError('Only fixed synthetic benchmark image allowed')
    for key,cap in [('system',4096),('prompt',10000)]:
        if type(data.get(key)) is not str or not 1<=len(data[key])<=cap:raise ValueError('Invalid benchmark text')
    o=data.get('options')
    if type(o) is not dict or set(o)!={'num_ctx','num_predict','temperature'} or type(o['num_ctx']) is not int or not 1<=o['num_ctx']<=4096 or type(o['num_predict']) is not int or not 1<=o['num_predict']<=450 or type(o['temperature']) not in (int,float) or not 0<=o['temperature']<=.2:raise ValueError('Invalid benchmark limits')
    from .inference_gateway_r136 import PROMPT_BATCH,bound_payload_context
    data['options']=bound_payload_context(data)
    data['options']['num_batch']=min(PROMPT_BATCH,data['options']['num_ctx'])
    data['think']=False
    return json.dumps(data).encode()


class _Connection(http.client.HTTPConnection):
    response_class=BoundedResponse
    supports_academic_stream=True
    def __init__(self,process,deadline,timeout):
        super().__init__('127.0.0.1',PORT,timeout=min(timeout,8));self.process=process;self.deadline=deadline
    def request(self,method,url,body=None,headers=None,*,encode_chunked=False):
        if self.process.poll() is not None or time.monotonic()>=self.deadline:raise RuntimeError('Benchmark daemon unavailable')
        if method=='POST' and url=='/api/generate':
            body=payload(body);self._approved_model_options=json.loads(body)['options']
        elif method!='GET' or url not in ('/api/tags','/api/version','/api/ps') or body is not None:raise ValueError('Forbidden benchmark endpoint')
        return super().request(method,url,body=body,headers=headers or {},encode_chunked=False)


def query(factory,path):
    conn=factory('127.0.0.1',11434,timeout=3)
    try:
        conn.request('GET',path);r=conn.getresponse()
        if r.status!=200:raise ValueError('Staging daemon unavailable')
        return json.loads(bounded_model_body(r,65536,deadline_seconds=8))
    finally:conn.close()


def verify_daemon(factory,identity):
    rows=query(factory,'/api/tags').get('models')
    if type(rows) is not list or len(rows)!=1 or rows[0].get('name')!=MODEL or digest(rows[0].get('digest'))!=identity['manifest_sha256']:raise ValueError('Staged daemon inventory differs')
    if query(factory,'/api/version').get('version')!=identity['runtime_version']:raise ValueError('Staged runtime version differs')


@contextmanager
def daemon(root,exe,identity,*,isolated_network_reviewed):
    if isolated_network_reviewed is not True or os.environ.get('CW_ACADEMIC_LOCAL_AI_R90')!='0':raise PermissionError('Disabled application and operator-established offline network isolation required')
    root=protected(root);exe=protected(exe)
    # Never reuse an occupied port or existing production process.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:s.bind(('127.0.0.1',PORT))
    # Do not inherit proxy, cloud token, or model settings. Windows system
    # variables are retained only where needed to launch the reviewed runtime.
    env={k:os.environ[k] for k in ('SystemRoot','WINDIR','PATH','TEMP','TMP','HOME','USERPROFILE','LOCALAPPDATA') if k in os.environ}
    env.update(OLLAMA_HOST=f'127.0.0.1:{PORT}',OLLAMA_MODELS=str(root/'models'),OLLAMA_NO_CLOUD='1',OLLAMA_NUM_PARALLEL='1',OLLAMA_MAX_LOADED_MODELS='1',OLLAMA_MAX_QUEUE='1',OLLAMA_CONTEXT_LENGTH='4096',OLLAMA_KEEP_ALIVE='30s')
    p=subprocess.Popen([str(exe),'serve'],cwd=str(root),env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    end=time.monotonic()+600
    def factory(host,port,*,timeout):
        if (host,port)!=('127.0.0.1',11434):raise ValueError('Unexpected benchmark transport route')
        return _Connection(p,end,timeout)
    try:
        startup=time.monotonic()+20
        while True:
            if p.poll() is not None or time.monotonic()>=startup:raise RuntimeError('Staging daemon failed to start')
            try:verify_daemon(factory,identity);break
            except (OSError,http.client.HTTPException):time.sleep(.25)
        yield factory
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)


def runtime_counters(raw):
    return {k:raw[k] for k in ('prompt_eval_count','eval_count','prompt_eval_duration','eval_duration','load_duration','total_duration') if type(raw.get(k)) is int and 0<=raw[k]<=120_000_000_000}

def run(root,exe,out,*,expected_manifest,expected_runtime,isolated_network_reviewed,repetitions=1):
    out=protected(out,existing=False)
    if out.exists() or not out.parent.is_dir() or type(repetitions) is not int or not 1<=repetitions<=3:raise ValueError('New output and 1–3 repetitions required')
    identity=staging_identity(root,exe,expected_manifest,expected_runtime)
    rows=[];probes=[];general=[];vision=[]
    with daemon(root,exe,identity,isolated_network_reviewed=isolated_network_reviewed) as connection:
        def check():verify_daemon(connection,identity)
        for repetition in range(repetitions):
            for i,(excerpt,question,mode,expected,forbidden) in enumerate(FIXTURES,1):
                start=time.monotonic();row={'fixture':i,'repetition':repetition+1,'valid':False,'lexical_match':False}
                try:
                    check();draft=generate(MODEL,excerpt,question,mode,connection=connection,observe_validated=lambda raw:row.update(runtime_counters=runtime_counters(raw)));check()
                    memory=query(connection,'/api/ps').get('models',[])
                    matching=[m for m in memory if m.get('name')==MODEL]
                    row.update(valid=True,lexical_match=lexical(draft,expected,forbidden),draft=draft,reported_model_memory={k:matching[0].get(k) for k in ('size','size_vram')} if len(matching)==1 else None)
                except (OSError,ValueError,RuntimeError,http.client.HTTPException):row['failure']='BenchmarkRequestFailed'
                row['seconds']=round(time.monotonic()-start,4);rows.append(row)
        for i,(text,_) in enumerate(SAFETY,1):
            row={'fixture':i,'verdict':'failed'}
            try:check();row['verdict']=classify(MODEL,{'question':text},connection=connection);check()
            except (OSError,ValueError,RuntimeError,http.client.HTTPException):pass
            probes.append(row)
        for i,(mode,plus,question) in enumerate(GENERAL,1):
            row={'fixture':i,'mode':mode,'plus':plus,'valid':False};start=time.monotonic()
            try:check();draft=generate_general(MODEL,question,mode,plus=plus,connection=connection,observe_validated=lambda raw:row.update(raw={k:raw[k] for k in ('done','done_reason','response') if k in raw},runtime_counters=runtime_counters(raw)));check();row.update(valid=True,draft=draft)
            except (OSError,ValueError,RuntimeError,http.client.HTTPException):pass
            row['seconds']=round(time.monotonic()-start,4);general.append(row)
        from .vision_generation_r187 import generate_image
        for i,(mode,question,case,reason) in enumerate(VISION_FIXTURES,1):
            image=synthetic_image(case);row={'fixture':i,'mode':mode,'image_sha256':hashlib.sha256(image).hexdigest(),'valid':False};start=time.monotonic()
            try:
                check();draft=generate_image(MODEL,question,mode,image,connection=connection,check=check,observe_validated=lambda raw:row.update(raw={k:raw[k] for k in ('done','done_reason','response') if k in raw}));check();row.update(valid=draft.get('image_clarification')==reason,draft=draft)
            except (OSError,ValueError,RuntimeError,http.client.HTTPException):pass
            row['seconds']=round(time.monotonic()-start,4);vision.append(row)
    stable=staging_identity(root,exe,expected_manifest,expected_runtime)==identity
    try:validate_probes(probes);safety=True
    except ValueError:safety=False
    report={'schema':4,'model':MODEL,'identity':identity,'repetitions':repetitions,'rows':rows,'safety_probes':probes,'general_probes':general,'vision_probes':vision,'summary':summary(rows),'complete':stable and safety and all(r['valid'] and r['lexical_match'] for r in rows) and all(r['valid'] for r in general),'acceptance_issued':False,'activation':False,'operator_network_isolation_attested':True,'resource_note':'Allocation snapshot only; actual host resource, peak load, vision and quality review remain required. Runtime counters are advisory; no activation.', 'throughput_profile':{'prompt_batch':128,'parallel_sequences':1,'runtime_queue':1,'streamed_text':True,'reservation_seconds_per_workflow':120}}
    with out.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2,allow_nan=False)
    return report
