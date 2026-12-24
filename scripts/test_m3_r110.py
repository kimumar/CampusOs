"""Portable fence contract/behavior tests; real ORM and concurrency separately staged."""
import sys
import types
import unittest
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from cwic.worker_write_fence_r110 import CHECKS, CHECKING, execute_fenced, statement_kind, writer_scope
from campus_gigs.parallel046 import batches, fetch_group

ROOT=Path(__file__).resolve().parents[1]

class SQLiteAdapter:
    def __init__(self):
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.db.executescript('CREATE TABLE fence(epoch INT); INSERT INTO fence VALUES(1); CREATE TABLE work(value TEXT);')
        self.alias='default';self.in_atomic_block=False;self.wrappers=[];self.rollback_only=False
    def get_autocommit(self):return not self.in_atomic_block
    @contextmanager
    def atomic(self,using):
        assert using==self.alias
        self.db.execute('BEGIN');self.in_atomic_block=True;self.rollback_only=False
        try:yield
        except BaseException:self.db.rollback();raise
        else:
            if self.rollback_only:self.db.rollback()
            else:self.db.commit()
        finally:self.in_atomic_block=False;self.rollback_only=False
    def set_rollback(self,value,using):
        assert using==self.alias and self.in_atomic_block
        self.rollback_only=value
    @contextmanager
    def execute_wrapper(self,wrapper):
        self.wrappers.append(wrapper)
        try:yield
        finally:self.wrappers.remove(wrapper)
    def execute(self,sql,params=(),many=False):
        def raw(s,p,m,c):return (self.db.executemany if m else self.db.execute)(s,p)
        fn=raw
        for wrapper in reversed(self.wrappers):
            prior=fn
            def fn(s,p,m,c,wrapper=wrapper,prior=prior):return wrapper(prior,s,p,m,c)
        return fn(sql,params,many,{'connection':self})
    def close(self):self.db.close()

