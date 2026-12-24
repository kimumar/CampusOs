"""Regression for R23 WinError 32 during temp cleanup. Retain references so
CPython reference counting cannot conceal missing explicit close calls."""
import sqlite3
import unittest
from unittest.mock import patch
import test_database_recovery_m18 as recovery
import test_sqlite_logical_identity_r18 as logical
from database_recovery_m18 import _connect_readonly

class SQLiteHandleLifetimeTests(unittest.TestCase):
    def test_all_affected_fixtures_explicitly_close_connections(self):
        original = sqlite3.connect
        for cls in (recovery.DatabaseRecoveryM18Tests, logical.LogicalIdentityTests):
            for name in unittest.defaultTestLoader.getTestCaseNames(cls):
                with self.subTest(test=cls.__name__+'.'+name):
                    opened=[]
                    def connect(*args, **kwargs):
                        db=original(*args, **kwargs)
                        opened.append(db)
                        return db
                    result=unittest.TestResult()
                    try:
                        with patch('sqlite3.connect', side_effect=connect):
                            cls(name).run(result)
                        self.assertTrue(result.wasSuccessful(), str(result.errors+result.failures))
                        self.assertTrue(opened)
                        for db in opened:
                            with self.assertRaises(sqlite3.ProgrammingError):
                                db.execute('SELECT 1')
                    finally:
                        for db in opened: db.close()

    def test_readonly_setup_failure_closes_connection(self):
        class Broken(sqlite3.Connection):
            def execute(self,*args,**kwargs):
                raise sqlite3.OperationalError('synthetic setup failure')
        db=sqlite3.connect(':memory:',factory=Broken)
        try:
            with patch('sqlite3.connect',return_value=db):
                with self.assertRaises(sqlite3.OperationalError):
                    _connect_readonly('fixture.sqlite3')
            with self.assertRaises(sqlite3.ProgrammingError):
                sqlite3.Connection.execute(db,'SELECT 1')
        finally:db.close()
