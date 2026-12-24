import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from cleanup_validation_m08 import cleanup
from dependency_lock_m08 import generate, verify, HEADER, input_hash
from disaster_bundle_m08 import create, restore, verify_tree

ROOT = Path(__file__).resolve().parents[1]

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root = Path(t.name); self.workspace = self.root/'CampusWalk-M08-Validation'; self.workspace.mkdir()
        self.stage = self.workspace/('a'*32); self.stage.mkdir()
        for name in ('PACKAGE_CONTENT_SHA256.json', 'CANDIDATE_SOURCE_SHA256.json', 'BASELINE_SOURCE_SHA256.json'):
            (self.stage/name).write_text('{}')
    def test_successful_stage_removed_only(self):
        other = self.workspace/('b'*32); other.mkdir(); (other/'keep').write_text('backup')
        cleanup(self.workspace,self.stage)
        self.assertFalse(self.stage.exists()); self.assertEqual((other/'keep').read_text(),'backup')
    def test_wrong_parent_refused(self):
        with self.assertRaises(ValueError): cleanup(self.workspace, self.root)
    def test_non_guid_refused(self):
        other = self.workspace/'backup'; other.mkdir()
        with self.assertRaises(ValueError): cleanup(self.workspace,other)
    def test_missing_identity_refused(self):
        (self.stage/'BASELINE_SOURCE_SHA256.json').unlink()
        with self.assertRaises(FileNotFoundError): cleanup(self.workspace,self.stage)
    def test_cleanup_wired_only_after_success(self):
        s=(ROOT/'scripts/Invoke-CampusWalk-M08.ps1').read_text()
        self.assertLess(s.index('validation failed; workspace retained'),s.index('cleanup_validation_m08.py'))
        self.assertIn('if (!$ValidationReceiptPath)',s)

class LockTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.req=self.root/'req.txt';self.req.write_text('Django>=5.2,<5.3\npsycopg[binary]>=3.2,<4\n')
        self.lock=self.root/'lock';self.report=self.root/'report.json'
        self.data={'environment':{'python_version':'3.12','implementation_name':'cpython','sys_platform':'linux','platform_machine':'x86_64'},'install':[]}
        for name,version in [('Django','5.2.1'),('psycopg','3.2.1'),('psycopg-binary','3.2.1')]:
            self.data['install'].append({'metadata':{'name':name,'version':version},'download_info':{'url':'https://example.invalid/'+name+'.whl','archive_info':{'hashes':{'sha256':'a'*64}}},'is_direct':False,'is_yanked':False})
    def make(self):
        self.report.write_text(json.dumps(self.data));generate(self.req,self.report,self.lock)
    def test_evidence_format(self):
        self.make();self.assertEqual(verify(self.req,self.lock),3);self.assertIn('psycopg[binary]==',self.lock.read_text())
    def test_missing_lock(self):
        with self.assertRaises(FileNotFoundError): verify(self.req,self.lock)
    def test_input_drift(self):
        self.make();self.req.write_text('Django>=5.2,<5.4\n')
        with self.assertRaises(ValueError):verify(self.req,self.lock)
    def test_wrong_platform(self):
        self.data['environment']['platform_machine']='aarch64'
        with self.assertRaises(ValueError):self.make()
    def test_source_distribution_refused(self):
        self.data['install'][0]['download_info']['url']='https://example.invalid/pkg.tar.gz'
        with self.assertRaises(ValueError):self.make()
    def test_missing_binary_extra(self):
        self.data['install'].pop()
        with self.assertRaises(ValueError):self.make()
        self.assertFalse(self.lock.exists())
    def test_invalid_hash(self):
        self.data['install'][0]['download_info']['archive_info']['hashes']['sha256']='bad'
        with self.assertRaises(ValueError):self.make()
    def test_no_unpinned_ci_install(self):
        ci=(ROOT/'.github/workflows/campuswalk-ci.yml').read_text();docker=(ROOT/'deploy048/Dockerfile').read_text()
        for src in (ci,docker):self.assertIn('--require-hashes',src);self.assertIn('--only-binary=:all:',src)
        self.assertNotIn('run: flutter pub get\n',ci)
        self.assertIn('flutter pub get --enforce-lockfile',ci)

class BackupTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.work=self.root/'work';self.work.mkdir()
        (self.work/'database.dump').write_bytes(b'synthetic dump; not postgres')
        for name in ('media','state'):
            with tarfile.open(self.work/(name+'.tar'),'w') as tar:
                data=name.encode();m=tarfile.TarInfo('folder/item');m.size=len(data);tar.addfile(m,io.BytesIO(data))
    def test_round_trip(self):
        meta=create(self.work,'a'*40,'sha256:'+'b'*64); dest=self.root/'restored'
        self.assertEqual(restore(self.work/'bundle.tar',dest),meta)
        self.assertEqual((dest/'media/folder/item').read_bytes(),b'media');self.assertEqual((dest/'state/folder/item').read_bytes(),b'state')
    def test_v2_inventory_roundtrip(self):
        inventory=self.work/'database-inventory.jsonl'
        rows=[dict(kind='table',schema='public',name=n,rows=1) for n in ('django_migrations','accounts_studentuser')]
        rows.append(dict(kind='sequence',schema='public',name='student_id_seq',last_value=1,is_called=True))
        inventory.write_text(''.join(json.dumps(row)+'\n' for row in rows))
        meta=create(self.work,'a'*40,'sha256:'+'b'*64)
        self.assertEqual(meta['version'],2)
        self.assertEqual(restore(self.work/'bundle.tar',self.root/'restored'),meta)
        self.assertEqual((self.root/'restored'/inventory.name).read_bytes(),inventory.read_bytes())
    def test_v2_inventory_missing_required_table(self):
        (self.work/'database-inventory.jsonl').write_text(json.dumps(dict(kind='table',schema='public',name='django_migrations',rows=1))+'\n')
        with self.assertRaises(ValueError):create(self.work,'a'*40,'sha256:'+'b'*64)
    def test_traversal(self):
        p=self.work/'bad.tar'
        with tarfile.open(p,'w') as tar:
            m=tarfile.TarInfo('../escape');m.size=1;tar.addfile(m,io.BytesIO(b'x'))
        with self.assertRaises(ValueError):verify_tree(p,self.root/'bad')
        self.assertFalse((self.root/'escape').exists())
    def test_link(self):
        p=self.work/'bad.tar'
        with tarfile.open(p,'w') as tar:
            m=tarfile.TarInfo('link');m.type=tarfile.SYMTYPE;m.linkname='/etc/passwd';tar.addfile(m)
        with self.assertRaises(ValueError):verify_tree(p)
    def test_duplicate(self):
        p=self.work/'bad.tar'
        with tarfile.open(p,'w') as tar:
            for _ in range(2):tar.addfile(tarfile.TarInfo('duplicate'))
        with self.assertRaises(ValueError):verify_tree(p)
    def test_tampered_payload(self):
        create(self.work,'a'*40,'sha256:'+'b'*64)
        (self.work/'database.dump').write_bytes(b'changed')
        p=self.root/'tampered.tar'
        with tarfile.open(p,'w') as tar:
            for name in ('database.dump','media.tar','state.tar','manifest.json'):tar.add(self.work/name,arcname=name)
        with self.assertRaises(ValueError):restore(p,self.root/'restored')
    def test_production_script_conservative(self):
        s=(ROOT/'deploy048/disaster-backup-m08.sh').read_text();r=(ROOT/'scripts/disaster-restore-rehearsal-m08.sh').read_text()
        self.assertIn('assert_quiet',s);self.assertIn('mountpoint -q',s);self.assertIn('readonly,volume-nocopy',s);self.assertIn('gpg --batch',s)
        self.assertIn('--network none',r);self.assertIn('--single-transaction',r);self.assertNotIn('--mount',r)

if __name__=='__main__':unittest.main()
