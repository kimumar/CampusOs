import tempfile,unittest
from pathlib import Path
from zipfile import ZipFile,ZipInfo
from exact_artifact_m19_r28 import exact,digest_file,inventory
from types import SimpleNamespace

class ExactArtifactTests(unittest.TestCase):
    def test_exact_and_mutation(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);z=root/'input.zip';out=root/'out'
            with ZipFile(z,'w') as f:f.writestr('nested/source.py','test');f.writestr('manifest.json','{}')
            sha=digest_file(z);self.assertEqual(exact(z,out,sha,True),2)
            (out/'nested/source.py').write_text('changed')
            with self.assertRaises(ValueError):exact(z,out,sha)
    def test_unsafe_members(self):
        for names in [('../escape',),('a','A'),('a','a/b'),('x\\y',),('x:ads',),('a/./b',)]:
            with self.subTest(names=names),tempfile.TemporaryDirectory() as t:
                z=Path(t)/'input.zip';out=Path(t)/'out'
                with ZipFile(z,'w') as f:
                    for n in names:f.writestr(n.replace('\\','/'),'test')
                if names==('x\\y',):
                    raw=z.read_bytes();self.assertEqual(raw.count(b'x/y'),2)
                    z.write_bytes(raw.replace(b'x/y',b'x\\y'))
                    with ZipFile(z) as f:self.assertEqual(f.infolist()[0].orig_filename,'x\\y')
                with self.assertRaises(ValueError):exact(z,out,digest_file(z),True)
                self.assertFalse(out.exists())
    def test_normalized_raw_name_rejected_before_extraction(self):
        for raw,normalized in [('x\\y','x/y'),('x\x00y','x')]:
            with self.subTest(raw=raw):
                entry=ZipInfo(normalized);entry.orig_filename=raw
                with self.assertRaises(ValueError):inventory(SimpleNamespace(infolist=lambda:[entry]))
    def test_raw_nul_member(self):
        with tempfile.TemporaryDirectory() as t:
            z=Path(t)/'input.zip';out=Path(t)/'out'
            with ZipFile(z,'w') as f:f.writestr('x/y','test')
            raw=z.read_bytes();self.assertEqual(raw.count(b'x/y'),2)
            z.write_bytes(raw.replace(b'x/y',b'x\x00y'))
            with ZipFile(z) as f:self.assertEqual(f.infolist()[0].orig_filename,'x\x00y')
            with self.assertRaises(ValueError):exact(z,out,digest_file(z),True)
            self.assertFalse(out.exists())
    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as t:
            z=Path(t)/'input.zip';i=ZipInfo('link');i.create_system=3;i.external_attr=0o120777<<16
            with ZipFile(z,'w') as f:f.writestr(i,'target')
            with self.assertRaises(ValueError):exact(z,Path(t)/'out',digest_file(z),True)
