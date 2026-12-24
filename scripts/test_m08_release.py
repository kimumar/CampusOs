import hashlib
import json
import sqlite3
import stat
import tempfile
import unittest
import warnings
from pathlib import Path
from zipfile import ZipFile, ZipInfo
from contextlib import closing
from stage_m08 import stage_archive
from rehearse_m01_migration import sqlite_copy
from m01_install_transaction import OfflineTransaction, sha


def digest(data):return hashlib.sha256(data).hexdigest()


class StageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.archive=self.root/'release.zip';self.destination=self.root/'stage'
        body=b'x=1\n'; self.entries={'backend/source.py':body}
        base={'backend/source.py':'0'*64};candidate={'backend/source.py':digest(body)}
        patch={'version':1,'files':[{'path':'backend/source.py','action':'replace','baseline_sha256':'0'*64,'candidate_sha256':digest(body)}]}
        for n,data in [('BASELINE_SOURCE_SHA256.json',base),('CANDIDATE_SOURCE_SHA256.json',candidate),('PATCH_MANIFEST.json',patch)]:self.entries[n]=json.dumps(data).encode()
    def pack(self,extra=(),tamper=False):
        manifest={n:digest(v) for n,v in self.entries.items()}
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',UserWarning)
            with ZipFile(self.archive,'w') as z:
                for n,b in self.entries.items():z.writestr(n,b+b'bad' if tamper and n=='backend/source.py' else b)
                z.writestr('PACKAGE_CONTENT_SHA256.json',json.dumps(manifest))
                for n,b in extra:z.writestr(n,b)
        return sha(self.archive)
    def test_stage_pinned_archive(self):
        h=self.pack();r=stage_archive(self.archive,h,self.destination)
        self.assertTrue(r['staging_created']);self.assertFalse(r['live_install_authorized']);self.assertEqual(sha(self.archive),h)
        (self.destination/'backend/source.py').write_text('mutated staging');self.assertEqual(sha(self.archive),h)
    def reject(self,h):
        with self.assertRaises((ValueError,OSError)):stage_archive(self.archive,h,self.destination)
        self.assertFalse(self.destination.exists())
        self.assertFalse(list(self.root.glob('.cw-m08-*')))
    def test_raw_backslash_stage_rejected(self):
        self.pack()
        # Only rewrite the member headers, not JSON manifests or file content.
        with ZipFile(self.archive) as f:
            info=f.getinfo('backend/source.py');local=info.header_offset+30
            central=f.start_dir
        raw=bytearray(self.archive.read_bytes());old=b'backend/source.py';new=b'backend\\source.py'
        self.assertEqual(raw[local:local+len(old)],old)
        # The source is first in this controlled fixture's central directory.
        self.assertEqual(raw[central+46:central+46+len(old)],old)
        raw[local:local+len(old)]=new;raw[central+46:central+46+len(old)]=new
        self.archive.write_bytes(raw)
        with ZipFile(self.archive) as f:self.assertEqual(f.infolist()[0].orig_filename,'backend\\source.py')
        self.reject(sha(self.archive))
    def test_wrong_external_hash(self):self.pack();self.reject('0'*64)
    def test_tampered_manifest_content(self):self.reject(self.pack(tamper=True))
    def test_extra_entry(self):self.reject(self.pack([('unexpected.py',b'a')]))
    def test_duplicate_entry(self):self.reject(self.pack([('backend/source.py',b'a')]))
    def test_path_traversal(self):self.reject(self.pack([('../outside.py',b'a')]))
    def test_windows_path_collision(self):self.reject(self.pack([('BACKEND/SOURCE.PY',b'a')]))
    def test_manifested_directory_case_alias_rejected(self):
        # Both files are in the manifest; this is not an extra-entry failure.
        self.entries['BACKEND/other.py']=b'other'
        self.reject(self.pack())
    def test_manifested_nested_directory_case_alias_rejected(self):
        self.entries['backend/Nested/one.py']=b'1'
        self.entries['backend/nested/two.py']=b'2'
        self.reject(self.pack())
    def test_same_spelling_nested_directories_accepted(self):
        self.entries['backend/nested/one.py']=b'1'
        self.entries['backend/nested/two.py']=b'2'
        result=stage_archive(self.archive,self.pack(),self.destination)
        self.assertTrue(result['staging_created'])
        self.assertFalse(result['live_install_authorized'])
    def test_archive_copy_limit_cleans_scratch(self):
        from unittest.mock import patch
        h=self.pack()
        with patch('stage_m08.MAX_ARCHIVE_BYTES', 1):
            self.reject(h)
    def test_windows_reserved_name(self):self.reject(self.pack([('NUL.txt',b'a')]))
    def test_archive_symlink(self):
        info=ZipInfo('badlink');info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
        self.reject(self.pack([(info,b'backend/source.py')]))
    def test_existing_destination_untouched(self):
        self.destination.mkdir();(self.destination/'keep').write_text('do not overwrite')
        with self.assertRaises(ValueError):stage_archive(self.archive,self.pack(),self.destination)
        self.assertEqual((self.destination/'keep').read_text(),'do not overwrite')


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.src=self.root/'live.sqlite3';self.dst=self.root/'copy.sqlite3'
        with closing(sqlite3.connect(self.src)) as c,c:c.execute('create table student(id int)');c.execute('insert into student values(1)')
    def test_snapshot_with_committed_wal(self):
        with closing(sqlite3.connect(self.src)) as c:
            c.execute('pragma journal_mode=wal');c.execute('insert into student values(2)');c.commit()
            sqlite_copy(self.src,self.dst)
        with closing(sqlite3.connect(self.dst)) as c:self.assertEqual(c.execute('select count(*) from student').fetchone()[0],2)
    def test_existing_destination_untouched(self):
        self.dst.write_bytes(b'keep')
        with self.assertRaises(ValueError):sqlite_copy(self.src,self.dst)
        self.assertEqual(self.dst.read_bytes(),b'keep')
    def test_corrupt_db_cleans_failed_copy(self):
        self.src.write_bytes(b'not a db')
        with self.assertRaises(sqlite3.DatabaseError):sqlite_copy(self.src,self.dst)
        self.assertFalse(self.dst.exists())
    def test_busy_snapshot_bounded(self):
        with closing(sqlite3.connect(self.src)) as c:
            c.execute('begin exclusive')
            with self.assertRaises(TimeoutError):sqlite_copy(self.src,self.dst,timeout_seconds=.1)
        self.assertFalse(self.dst.exists())


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.target=root/'target';self.target.mkdir();self.pkg=root/'pkg';self.pkg.mkdir();self.backup=root/'backup'
        for path,value in [(self.target/'a.py','old'),(self.target/'same.py','unchanged'),(self.pkg/'a.py','new'),(self.pkg/'same.py','unchanged')]:path.write_text(value)
        self.db=self.target/'data.sqlite3';self.migrated=root/'migrated.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:c.execute('create table student(id int)')
        sqlite_copy(self.db,self.migrated)
        self.tx=OfflineTransaction(self.target,self.pkg,self.backup,'data.sqlite3',{n:sha(self.target/n) for n in ('a.py','same.py')},{n:sha(self.pkg/n) for n in ('a.py','same.py')},lambda:True)
    def test_untouched_drift_blocks_rollback_before_mutation(self):
        state=self.tx.prepare(self.migrated);state['phase']='applying';self.tx.save(state)
        (self.target/'a.py').write_text('new');(self.target/'same.py').write_text('external')
        with self.assertRaises(RuntimeError):self.tx.rollback()
        self.assertEqual((self.target/'a.py').read_text(),'new')
    def test_post_health_source_drift_not_committed(self):
        self.tx.prepare(self.migrated)
        def check(): (self.target/'same.py').write_text('external');return True
        with self.assertRaises(RuntimeError):self.tx.commit(check)
        self.assertEqual(self.tx.load()['phase'],'applying')


if __name__=='__main__':unittest.main()
