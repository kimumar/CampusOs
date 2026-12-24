"""Negative and positive checks for the new candidate regression gate."""
import contextlib,io,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts import run_portable_acceptance_r343 as gate

class Gate(unittest.TestCase):
    def test_missing_suite_fails_closed(self):
        with tempfile.TemporaryDirectory() as path:
            with self.assertRaises(ValueError):gate.suites(Path(path))
    def check(self,output,code=0):
        with patch.object(gate,'suites',return_value=(['scripts.test_example'],[Path('test.js')])),patch.object(gate.subprocess,'run',side_effect=[subprocess.CompletedProcess([],0,'# tests 2\n# fail 0\n# skipped 0\n# cancelled 0\n# todo 0\n'),subprocess.CompletedProcess([],code,output)]),contextlib.redirect_stdout(io.StringIO()) as log:
            status=gate.run();self.assertIn('PORTABLE_ACCEPTANCE ',log.getvalue());return status
    def test_positive_and_failure(self):
        self.assertEqual(self.check('Ran 2 tests in 0.1s\nOK\n'),0)
        self.assertEqual(self.check('Ran 2 tests in 0.1s\nFAILED (failures=1)\n',1),1)
        self.assertEqual(self.check('Ran 2 tests in 0.1s\nOK (skipped=1)\n'),1)
        self.assertEqual(self.check('Ran 0 tests in 0.1s\nOK\n'),1)
        self.assertEqual(self.check('Ran 2 tests in 0.1s\nOK\n',1),1)
if __name__=='__main__':unittest.main()
