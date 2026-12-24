import tempfile
import unittest
from pathlib import Path
from production_transaction_m08 import Journal

class ProductionJournalTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.j=Journal(Path(t.name)); self.sha='a'*40
    def begin(self): return self.j.begin(self.sha,'deploy','b'*64,{'worker':'c'*64},'sha256:'+'e'*64)
    def test_reopen_interrupted(self):
        self.begin(); self.j.advance(self.sha,'workers_stop_intent')
        j=Journal(self.j.root); self.assertEqual(j.read()['workers'],{'worker':'c'*64}); self.assertEqual(j.read()['image'],'sha256:'+'e'*64)
        with self.assertRaises(ValueError): j.begin('d'*40,'bootstrap','',{},'sha256:'+'e'*64)
        j.advance(self.sha,'pre_switch_restored'); self.assertEqual(j.read()['phase'],'pre_switch_restored')
    def test_switch_fences_rollback(self):
        self.begin(); self.j.advance(self.sha,'workers_stop_intent'); self.j.advance(self.sha,'switch_intent')
        with self.assertRaises(ValueError): self.j.advance(self.sha,'pre_switch_restored')
        self.j.advance(self.sha,'web_healthy'); self.j.advance(self.sha,'completed'); self.j.advance(self.sha,'completed')
    def test_wrong_commit_and_skipped_phase(self):
        self.begin()
        for commit,phase in [('d'*40,'switch_intent'),(self.sha,'completed')]:
            with self.assertRaises(ValueError): self.j.advance(commit,phase)
    def test_bootstrap_rejects_old_worker(self):
        with self.assertRaises(ValueError): self.j.begin(self.sha,'bootstrap','',{'worker':'c'*64},'sha256:'+'e'*64)
    def test_archive_terminal(self):
        self.begin(); self.j.advance(self.sha,'pre_switch_restored'); self.j.begin('d'*40,'bootstrap','',{},'sha256:'+'e'*64)
        self.assertEqual(len(list(self.j.root.glob(self.sha+'-*.json'))),1)

    def test_forward_runtime_requires_exact_database_and_config(self):
        self.begin(); self.j.bind_runtime(self.sha,'f'*64,'1'*64)
        with self.assertRaises(ValueError): self.j.bind_runtime(self.sha,'0'*64,'1'*64)
        self.j.advance(self.sha,'switch_intent')
        self.assertEqual(self.j.forward_runtime(self.sha,'f'*64,'1'*64),'sha256:'+'e'*64)
        for db,config in [('0'*64,'1'*64),('f'*64,'2'*64)]:
            with self.assertRaises(ValueError): self.j.forward_runtime(self.sha,db,config)
        with self.assertRaises(ValueError): self.j.advance(self.sha,'pre_switch_restored')
    def test_old_unbound_journal_cannot_restart_candidate(self):
        self.begin(); self.j.advance(self.sha,'switch_intent')
        with self.assertRaises(ValueError): self.j.forward_runtime(self.sha,'f'*64,'1'*64)

    def test_bootstrap_abort_preserves_and_refuses_switch(self):
        self.j.begin(self.sha,'bootstrap','',{},'sha256:'+'e'*64)
        with self.assertRaises(ValueError):self.j.abort_bootstrap(self.sha,no_service_containers=False)
        self.assertEqual(self.j.abort_bootstrap(self.sha,no_service_containers=True)['phase'],'bootstrap_aborted_preserved')
        with self.assertRaises(ValueError):self.j.advance(self.sha,'switch_intent')
    def test_bootstrap_abort_rejects_after_switch(self):
        self.j.begin(self.sha,'bootstrap','',{},'sha256:'+'e'*64);self.j.advance(self.sha,'switch_intent')
        with self.assertRaises(ValueError):self.j.abort_bootstrap(self.sha,no_service_containers=True)
