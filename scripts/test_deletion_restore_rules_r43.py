import hashlib,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.deletion_restore_rules_r43 import parse_ledger

A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
class RestoreRules(unittest.TestCase):
    def raw(self,**overrides):
        return json.dumps({'schema':2,'accounts':[A],'restricted_accounts':[B],'unmapped_historical_events':0}|overrides).encode()
    def test_exact_pinned_ledger(self):
        raw=self.raw();digest=hashlib.sha256(raw).hexdigest()
        self.assertEqual(parse_ledger(raw,digest),({A},{B},0,digest))
        with self.assertRaises(ValueError):parse_ledger(raw,'0'*64)
    def test_reject_duplicate_and_overlap(self):
        for raw in [self.raw(accounts=[A,A]),self.raw(accounts=[A,B]),self.raw(accounts=[A,A.replace('-','')]),b'{"schema":2,"schema":2,"accounts":[],"restricted_accounts":[],"unmapped_historical_events":0}']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse_ledger(raw)
    def test_reject_invalid_or_noncanonical_types(self):
        for raw in [self.raw(schema=True),self.raw(unmapped_historical_events=True),self.raw(unmapped_historical_events=-1),self.raw(accounts=[1]),self.raw(accounts=['no']),self.raw(extra='unreviewed'),b'[]',b'']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse_ledger(raw)
    def test_unknown_history_not_discarded(self):
        self.assertEqual(parse_ledger(self.raw(unmapped_historical_events=3))[2],3)
