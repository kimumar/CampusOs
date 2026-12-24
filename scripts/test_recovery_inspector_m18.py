from unittest.mock import patch
import os
import json
import tempfile
import unittest
from pathlib import Path
from recovery_inspector_m18 import inspect
from m01_install_transaction import sha

class RecoveryInspectorM18Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        env=patch.dict(os.environ,{'LOCALAPPDATA':str(root)});env.start();self.addCleanup(env.stop)
        self.run=root/('CampusWalk-M08-Cutover-'+'a'*32);(self.run/'backup').mkdir(parents=True)
        self.archive=root/'candidate.zip';self.archive.write_bytes(b'candidate archive');self.digest=sha(self.archive)
        self.target=root/'target';self.target.mkdir()
        self.apk=root/'app-debug.apk';self.apk.write_bytes(b'APK bytes')
        (self.run/'validation.json').write_text(json.dumps({'archive_sha256':self.digest,'target':str(self.target),'apk':str(self.apk),'apk_sha256':sha(self.apk)}))
        self.state=self.run/'workers.json';self.state.write_text('{"tasks":[]}')
        self.lock=self.run/'original-maintenance.json';self.lock.write_text('{"reason":"installation"}')
        self.journal=self.run/'backup'/'transaction.json'
        self.journal.write_text(json.dumps({'phase':'candidate_restart_intent','target':str(self.target),'guard_fingerprints':{'worker_state':sha(self.state),'maintenance_lock':sha(self.lock)}}))
    def test_forward_recovery_only_and_no_automatic_rollback(self):
        result=inspect(self.run,self.archive,self.digest,self.target)
        self.assertEqual(result['disposition'],'forward_recovery_only')
        self.assertFalse(result['automatic_rollback'])
        self.assertFalse(result['automatic_restart'])
    def test_wrong_archive_fingerprint_refused(self):
        with self.assertRaises(ValueError):inspect(self.run,self.archive,'0'*64,self.target)
    def test_worker_state_tamper_refused(self):
        self.state.write_text('{"tasks":["changed"]}')
        with self.assertRaises(ValueError):inspect(self.run,self.archive,self.digest,self.target)
    def test_unknown_phase_refused(self):
        self.journal.write_text(json.dumps({'phase':'guess-and-restart','target':str(self.target),'guard_fingerprints':{'worker_state':sha(self.state),'maintenance_lock':sha(self.lock)}}))
        with self.assertRaises(ValueError):inspect(self.run,self.archive,self.digest,self.target)

if __name__=='__main__':unittest.main()
