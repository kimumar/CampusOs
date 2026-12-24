import os,sys,subprocess,tempfile,time,unittest,io,socket,threading
from cwic.optional_transport_r123 import _HeaderReader
from unittest.mock import patch
from scripts.storage_guard_r124 import ensure_room,copy_stream,FLOOR
from pathlib import Path
from cwic.effective_pressure_r124 import cgroup_ancestors,pressure_scopes,windows_cpu_percent
from cwic.resource_limits_r98 import check_capacity,MIN_FREE
from cwic.database_capacity_r124 import database_free_bytes
from cwic.bounded_process_r124 import capture
from accounts.recovery_rules056 import legacy_conflict_free
ROOT=Path(__file__).resolve().parents[1]
class R124(unittest.TestCase):
    def test_windows_cpu_counters(self):
        self.assertEqual(windows_cpu_percent((10,20,30),(30,60,50)),100*40/60)
        self.assertEqual(windows_cpu_percent((0,0,0),(100,100,0)),0)
        for a,b in [((0,0,0),(0,0,0)),((2,0,0),(1,3,1)),((0,0,0),(9,8,2))]:self.assertIsNone(windows_cpu_percent(a,b))
    def test_nested_cgroup_ancestor_capacity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);mount=p/'cg';leaf=mount/'team'/'worker';leaf.mkdir(parents=True)
            (p/'membership').write_text('0::/service/team/worker\n');(p/'mountinfo').write_text(f'17 16 0:99 /service {mount} rw - cgroup2 cgroup rw\n')
            self.assertEqual(cgroup_ancestors(p/'membership',p/'mountinfo'),[leaf,leaf.parent,mount])
            for folder in [leaf,leaf.parent,mount]:
                (folder/'memory.max').write_text('1000');(folder/'memory.current').write_text('100');(folder/'pids.max').write_text('100');(folder/'pids.current').write_text('1');(folder/'cpu.pressure').write_text('some avg10=2.00 avg60=1.00 avg300=0.00 total=12\n')
            (leaf.parent/'memory.current').write_text('990');(mount/'pids.current').write_text('97');(leaf/'cpu.pressure').write_text('some avg10=81.0\n')
            scopes=pressure_scopes([leaf,leaf.parent,mount]);self.assertEqual(scopes[:3],[(10.0,1,100,81.0),(99.0,1,100,2.0),(10.0,97,100,2.0)])
            for m,c,l,cpu in scopes[:3]:
                with self.assertRaises(ValueError):check_capacity(MIN_FREE,memory_percent=m,pids_current=c,pids_limit=l,cpu_percent=cpu)
            (leaf/'memory.max').write_text('invalid')
            with self.assertRaises(ValueError):pressure_scopes([leaf])
    def test_cgroup_hidden_or_traversal_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'mounts').write_text('');(p/'membership').write_text('0::/not-visible\n')
            with self.assertRaises(ValueError):cgroup_ancestors(p/'membership',p/'mounts')
            (p/'membership').write_text('0::/../bad\n')
            with self.assertRaises(ValueError):cgroup_ancestors(p/'membership',p/'mounts')
    def test_database_witness_freshness_and_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'witness';p.write_text('CW_DB_CAPACITY_V1\ndb\nmain\n100\n12345\n')
            self.assertEqual(database_free_bytes(p,'db','main',190),12345)
            for host,name,now in [('db','main',191),('db','main',99),('wrong','main',100),('db','wrong',100)]:
                with self.assertRaises(ValueError):database_free_bytes(p,host,name,now)
            with self.assertRaises(ValueError):check_capacity(database_free_bytes(p,'db','main',100))
            p.write_text('x'*4097)
            with self.assertRaises(ValueError):database_free_bytes(p,'db','main',100)
    def test_real_db_probe_and_failure_retains_previous(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);data=p/'data';data.mkdir();(data/'pg_wal').mkdir();(data/'pg_tblspc').mkdir();(data/'pg_tblspc'/'123').symlink_to(data/'pg_wal',target_is_directory=True)
            out=p/'current';env={**os.environ,'PGDATA':str(data),'POSTGRES_DB':'main','CW_DB_CAPACITY_HOST':'db','CW_DB_CAPACITY_FILE':str(out)}
            subprocess.run(['sh',str(ROOT/'deploy048/db_capacity_r124.sh')],env=env,check=True,timeout=5)
            self.assertGreater(database_free_bytes(out,'db','main'),0);previous=out.read_bytes();(data/'pg_tblspc'/'123').unlink();(data/'pg_tblspc'/'123').symlink_to(data/'missing')
            self.assertNotEqual(subprocess.run(['sh',str(ROOT/'deploy048/db_capacity_r124.sh')],env=env,timeout=5).returncode,0);self.assertEqual(out.read_bytes(),previous)
    def test_subprocess_output_cap_and_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            def call(code,cap=1024,timeout=3):return capture([sys.executable,'-c',code],cwd=d,env=os.environ,cap=cap,timeout=timeout)
            self.assertEqual(call("import sys;sys.stdout.write('a'*1024)"),b'a'*1024)
            with self.assertRaises(ValueError):call("import sys;sys.stdout.write('a'*1000000)")
            with self.assertRaises(subprocess.TimeoutExpired):call('import time;time.sleep(5)',timeout=.1)
            with self.assertRaises(subprocess.CalledProcessError):call('raise SystemExit(2)')
    def test_header_trickle_hard_deadline_and_buffer_preserved(self):
        a,b=socket.socketpair()
        try:
            a.settimeout(1)
            with a.makefile('rb') as fp:
                b.sendall(b'X: y\r\nbody');reader=_HeaderReader(fp)
                self.assertEqual(reader.readline(),b'X: y\r\n');self.assertEqual(fp.read(4),b'body')
                def drip():
                    try:
                        for _ in range(20):b.sendall(b'x');time.sleep(.025)
                    except OSError:pass
                t=threading.Thread(target=drip,daemon=True);t.start();reader=_HeaderReader(fp);reader.end=time.monotonic()+.12;start=time.monotonic()
                with self.assertRaises(TimeoutError):reader.readline()
                self.assertLess(time.monotonic()-start,.6)
        finally:a.close();b.close()
    def test_backup_scratch_reserve(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out";self.assertEqual(copy_stream(io.BytesIO(b"data"),p),4)
            with self.assertRaises(FileExistsError):copy_stream(io.BytesIO(b"other"),p)
            self.assertEqual(p.read_bytes(),b"data")
            with patch("scripts.storage_guard_r124.shutil.disk_usage",return_value=type("Usage",(),{"free":FLOOR-1})()):
                with self.assertRaises(ValueError):copy_stream(io.BytesIO(b"data"),Path(d)/"new")
            self.assertFalse((Path(d)/"new").exists())
    def test_legacy_exact_replay_only(self):
        row={'id':'x','updated_at':'old','text':'current'}
        self.assertTrue(legacy_conflict_free(False,row,False,dict(reversed(list(row.items())))))
        for candidate in [{**row,'updated_at':'new'},{**row,'text':'changed'}]:self.assertFalse(legacy_conflict_free(False,row,False,candidate))
        self.assertFalse(legacy_conflict_free(False,row,True,{'deleted':True}))
        self.assertFalse(legacy_conflict_free(True,row,False,row));self.assertTrue(legacy_conflict_free(False,{'deleted':True},True,{'is_deleted':True}))
        self.assertFalse(legacy_conflict_free(False,None,False,row))
    def test_batch_guard_and_private_recovery_wiring(self):
        def text(p):return (ROOT/p).read_text()
        s=text('backend/accounts/cloud_views.py');self.assertLess(s.index('clock=lock_clock(owner)'),s.index('legacy_conflict_free(obj.'));self.assertLess(s.index('legacy_conflict_free(obj.'),s.index('for kind,rid,payload,timestamp,deleted in pending:'));self.assertNotIn('obj.save(',s)
        s=text('mobile/lib/services/manual_backup051.dart');self.assertIn('choice.local',s);self.assertIn('fresh.value,choice.proposal!.value',s);self.assertIn('requiresReview(witness,owner',s);self.assertIn('m02::cgpa_pending_slot_m24',s)
        self.assertIn('syncCloud:false',text('mobile/lib/screens/manual_backup051_screen.dart'))
        s=text('backend/cwic/worklife_health056.py');self.assertLess(s.index('reserve_exchange(check,target,headers)'),s.index('conn.request('))
        self.assertIn('dbcapacity:/srv/db-capacity:ro',text('deploy048/compose.yml'))
if __name__=='__main__':unittest.main()
