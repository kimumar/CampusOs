import copy
import hashlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from . import release_gate056 as gate


class ReleaseGateRules(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.now=datetime(2026,12,4,12,tzinfo=timezone.utc)
        self.data={name:('synthetic '+name).encode() for name in gate.GATES}
        self.record={'schema':1,'commit':self.commit,'mode':'production','owner_authorized':True,
                     'authorized_at':'2026-12-04T11:00:00Z','expires_at':'2026-12-05T11:00:00Z',
                     'gates':{name:{'status':'passed','commit':self.commit,'checked_at':'2026-12-04T10:00:00Z',
                                    'sha256':hashlib.sha256(content).hexdigest()} for name,content in self.data.items()}}

    def blockers(self,record=None,commit=None,now=None):
        def read(name):
            if name not in self.data:raise FileNotFoundError(name)
            return self.data[name]
        return gate.inspect_evidence(commit or self.commit,record if record is not None else self.record,read,now or self.now)

    def test_complete_attested_fixture(self):
        self.assertEqual(self.blockers(),[])

    def test_wrong_commit_and_bad_identity(self):
        self.assertTrue(self.blockers(commit='b'*40))
        self.assertEqual(self.blockers(commit='main'),['Invalid commit identity'])

    def test_owner_consent_strict(self):
        for value in (False,1,'true',None):
            with self.subTest(value=value):
                r=dict(self.record,owner_authorized=value)
                self.assertIn('Explicit production authorization missing',self.blockers(r))
        self.assertTrue(self.blockers(dict(self.record,mode='staging')))

    def test_expired_future_and_excessively_long_approval(self):
        self.assertTrue(self.blockers(now=self.now+timedelta(days=2)))
        self.assertTrue(self.blockers(now=self.now-timedelta(hours=2)))
        self.assertTrue(self.blockers(dict(self.record,expires_at='2027-01-01T00:00:00Z')))

    def test_failed_or_skipped_gate(self):
        for status in ('failed','skipped','pending'):
            r=copy.deepcopy(self.record);r['gates']['android_device']['status']=status
            self.assertTrue(any('android_device' in x for x in self.blockers(r)))

    def test_missing_gate_and_missing_report(self):
        r=copy.deepcopy(self.record);del r['gates']['restore']
        self.assertTrue(self.blockers(r))
        del self.data['finance'];self.assertTrue(any('finance' in x for x in self.blockers()))

    def test_changed_report_and_stale_test(self):
        self.data['architecture']=b'changed evidence';self.assertTrue(any('architecture' in x for x in self.blockers()))
        r=copy.deepcopy(self.record);r['gates']['flutter']['checked_at']='2026-10-01T00:00:00Z'
        self.assertTrue(any('flutter' in x for x in self.blockers(r)))

    def test_bad_report_timestamp_and_wrong_commit(self):
        r=copy.deepcopy(self.record);r['gates']['flutter']['checked_at']='2026-12-04T12:00:00Z'
        r['gates']['finance']['commit']='b'*40
        self.assertTrue(any('flutter' in x for x in self.blockers(r)))
        self.assertTrue(any('finance' in x for x in self.blockers(r)))

    def test_missing_trusted_host_directory(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(gate,'APPROVAL_DIR',Path(tmp)/'absent'):
            self.assertTrue(gate.production_blockers(self.commit,self.now))

    def test_refuse_symlink_and_world_writable_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); target=p/'file';target.write_bytes(b'evidence');target.chmod(0o666)
            with self.assertRaises(ValueError):gate.trusted_read(target,100)
            if gate.supports_host_trust():
                link=p/'link';link.symlink_to(target)
                with self.assertRaises(OSError):gate.trusted_read(link,100)
            else:
                self.assertTrue(gate.production_blockers(self.commit,self.now))

    def test_unsupported_host_cannot_authorize_production(self):
        with patch.object(gate,'supports_host_trust',return_value=False):
            with self.assertRaises(ValueError):gate.trusted_read(Path('unused'),100)
            self.assertTrue(gate.production_blockers(self.commit,self.now))

    def test_observation_without_config_never_claims_pass(self):
        with patch.dict('os.environ',{'CW_RELEASE_CANDIDATE_SHA':''}):
            self.assertEqual(gate.observed_status(self.now)['state'],'unobserved')

    def test_observation_is_read_only_and_reports_blockers(self):
        with patch.dict('os.environ',{'CW_RELEASE_CANDIDATE_SHA':self.commit}),patch.object(gate,'production_blockers',return_value=['finance: missing evidence']):
            result=gate.observed_status(self.now)
            self.assertEqual(result['state'],'blocked_or_unavailable')
            self.assertEqual(result['blockers'],['finance: missing evidence'])
            self.assertNotIn('production_authorized',result)
