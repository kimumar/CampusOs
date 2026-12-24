import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess,sys
from .worker_lock_m07 import file_cycle_lock


class WorkerLockM07(unittest.TestCase):
    def test_exclusion_and_release(self):
        with TemporaryDirectory() as folder:
            lock=Path(folder)/'test.lock'
            with file_cycle_lock(lock) as first:
                self.assertTrue(first)
                with file_cycle_lock(lock) as second:self.assertFalse(second)
            with file_cycle_lock(lock) as third:self.assertTrue(third)
            self.assertTrue(lock.is_file())

    def test_release_after_exception(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'test.lock'
            with self.assertRaises(RuntimeError):
                with file_cycle_lock(path) as acquired:
                    self.assertTrue(acquired)
                    raise RuntimeError('synthetic interruption')
            with file_cycle_lock(path) as acquired:self.assertTrue(acquired)

    def test_separate_process_and_crash_release(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'test.lock'
            code='from cwic.worker_lock_m07 import file_cycle_lock; import sys,time\nwith file_cycle_lock(sys.argv[1]) as got:\n print(got,flush=True); time.sleep(30)'
            process=subprocess.Popen([sys.executable,'-B','-c',code,str(path)],cwd=Path(__file__).resolve().parents[1],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertEqual(process.stdout.readline().strip(),'True')
                with file_cycle_lock(path) as acquired:self.assertFalse(acquired)
            finally:
                process.kill();process.communicate(timeout=5)
            with file_cycle_lock(path) as acquired:self.assertTrue(acquired)
