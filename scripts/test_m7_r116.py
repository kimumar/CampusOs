"""Portable M7 tests; synthetic filesystem and fake Postgres tools only."""
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from cwic.pressure_r116 import pressure_avg10, host_memory_percent, writable_mounts, available_queue_slots
from cwic.resource_limits_r98 import check_capacity, MIN_FREE
from cwic.bounded_read_r97 import bounded_read
ROOT=Path(__file__).resolve().parents[1]

class Pressure(unittest.TestCase):
    def test_pressure_parse(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cpu.pressure'
            p.write_text('some avg10=12.25 avg60=1.0 avg300=0.0 total=4\nfull avg10=0.0 total=0\n')
            self.assertEqual(pressure_avg10(p),12.25)
            self.assertEqual(pressure_avg10(p,'full'),0)
            for value in ('nan','inf','101','-1','bad'):
                p.write_text('some avg10='+value)
                self.assertIsNone(pressure_avg10(p))
            self.assertIsNone(pressure_avg10(p.parent/'missing'))
    def test_memory_measurement(self):
        if os.name=='nt':self.skipTest('Linux fixture')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'meminfo';p.write_text('MemTotal: 1000 kB\nMemAvailable: 200 kB\n')
            self.assertEqual(host_memory_percent(p),80)
            p.write_text('MemTotal: 0 kB\nMemAvailable: 1 kB\n')
            self.assertIsNone(host_memory_percent(p))
    def test_cpu_and_memory_admission(self):
        check_capacity(MIN_FREE,cpu_percent=79.9,memory_percent=94.9)
        for kw in ({'cpu_percent':80},{'cpu_percent':float('nan')},{'memory_percent':95},{'pids_current':95,'pids_limit':100}):
            with self.assertRaises(ValueError):check_capacity(MIN_FREE,**kw)
    def test_volume_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'media').mkdir();(p/'db.sqlite3').touch()
            self.assertEqual(writable_mounts(p,p/'media'/'new',p/'db.sqlite3'),[p.resolve(),(p/'media').resolve()])
    def test_queue_backpressure(self):
        self.assertEqual([available_queue_slots(n,50) for n in (0,480,499,500,600)],[50,20,1,0,0])
        with self.assertRaises(ValueError):available_queue_slots(-1,50)
    def test_streamed_response_and_header(self):
        class Response(io.BytesIO):pass
        for length in ('9','bad','-1','0'*13):
            data=Response(b'abc');data.headers={'Content-Length':length}
            with self.assertRaises(ValueError):bounded_read(data,8,lambda:None)
            self.assertEqual(data.tell(),0)
        data=Response(b'123456789');data.headers={'Content-Length':'1'}
        with self.assertRaises(ValueError):bounded_read(data,8,lambda:None)
        data=Response(b'abc');data.headers={}
        self.assertEqual(bounded_read(data,8,lambda:None),b'abc')
    def test_diagnostic_logs_and_evidence(self):
        compose=(ROOT/'deploy048/compose.yml').read_text()
        self.assertIn("max-size: '10m'",compose)
        self.assertIn("max-file: '3'",compose)
        self.assertEqual(compose.count('logging: *diagnostic-logging'),4)
        self.assertNotIn('-delete',(ROOT/'deploy048/snapshot048.sh').read_text())

@unittest.skipIf(os.name=='nt','POSIX shell fixture')
class Snapshot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.backups=self.root/'backups';self.backups.mkdir()
        self.bin=self.root/'bin';self.bin.mkdir()
        self.script=self.root/'snapshot.sh';self.script.write_text((ROOT/'deploy048/snapshot048.sh').read_text().replace('/backups',str(self.backups)))
        self.env={**os.environ,'PATH':str(self.bin)+os.pathsep+os.environ['PATH']}
        self.fake('psql','echo 1024')
        self.fake('df',"printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\\nsynthetic 999999 1 999998 1%% /\\n'")
        self.fake('pg_dump','for arg in "$@"; do case "$arg" in --file=*) printf synthetic > "${arg#--file=}";; esac; done')
        self.fake('pg_restore','exit 0')
    def fake(self,name,code):
        p=self.bin/name;p.write_text('#!/bin/sh\n'+code+'\n');p.chmod(0o700)
    def execute(self):return subprocess.run(['sh',str(self.script),'once'],env=self.env,capture_output=True,text=True,timeout=10)
    def test_valid_snapshot_preserves_old_archive(self):
        old=self.backups/'campuswalk-old.dump';old.write_bytes(b'old');os.utime(old,(0,0))
        r=self.execute();self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(old.read_bytes(),b'old')
        self.assertEqual(len(list(self.backups.glob('*.sha256'))),1)
        self.assertFalse((self.backups/'.snapshot-lock').exists())
    def test_retention_cap_does_not_delete(self):
        for i in range(32):(self.backups/f'campuswalk-{i}.dump').write_bytes(b'evidence')
        r=self.execute();self.assertNotEqual(r.returncode,0);self.assertEqual(len(list(self.backups.iterdir())),32)
    def test_failed_dump_and_low_storage(self):
        self.fake('pg_dump','exit 1');self.assertNotEqual(self.execute().returncode,0)
        self.assertEqual(list(self.backups.iterdir()),[])
        self.fake('df',"printf 'header\\nsynthetic 1 1 1 1%% /\\n'")
        self.assertNotEqual(self.execute().returncode,0);self.assertEqual(list(self.backups.iterdir()),[])
    def test_lock_never_steals_uncertain_snapshot(self):
        lock=self.backups/'.snapshot-lock';lock.mkdir()
        self.assertNotEqual(self.execute().returncode,0);self.assertTrue(lock.is_dir())
