from django.test import SimpleTestCase, TransactionTestCase
from django.db import connection, connections, DatabaseError
from .semantics047 import assess
from .engine036 import screen
from .models import JobSource
from .automation035 import board_config

class FinalQualification048(SimpleTestCase):
    def test_extended_semantics_reaches_publication_gate(self):
        cfg=board_config(JobSource(name='048',base_url='https://jobs.lever.co/example',access_method='lever'))
        row={'source_id':'a','title':'Support Specialist','employer':'Example','location':'Remote - Nigeria','workplace_type':'remote','application_url':'https://jobs.lever.co/example/a','_screening_description':'không yêu cầu kinh nghiệm'}
        self.assertEqual(screen(row,cfg,True)[0],'publish')
        self.assertNotEqual(screen(dict(row,_screening_description='không yêu cầu kinh nghiệm. 3 năm kinh nghiệm bắt buộc'),cfg,True)[0],'publish')
        self.assertNotEqual(screen(dict(row,location='Remote',_screening_description='không yêu cầu kinh nghiệm. không lương'),cfg,True)[0],'publish')
    def test_new_foreign_negative(self):
        self.assertTrue(assess({},'sökande från alla länder välkomna. måste vara bosatt i Sverige')['restricted'])

class PostgreSQLReadOnly048(TransactionTestCase):
    def test_session_read_only(self):
        if connection.vendor!='postgresql':self.skipTest('Requires disposable PostgreSQL CI database')
        cfg=connection.settings_dict.copy();cfg['OPTIONS']={**cfg.get('OPTIONS',{}),'options':'-c default_transaction_read_only=on'};cfg['CONN_MAX_AGE']=0
        child=type(connections['default'])(cfg,alias='default')
        try:
            with child.cursor() as cur:
                cur.execute('SHOW transaction_read_only');self.assertEqual(cur.fetchone()[0],'on')
                with self.assertRaises(DatabaseError):cur.execute('CREATE TABLE cw048_readonly_probe (id integer)')
        finally:child.close()
