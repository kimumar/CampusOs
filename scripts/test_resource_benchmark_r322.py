import copy,json,hashlib,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.resource_benchmark_rules_r322 import evaluate_resource_trials,plan_digest,validate_plan

class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.candidate='a'*64
        self.plan={'schema':1,'synthetic_workloads_only':True,'trials':[]}
        self.batch={'schema':1,'candidate_sha256':self.candidate,'observations':[]}
    def add(self,kind,environment,metrics,load=1,status='observed',arm='logical'):
        id=str(len(self.plan['trials'])); self.plan['trials'].append(dict(id=id,kind=kind,environment=environment,workload='fixture',arm=arm,instrument='test instrument',load=load));p=id+'.json';b=json.dumps(metrics).encode();(self.root/p).write_bytes(b)
        row=dict(id=id,status=status,reviewer='fixture reviewer',device_reference='fixture device',trace_path=p,trace_sha256=hashlib.sha256(b).hexdigest(),metrics=metrics,failure_reason='fixture failure' if status=='failed' else None);self.batch['observations'].append(row);return row
    def report(self):
        self.batch['plan_sha256']=plan_digest(self.plan);return evaluate_resource_trials(self.plan,self.batch,self.root,self.candidate)
    def test_ratings(self):
        self.add('student_review','android-low-end',dict(clarity=3,usefulness=4,naturalness=2,context=5,trust_calibration=4));r=self.report();self.assertEqual(r['observed'],1);self.assertFalse(r['acceptance_issued']);self.assertEqual(r['trials'][0]['result']['clarity'],3)
    def test_device(self):
        self.add('device','android-low-end',dict(elapsed_ms=100,peak_pss_bytes=1000,frames=10,slow_frames=2));self.assertEqual(self.report()['trials'][0]['result']['slow_frame_rate'],.2)
    def test_scale(self):
        self.add('scale','isolated-backend',dict(elapsed_ms=1000,arrivals=5,completed=3,failed=1,rejected=1,latency_ms=[30,50,70]),5);r=self.report()['trials'][0]['result'];self.assertEqual((r['throughput_per_second'],r['p95_ms'],r['failed']),(3,70,1))
    def test_storage(self):
        self.add('storage','android-low-end',dict(before_bytes=120,after_bytes=100));self.assertEqual(self.report()['trials'][0]['result']['delta_bytes'],-20)
    def test_network(self):
        self.add('network','pwa-representative',dict(rx_before_bytes=10,rx_after_bytes=25,tx_before_bytes=50,tx_after_bytes=52));self.assertEqual(self.report()['trials'][0]['result'],dict(rx_bytes=15,tx_bytes=2))
    def test_battery(self):
        self.add('battery','android-low-end',dict(elapsed_ms=3600000,charge_before_uah=200,charge_after_uah=180,plugged_in=False));self.assertEqual(self.report()['trials'][0]['result']['device_average_current_ua'],20)
    def test_missing_failed_no_median(self):
        self.add('storage','android-low-end',dict(before_bytes=10,after_bytes=15));self.add('storage','android-low-end',None,status='failed');self.add('storage','android-low-end',dict(before_bytes=0,after_bytes=0));self.batch['observations'].pop();r=self.report();self.assertEqual((r['observed'],r['failed'],r['missing']),(1,1,1));self.assertIsNone(next(iter(r['cohorts'].values()))['median'])
    def test_bad_ratings(self):
        self.add('student_review','android-low-end',dict(clarity=True,usefulness=4,naturalness=2,context=5,trust_calibration=4));self.assertRaises(ValueError,self.report)
    def test_bad_device(self):
        self.add('device','android-low-end',dict(elapsed_ms=100,peak_pss_bytes=1,frames=1,slow_frames=2));self.assertRaises(ValueError,self.report)
    def test_scale_counts(self):
        self.add('scale','isolated-backend',dict(elapsed_ms=1000,arrivals=5,completed=3,failed=0,rejected=1,latency_ms=[30,50,70]),5);self.assertRaises(ValueError,self.report)
    def test_scale_latencies(self):
        self.add('scale','isolated-backend',dict(elapsed_ms=1000,arrivals=5,completed=3,failed=1,rejected=1,latency_ms=[30,50]),5);self.assertRaises(ValueError,self.report)
    def test_network_reset(self):
        self.add('network','pwa-representative',dict(rx_before_bytes=10,rx_after_bytes=5,tx_before_bytes=50,tx_after_bytes=52));self.assertRaises(ValueError,self.report)
    def test_plugged(self):
        self.add('battery','android-low-end',dict(elapsed_ms=3600000,charge_before_uah=200,charge_after_uah=180,plugged_in=True));self.assertRaises(ValueError,self.report)
    def test_tampered_trace(self):
        r=self.add('storage','android-low-end',dict(before_bytes=1,after_bytes=2));(self.root/r['trace_path']).write_text('changed');self.assertRaises(ValueError,self.report)
    def test_duplicate(self):
        r=self.add('storage','android-low-end',dict(before_bytes=1,after_bytes=2));self.add('storage','android-low-end',dict(before_bytes=1,after_bytes=2));self.batch['observations'][1]=copy.deepcopy(r);self.assertRaises(ValueError,self.report)
    def test_candidate_and_plan_pin(self):
        self.add('storage','android-low-end',dict(before_bytes=1,after_bytes=2));self.report();self.assertRaises(ValueError,evaluate_resource_trials,self.plan,self.batch,self.root,'b'*64);self.plan['trials'][0]['load']=3;self.assertRaises(ValueError,evaluate_resource_trials,self.plan,self.batch,self.root,self.candidate)
    def test_path_escape(self):
        r=self.add('storage','android-low-end',dict(before_bytes=1,after_bytes=2));r['trace_path']='../escape';self.assertRaises(ValueError,self.report)
    def test_no_portable_claims_native(self):
        self.add('device','portable-node',dict(elapsed_ms=1,peak_pss_bytes=1,frames=1,slow_frames=0));self.assertRaises(ValueError,self.report)
    def test_preregistered_no_observations(self):
        self.plan=json.loads((Path(__file__).parent/'fixtures/resource_evaluation_r322.json').read_text());r=self.report();self.assertEqual(r['missing'],len(self.plan['trials']));self.assertTrue(all(c['median'] is None for c in r['cohorts'].values()))
if __name__=='__main__':unittest.main()