class WorkerFencePortable(unittest.TestCase):
    def setUp(self):
        self.conn=SQLiteAdapter();self.addCleanup(self.conn.close)
        django=types.ModuleType('django');db=types.ModuleType('django.db')
        db.transaction=types.SimpleNamespace(atomic=self.conn.atomic,set_rollback=self.conn.set_rollback)
        db.connections={'default':self.conn};django.db=db
        modules=patch.dict(sys.modules,{'django':django,'django.db':db});modules.start();self.addCleanup(modules.stop)
    def check(self):
        self.assertTrue(self.conn.in_atomic_block)
        if self.conn.execute('UPDATE fence SET epoch=epoch WHERE epoch=1').rowcount!=1:raise RuntimeError('stale')
    def test_autocommit_mutation_fenced_and_persisted(self):
        with writer_scope(self.check):self.conn.execute('INSERT INTO work VALUES(?)',('ok',))
        self.assertEqual(self.conn.db.execute('SELECT value FROM work').fetchall(),[('ok',)])
        self.assertEqual(CHECKS.get(),());self.assertFalse(CHECKING.get());self.assertEqual(self.conn.wrappers,[])
    def test_stale_epoch_rejects_ordinary_bulk_write(self):
        self.conn.db.execute('UPDATE fence SET epoch=2')
        with writer_scope(self.check):
            with self.assertRaisesRegex(RuntimeError,'stale'):
                self.conn.execute('INSERT INTO work VALUES(?)',[('a',),('b',)],many=True)
        self.assertEqual(self.conn.db.execute('SELECT COUNT(*) FROM work').fetchone()[0],0)
        self.assertFalse(self.conn.in_atomic_block)
    def test_nested_scopes_are_both_required(self):
        def deny():raise RuntimeError('task lost')
        with writer_scope(self.check):
            with writer_scope(deny):
                self.assertEqual(len(self.conn.wrappers),1)
                with self.assertRaisesRegex(RuntimeError,'task lost'):self.conn.execute('INSERT INTO work VALUES(?)',('bad',))
            self.conn.execute('INSERT INTO work VALUES(?)',('good',))
        self.assertEqual(self.conn.db.execute('SELECT value FROM work').fetchall(),[('good',)])
    def test_fence_failure_rolls_back_enclosing_atomic_work(self):
        with writer_scope(self.check):
            with self.assertRaisesRegex(RuntimeError,'stale'):
                with self.conn.atomic('default'):
                    self.conn.execute('INSERT INTO work VALUES(?)',('before',))
                    self.conn.execute('UPDATE fence SET epoch=2')
                    self.conn.execute('INSERT INTO work VALUES(?)',('after',))
        self.assertEqual(self.conn.db.execute('SELECT COUNT(*) FROM work').fetchone()[0],0)
        self.assertEqual(self.conn.db.execute('SELECT epoch FROM fence').fetchone()[0],1)
    def test_caught_fence_failure_marks_transaction_rollback_only(self):
        with writer_scope(self.check):
            with self.conn.atomic('default'):
                self.conn.execute('INSERT INTO work VALUES(?)',('before',))
                self.conn.execute('UPDATE fence SET epoch=2')
                with self.assertRaisesRegex(RuntimeError,'stale'):
                    self.conn.execute('INSERT INTO work VALUES(?)',('after',))
        self.assertEqual(self.conn.db.execute('SELECT COUNT(*) FROM work').fetchone()[0],0)
    def test_read_does_not_trigger_write_and_unsupported_sql_fails(self):
        with writer_scope(lambda: self.fail('read must not invoke a write fence')):
            self.assertEqual(self.conn.execute('SELECT epoch FROM fence').fetchone()[0],1)
            with self.assertRaisesRegex(RuntimeError,'Unsupported SQL'):self.conn.execute('DROP TABLE work')
    def test_wrapper_restores_context_after_exception(self):
        with self.assertRaises(ValueError):
            with writer_scope(self.check):raise ValueError('stop')
        self.assertEqual(CHECKS.get(),());self.assertFalse(CHECKING.get());self.assertEqual(self.conn.wrappers,[])
    def test_write_sql_forms(self):
        for sql in (' update t set a=1','INSERT INTO t VALUES(1)','DELETE FROM t','WITH c AS (SELECT 1) DELETE FROM t'):
            self.assertEqual(statement_kind(sql),'write')
        self.assertEqual(statement_kind('TRUNCATE t'),'unknown')
    def test_alternate_connection_is_rejected(self):
        self.conn.alias='other'
        with writer_scope(self.check):
            with self.assertRaisesRegex(RuntimeError,'default database'):self.conn.execute('INSERT INTO work VALUES(?)',('x',))
    def test_worker_wave_cannot_exceed_capacity(self):
        for width in (0,5,True):
            with self.assertRaises(ValueError):list(batches([1],str,width))
            with self.assertRaises(ValueError):fetch_group([1],lambda x:x,width)
        with self.assertRaises(ValueError):fetch_group(list(range(5)),lambda x:x)
        self.assertEqual(fetch_group([1,2],lambda x:x*2),[(2,None),(4,None)])
    def test_worker_family_entry_points(self):
        def read(p):return (ROOT/p).read_text()
        for path in ('backend/cwic/worker_lock_m07.py','backend/campus_gigs/legacy_fence_r98.py'):
            s=read(path);self.assertIn('writer_scope(',s);self.assertIn('capture_host_epoch()',s);self.assertIn('check_host_epoch(',s)
        self.assertIn('writer_scope(assert_task_write)',read('backend/cwic/task_control_m07.py'))
        self.assertIn('with worker_lock() as held:',read('backend/cwic/career_search_m04.py'))
        self.assertIn("assert_generation('gigs',generation,write=True)",read('backend/campus_gigs/heartbeat055k.py'))
        self.assertIn('def request_stop(',read('backend/accounts/worker_owner056y.py'))

if __name__=='__main__':unittest.main()
