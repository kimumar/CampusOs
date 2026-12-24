import tempfile,unittest,os
from pathlib import Path
from legacy_reconciliation_m08 import LegacyReconciliation
from m01_install_transaction import sha

class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.target=self.root/'target';self.target.mkdir();self.vault=self.root/'vault'
        (self.target/'old.py').write_text('baseline');(self.target/'extra.txt').write_text('legacy')
        self.base={'old.py':sha(self.target/'old.py')};self.candidate=dict(self.base)
        self.approved={'extra.txt':sha(self.target/'extra.txt')}
        self.policy=({'historical_addition_hashes':{},'reviewed_legacy_paths':{'extra.txt':[]}},self.candidate)
        self.active=True
        self.tx=LegacyReconciliation(self.target,self.vault,self.base,self.candidate,self.policy,self.approved,lambda:self.active)
    def test_apply_and_rollback(self):
        self.tx.prepare();self.tx.apply();self.assertFalse((self.target/'extra.txt').exists())
        self.assertEqual(sha(self.vault/'originals/extra.txt'),self.approved['extra.txt'])
        self.tx.rollback();self.assertEqual(sha(self.target/'extra.txt'),self.approved['extra.txt'])
        self.assertEqual(self.tx.load(),'restored')
    def test_interrupted_after_link(self):
        self.tx.prepare();self.tx.save('moving');(self.vault/'originals').mkdir()
        os.link(self.target/'extra.txt',self.vault/'originals/extra.txt')
        self.tx.apply();self.assertFalse((self.target/'extra.txt').exists());self.tx.rollback()
        self.assertEqual(self.tx.load(),'restored')
    def test_changed_bytes_refused(self):
        self.tx.prepare();(self.target/'extra.txt').write_text('changed')
        with self.assertRaises(RuntimeError):self.tx.apply()
        self.assertEqual((self.target/'extra.txt').read_text(),'changed')
    def test_unknown_path_refused(self):
        (self.target/'unknown.py').write_text('x')
        with self.assertRaises(RuntimeError):self.tx.prepare()
    def test_guard_loss(self):
        self.tx.prepare();self.active=False
        with self.assertRaises(RuntimeError):self.tx.apply()
        self.assertTrue((self.target/'extra.txt').exists())
    def test_no_overwrite_during_rollback(self):
        self.tx.prepare();self.tx.apply();(self.target/'extra.txt').write_text('new candidate')
        with self.assertRaises(RuntimeError):self.tx.rollback()
        self.assertEqual((self.target/'extra.txt').read_text(),'new candidate')
        self.assertTrue((self.vault/'originals/extra.txt').exists())
