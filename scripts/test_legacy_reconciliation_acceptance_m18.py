import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from legacy_reconciliation_acceptance_m18 import inspect


class LegacyAcceptanceM18Tests(unittest.TestCase):
    def test_exact_approval_required_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); approval = root / 'approval.json'
            approval.write_text('{"legacy.txt":"' + 'a'*64 + '"}')
            before = (root / 'target.txt')
            before.write_text('unchanged')
            with patch('legacy_reconciliation_acceptance_m18.inventory', return_value={'legacy.txt':'a'*64}):
                with patch('legacy_reconciliation_acceptance_m18.read_legacy', return_value={'legacy.txt':'a'*64}):
                    result = inspect(root, root, approval)
            self.assertTrue(result['exact_inventory_match'])
            self.assertFalse(result['live_files_changed'])
            self.assertEqual(before.read_text(), 'unchanged')

    def test_inventory_drift_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);approval=root/'approval.json';approval.write_text('{}')
            with patch('legacy_reconciliation_acceptance_m18.inventory', return_value={'new.txt':'b'*64}):
                with patch('legacy_reconciliation_acceptance_m18.read_legacy', return_value={}):
                    with self.assertRaises(ValueError):inspect(root,root,approval)

if __name__ == '__main__':unittest.main()
