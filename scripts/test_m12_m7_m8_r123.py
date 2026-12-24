import copy,io,unittest,http.client,tempfile,hashlib,sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
from accounts.brain_sync_rules_r105 import validate,decision,digest
from cwic.optional_transport_r123 import BoundedResponse,reserve_exchange,HEADER_CAP,ENVELOPE_RESERVATION
from cwic.resource_admission_rules_r119 import next_reservation,HOURLY_BYTES
from scripts.bounded_server_output_r123 import drain,MARKER,run,MAX_STREAMS,STREAM_CAP
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)
class Sock:
    def __init__(self,data):self.data=data
    def makefile(self,*args,**kw):return io.BytesIO(self.data)
class R123(unittest.TestCase):
    def test_envelope_reservation_before_optional_io(self):
        calls=[]
        def check():calls.append('check')
        check.reserve_response=calls.append
        reserve_exchange(check,'/a',{'Accept':'x'},b'{}')
        self.assertEqual(calls,['check',ENVELOPE_RESERVATION])
        self.assertGreater(ENVELOPE_RESERVATION,HEADER_CAP)
        with self.assertRaises(ValueError):next_reservation(1,HOURLY_BYTES-1,1,ENVELOPE_RESERVATION)
    def test_oversize_request_rejected(self):
        for target,headers,body in (('/x',{'X':'x'*20000},None),('/x',{},b'x'*65537),('/'*20000,{},None),('/x',{},'not bytes')):
            with self.assertRaises(ValueError):reserve_exchange(lambda:self.fail('request admitted'),target,headers,body)
    def test_response_headers_preserve_body(self):
        r=BoundedResponse(Sock(b'HTTP/1.1 200 OK\r\nContent-Length: 3\r\nX-Test: yes\r\n\r\nabc'));r.begin();self.assertEqual(r.read(),b'abc');self.assertEqual(r.status,200);r.close()
    def test_response_aggregate_headers_and_interim_capped(self):
        line=b'X: '+b'x'*1000+b'\r\n'
        for data in (b'HTTP/1.1 200 OK\r\n'+line*70+b'\r\n', (b'HTTP/1.1 100 Continue\r\n'+line*10+b'\r\n')*8+b'HTTP/1.1 200 OK\r\n\r\n'):
            r=BoundedResponse(Sock(data));
            with self.assertRaises(ValueError):r.begin()
            r.close()
    def test_chunk_framing_and_trailer_capped(self):
        header=b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n'
        r=BoundedResponse(Sock(header+b'3\r\nabc\r\n0\r\n\r\n'));r.begin();self.assertEqual(r.read(),b'abc');r.close()
        line=b'X: '+b'x'*1000+b'\r\n'
        r=BoundedResponse(Sock(header+b'1\r\na\r\n0\r\n'+line*70+b'\r\n'));r.begin()
        with self.assertRaises(ValueError):r.read()
        r.close()
    def test_bounded_output_preserves_prefix_and_drains(self):
        src=io.BytesIO(b'x'*1000000);dst=io.BytesIO();self.assertTrue(drain(src,dst,1024));self.assertEqual(src.tell(),1000000);self.assertEqual(len(dst.getvalue()),1024);self.assertTrue(dst.getvalue().endswith(MARKER))
        dst=io.BytesIO();self.assertFalse(drain(io.BytesIO(b'hello'),dst,1024));self.assertEqual(dst.getvalue(),b'hello')
    def test_real_subprocess_streams_and_full_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);launcher=p/'launcher.py';profile=p/'profile.json';logs=p/'logs';logs.mkdir()
            launcher.write_text("import sys\nsys.stdout.write('x'*5000000);sys.stderr.write('y'*5000000)\n");profile.write_text('{}')
            h=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
            self.assertEqual(run(str(launcher),str(profile),h(launcher),h(profile),logs,'a'*32),0)
            self.assertEqual(len(list(logs.glob('*.log'))),2)
            for f in logs.glob('*.log'):self.assertEqual(f.stat().st_size,STREAM_CAP);self.assertTrue(f.read_bytes().endswith(MARKER))
            for i in range(MAX_STREAMS-2):(logs/f'server-retained-{i}.log').write_text('retain')
            with self.assertRaises(RuntimeError):run(str(launcher),str(profile),h(launcher),h(profile),logs,'b'*32)
            self.assertEqual(len(list(logs.glob('*.log'))),MAX_STREAMS);self.assertFalse((logs/'active.lock').exists())
    def trial(self):return {'id':'x','course_id':'a','minutes':25,'created_at':(NOW-timedelta(days=2)).isoformat(),'status':'helpful','baseline_minutes':20,'baseline_days':2,'routine':'retrieval','baseline_actions':1,'feedback_at':NOW.isoformat(),'observed_minutes':30,'observation_complete':True,'observed_actions':3}
    def test_method_validation_and_legacy(self):
        t=self.trial();self.assertEqual(validate('brain_interventions_r90',{'entries':[t]},NOW),{'entries':[t]})
        t={k:v for k,v in t.items() if k not in ('routine','baseline_actions','observed_actions')};self.assertEqual(validate('brain_interventions_r90',{'entries':[t]},NOW),{'entries':[t]})
    def test_method_reject_partial_or_fabricated_fields(self):
        for change in ({'observation_complete':False},{'observed_actions':0},{'baseline_actions':True},{'routine':'unknown'},{'note':'private'},{'feedback_at':(NOW-timedelta(days=1)).isoformat()}):
            with self.assertRaises(ValueError):validate('brain_interventions_r90',{'entries':[{**self.trial(),**change}]},NOW)
    def plan(self):return {'generated_at':NOW.isoformat(),'days':[{'date':'2026-12-10','capacity_minutes':60,'blocks':[{'start_minute':480,'end_minute':510},{'start_minute':550,'end_minute':580}]}]}
    def test_schedule_projection_clear_and_cas(self):
        value=self.plan();slot='brain_saved_plan_r123';self.assertEqual(validate(slot,value,NOW),value);self.assertEqual(validate(slot,{},NOW),{});self.assertEqual(decision(2,value,1,digest(value),{}),'conflict');self.assertEqual(decision(2,value,2,digest(value),{}),'write')
    def test_schedule_rejects_originals_overlap_capacity_future(self):
        for changes in ({'title':'private'},{'start_minute':500,'end_minute':550},{'start_minute':510,'end_minute':600},{'start_minute':1440,'end_minute':1455}):
            v=self.plan();v['days'][0]['blocks'][1].update(changes)
            with self.assertRaises(ValueError):validate('brain_saved_plan_r123',v,NOW)
        v=self.plan();v['days'][0]['date']='2026-12-30'
        with self.assertRaises(ValueError):validate('brain_saved_plan_r123',v,NOW)
    def test_integration_wiring(self):
        def text(p):return (ROOT/p).read_text()
        for p in ('careerjet044','discovery_jooble','discover_boards035','feed_adapters035','search038'):
            s=text('backend/campus_gigs/'+p+'.py');self.assertLess(s.index('reserve_request(check,req)'),s.index('BoundedHTTPSHandler()).open'))
        for p in ('Managed-CampusWalk-Server-M08','Resume-CampusWalk-R10'):
            s=text('scripts/'+p+'.ps1');self.assertIn('bounded_server_output_r123.py',s);self.assertNotIn('-RedirectStandardOutput',s)
        self.assertIn('PrivateRecoveryR123.additive',text('mobile/lib/services/lesson_notes_storage.dart'));self.assertIn('PrivateRecoveryR123.additive',text('mobile/lib/services/recall_session_storage.dart'))
        self.assertIn('requiresReview(witness,owner',text('mobile/lib/services/manual_backup051.dart'));self.assertIn('SavedPlanMetadataR123.project(plan)',text('mobile/lib/screens/brain_sync_r105.dart'))
        self.assertIn('RevisionM02.institutionalOrder',text('mobile/lib/screens/institutional_questions_m02.dart'))
        self.assertIn('fitObservations',text('mobile/lib/services/academic_retention_r99.dart'));self.assertIn('preferredRoutine',text('mobile/lib/services/academic_assistant_r90.dart'))
