import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from autolan_m08 import select_ip, planned_profile, plan, check, apply, digest, json_bytes
from production_transaction_m08 import durable_replace

class AutoLANTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve();self.run=self.root/'private';self.run.mkdir()
        self.old='192.168.1.2';self.new='192.168.9.8'
        self.obj={'root':'project','db':'db','env':{'CW_PHONE_FACING_LAN_IP':self.old,'DJANGO_ALLOWED_HOSTS':'localhost,127.0.0.1,'+self.old,'DJANGO_DEBUG':'1','CW_TRUST_REQUIRED':'true','PRIVATE_TEST_VALUE':'fixture'},'key_id':'key'}
        self.profile=self.root/'profile.json';self.original=json_bytes(self.obj);self.profile.write_bytes(self.original)
    def make(self):
        row=plan(self.profile,self.run,self.old,self.new,digest(self.original));return row,digest((self.run/'lan-plan.json').read_bytes())
    def test_stale_ip(self):
        self.assertEqual(select_ip([{'ip':self.new,'metric':25},{'ip':'10.1.1.3','metric':50}],self.old),self.new)
    def test_ambiguous_or_public(self):
        for rows in ([{'ip':'8.8.8.8','metric':1}],[{'ip':self.new,'metric':1},{'ip':'10.1.1.3','metric':1}]):
            with self.assertRaises(ValueError):select_ip(rows,self.old)
    def test_profile_fields(self):
        after=planned_profile(self.obj,self.old,self.new);self.assertIn(self.new,after['env']['DJANGO_ALLOWED_HOSTS']);self.assertNotIn(self.old,after['env']['DJANGO_ALLOWED_HOSTS'])
        after['env']['CW_PHONE_FACING_LAN_IP']=self.old;after['env']['DJANGO_ALLOWED_HOSTS']=self.obj['env']['DJANGO_ALLOWED_HOSTS'];self.assertEqual(after,self.obj)
    def test_production_refused(self):
        self.obj['env']['CAMPUS_WALK_PRODUCTION_SECURITY']='1'
        with self.assertRaises(ValueError):planned_profile(self.obj,self.old,self.new)
    def test_apply_idempotent(self):
        row,expected=self.make();self.assertEqual(self.profile.read_bytes(),self.original)
        check(self.profile,self.run,expected,self.new,require_original=True)
        apply(self.profile,self.run,expected,self.new);self.assertEqual(digest(self.profile.read_bytes()),row['candidate_sha256'])
        apply(self.profile,self.run,expected,self.new);self.assertEqual((self.run/'lan-original.private.json').read_bytes(),self.original)
    def test_drift(self):
        row,expected=self.make();self.profile.write_bytes(b'changed')
        with self.assertRaises(ValueError):apply(self.profile,self.run,expected,self.new)
        self.assertEqual(self.profile.read_bytes(),b'changed')
    def test_same_ip(self):
        row=plan(self.profile,self.run,self.old,self.old,digest(self.original));self.assertEqual(row['original_sha256'],row['candidate_sha256'])
    def test_windows_no_directory_open(self):
        with patch('production_transaction_m08.windows_replace') as move,patch('production_transaction_m08.os.open',side_effect=PermissionError('Windows directory')) as opened:
            durable_replace('temporary','journal',platform='nt');move.assert_called_once_with('temporary','journal');opened.assert_not_called()
    def test_windows_failure_propagates(self):
        with patch('production_transaction_m08.windows_replace',side_effect=PermissionError('failure')):
            with self.assertRaises(PermissionError):durable_replace('temporary','journal',platform='nt')
    def test_coordinator_contract(self):
        base=Path(__file__).parent;s=(base/'Install-CampusWalk-M08-Unified.ps1').read_text()
        self.assertLess(s.index('Select-CWCurrentLAN'),s.index('-ValidationReceiptPath $receiptPath'));self.assertLess(s.index('Assert-CWLANPlan'),s.index('-Action Pause'))
        self.assertLess(s.index('Set-CWCutoverPhase candidate_restart_intent'),s.index('Set-CWCommittedLAN'));self.assertLess(s.index('Set-CWCommittedLAN'),s.index('Confirm-CWCandidateDatabase'))
        self.assertIn('Get-NetAdapter -Physical',(base/'AutoLAN-M08.ps1').read_text())
