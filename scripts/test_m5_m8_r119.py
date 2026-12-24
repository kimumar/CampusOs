"""Portable R119 targeted behavioral checks; no claim of Django/native acceptance."""
import io,unittest
from datetime import datetime,timezone
from pathlib import Path
from accounts.infra_readback_rules_r119 import tavily_remaining,reduced_monthly
from accounts.academic_sync_rules_r98 import validate_witnesses,witness_matches
from accounts.brain_sync_rules_r105 import validate
from cwic.resource_admission_rules_r119 import next_reservation,HOURLY_BYTES
from cwic.bounded_read_r97 import bounded_read
ROOT=Path(__file__).resolve().parents[1]
class R119(unittest.TestCase):
    def usage(self):return {'key':{'usage':20,'limit':100},'account':{'plan_usage':95,'plan_limit':150,'paygo_usage':0,'paygo_limit':0}}
    def test_readback_bound(self):
        self.assertEqual(tavily_remaining(self.usage()),(55,True))
        self.assertEqual(reduced_monthly(100,20,55),75)
        self.assertEqual(reduced_monthly(100,20,200),100)
    def test_readback_paygo(self):
        for key in ('paygo_usage','paygo_limit'):
            data=self.usage();data['account'][key]=1;self.assertEqual(tavily_remaining(data),(0,False))
    def test_readback_missing_and_malformed(self):
        for v in (None,True,-1,2.5,'10'):
            data=self.usage();data['key']['limit']=v
            with self.assertRaises(ValueError):tavily_remaining(data)
    def test_readback_exhausted(self):
        data=self.usage();data['key']['usage']=101;self.assertEqual(tavily_remaining(data),(0,True))
    def test_hourly_bound(self):
        self.assertEqual(next_reservation(1,HOURLY_BYTES-1,1,1),HOURLY_BYTES)
        with self.assertRaises(ValueError):next_reservation(1,HOURLY_BYTES,1,1)
        self.assertEqual(next_reservation(1,HOURLY_BYTES,2,8),8)
        with self.assertRaises(ValueError):next_reservation(2,0,1,1)
    def test_byte_reservation_precedes_read(self):
        body=io.BytesIO(b'abc');calls=[]
        def check():pass
        def reserve(n):calls.append(n);self.assertEqual(body.tell(),0);raise ValueError('full')
        check.reserve_response=reserve
        with self.assertRaises(ValueError):bounded_read(body,4,check)
        self.assertEqual(calls,[5]);self.assertEqual(body.tell(),0)
    def test_uncertain_body_keeps_reservation(self):
        body=io.BytesIO(b'abcdef');calls=[]
        def check():pass
        check.reserve_response=calls.append
        with self.assertRaises(ValueError):bounded_read(body,4,check)
        self.assertEqual(calls,[5])
    def test_witness_batches(self):
        w=['course','a',1,'a'*64,False];self.assertEqual(validate_witnesses([w]),[w])
        for bad in ([],[w,w],[['course','a',True,'a'*64,False]],[['task','x',1,'a'*63,False]],[['note','x',1,'a'*64,False]]):
            with self.assertRaises(ValueError):validate_witnesses(bad)
    def test_non_anchor_rollback(self):
        a=['course','a',5,'a'*64,False];b=['task','b',7,'b'*64,False]
        rows=[{'kind':'course','id':'a','revision':4,'digest':'a'*64,'deleted':False},{'kind':'task','id':'b','revision':7,'digest':'b'*64,'deleted':False}]
        self.assertTrue(witness_matches(b,rows[1]));self.assertFalse(all(witness_matches(w,r) for w,r in zip([a,b],rows)))
    def test_plan_prefs_and_clear(self):
        now=datetime.now(timezone.utc);value={'minutes':90,'available_start':420,'available_end':1320,'commitment_start':None,'commitment_end':None}
        self.assertEqual(validate('coach_settings',value,now),value);self.assertEqual(validate('coach_settings',{},now),{})
        for extra in ({'minutes':14},{'available_end':420},{'commitment_start':1},{'note':'private'}):
            with self.assertRaises(ValueError):validate('coach_settings',{**value,**extra},now)
    def test_actual_wiring(self):
        def read(p):return (ROOT/p).read_text()
        self.assertIn("lock('queue:'+consumer)",read('backend/cwic/event_delivery056.py'))
        self.assertIn("lock('queue:'+CONSUMER)",read('backend/cwic/recovery056.py'))
        self.assertIn('check.reserve_response=reserve_response',read('backend/cwic/source_admission_r97.py'))
        self.assertIn("metadataSyncR98('verify'",read('mobile/lib/services/academic_metadata_sync_r98.dart'))
        self.assertIn('observedAt:now',read('mobile/lib/services/academic_horizon_r103.dart'))
        for path in ('smart_notes_screen.dart','focus_study_screen.dart','shared_materials034e.dart'):
            self.assertIn('readPdfStream(file.readStream,file.size)',read('mobile/lib/screens/'+path))
    def test_reminder_preferences_never_enable_device(self):
        now=datetime.now(timezone.utc);value={'adaptive':True,'gentle':False,'quiet_start':1380,'quiet_end':420}
        self.assertEqual(validate('notification_preferences',value,now),value)
        for extra in ({'enabled':True},{'quiet_end':1380},{'adaptive':1}):
            with self.assertRaises(ValueError):validate('notification_preferences',{**value,**extra},now)
    def test_readback_cannot_renew_evidence(self):
        code=(ROOT/'backend/accounts/infra_readback_r119.py').read_text()
        self.assertIn("CW_TAVILY_USAGE_READBACK_APPROVED",code);self.assertIn("reserve('tavily')",code)
        self.assertNotIn('ProviderObservationR96.objects.create',code)
        self.assertNotIn('InfrastructureObservationR96.objects.create',code)
        self.assertIn("observation(current)!=original[6]",code)
