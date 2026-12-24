import tempfile
import unittest
from pathlib import Path
from mobile_preflight056 import inspect

class MobilePreflightTests(unittest.TestCase):
    def test_absent_pubspec(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(inspect(d), ['Missing pubspec.yaml'])

    def test_missing_assets_and_native(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/'pubspec.yaml').write_text('flutter:\n  assets:\n    - assets/logo.png\n')
            (p/'pubspec.lock').write_text('lock fixture')
            self.assertEqual(inspect(p), ['Missing or invalid prerequisite: assets/logo.png'])
            self.assertIn('Missing Android adaptive icon foreground', inspect(p, True))
            (p/'assets').mkdir()
            (p/'assets/logo.png').write_bytes(b'bad')
            self.assertEqual(inspect(p), ['Invalid PNG signature: assets/logo.png'])
            (p/'assets/logo.png').write_bytes(b'\x89PNG\r\n\x1a\nfixture')
            self.assertEqual(inspect(p), [])
            self.assertTrue(inspect(p, True))

    def test_no_asset_declarations_not_a_pass(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/'pubspec.yaml').write_text('flutter: {}')
            (p/'pubspec.lock').write_text('fixture')
            self.assertTrue(inspect(p))
