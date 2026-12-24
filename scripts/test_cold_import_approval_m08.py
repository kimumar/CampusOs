import unittest
from datetime import datetime,timezone,timedelta
from cold_import_approval_m08 import validate

class ColdImportApprovalTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,7,tzinfo=timezone.utc)
        self.row={'schema':1,'commit':'a'*40,'snapshot_sha256':'b'*64,'source_fenced':True,'source_backup_verified':True,'owner_authorized':True,'authorized_at':'2026-12-06T23:00:00Z','expires_at':'2026-12-07T01:00:00Z'}
    def test_exact_identity(self):
        self.assertTrue(validate(self.row,'a'*40,'b'*64,self.now))
        for commit,digest in [('c'*40,'b'*64),('a'*40,'c'*64)]:
            with self.assertRaises(ValueError):validate(self.row,commit,digest,self.now)
    def test_fence_required_and_expiry(self):
        for flag in ('source_fenced','source_backup_verified','owner_authorized'):
            with self.assertRaises(ValueError):validate(dict(self.row,**{flag:False}),'a'*40,'b'*64,self.now)
        with self.assertRaises(ValueError):validate(self.row,'a'*40,'b'*64,self.now+timedelta(hours=2))

    def test_frozen_source_rejects_drift_and_sidecar(self):
        from postgres_import_frozen_m08 import frozen_source
        from m01_install_transaction import sha
        import sqlite3,tempfile
        from pathlib import Path
        from contextlib import closing
        with tempfile.TemporaryDirectory() as t:
            db=Path(t)/'snapshot.sqlite3'
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE fixture (id integer primary key)');conn.commit()
            digest=sha(db)
            self.assertEqual(frozen_source(db,digest),db)
            with self.assertRaises(ValueError):frozen_source(db,'0'*64)
            Path(str(db)+'-wal').touch()
            with self.assertRaises(ValueError):frozen_source(db,digest)
