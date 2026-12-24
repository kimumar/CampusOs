import tempfile,unittest
from pathlib import Path
from closure_import_audit056 import inspect

class AuditTests(unittest.TestCase):
    def test_missing_local_module(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);pkg=root/'cwic';pkg.mkdir();(pkg/'__init__.py').write_text('');(pkg/'a.py').write_text('from .missing import x\nfrom django import settings\n')
            r=inspect(root);self.assertEqual(len(r['findings']),1);self.assertEqual(r['findings'][0]['missing_module'],'cwic.missing')
            (pkg/'missing.py').write_text('x=1');self.assertEqual(inspect(root)['findings'],[])
