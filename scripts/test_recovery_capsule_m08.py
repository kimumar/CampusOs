import tempfile
from pathlib import Path
import unittest
from recovery_capsule_m08 import pack,unpack

class RecoveryCapsuleTests(unittest.TestCase):
    def test_private_staging_and_refusal_to_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);archive=p/'capsule.tar';dest=p/'staged'
            self.assertEqual(pack({'runtime_env':'ignored','signing_key':'ignored'},archive,reader=lambda _:b'fixture'),2)
            self.assertEqual(unpack(archive,dest),2)
            self.assertEqual((dest/'runtime_env').read_bytes(),b'fixture')
            with self.assertRaises(FileExistsError):unpack(archive,dest)
    def test_path_traversal_label_refused(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):pack({'../escape':'ignored'},Path(t)/'a.tar',reader=lambda _:b'fixture')
