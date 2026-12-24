import tempfile
import unittest
from pathlib import Path
from cwic.resource_rules056 import cgroup_metrics, integer

class ResourceRules056Tests(unittest.TestCase):
    def test_finite_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for k,v in {'memory.current':'104857600','memory.max':'209715200','cpu.max':'150000 100000','pids.current':'12','pids.max':'128'}.items():
                (p/k).write_text(v)
            d = cgroup_metrics(p)
            self.assertEqual(d['cgroup_memory_current_mib'],100)
            self.assertEqual(d['cgroup_memory_limit_percent'],50)
            self.assertEqual(d['cgroup_cpu_quota_cores'],1.5)
            self.assertEqual(d['cgroup_pids_limit'],128)
    def test_unknown_unlimited_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'memory.max').write_text('max')
            (p/'cpu.max').write_text('100000 0')
            (p/'pids.max').write_text('max')
            self.assertTrue(all(v is None for v in cgroup_metrics(p).values()))
        self.assertIsNone(integer('-1'))
        self.assertEqual(integer('0'),0)
