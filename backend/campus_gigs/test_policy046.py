from django.test import SimpleTestCase
from .models import JobSource
from .automation035 import board_config
from .engine036 import screen
class Experience046(SimpleTestCase):
    def setUp(self):
        self.cfg=board_config(JobSource(name='Example',base_url='https://jobs.lever.co/example',access_method='lever'))
        self.row={'source_id':'1','title':'Junior Assistant','employer':'Example','application_url':'https://jobs.lever.co/example/1','location':'Remote - Nigeria','workplace_type':'remote','_screening_description':'Unpaid role. No prior experience required. Applicants from Nigeria are welcome.'}
    def test_remote(self):
        d,r,m,s=screen(self.row,self.cfg,True);self.assertEqual((d,m['pay'],m['paid_confirmed'],s),('publish','Unpaid',False,'confirmed'))
    def test_hybrid(self):
        self.row.update(location='Lagos, Nigeria',workplace_type='hybrid');self.assertNotEqual(screen(self.row,self.cfg,True)[0],'publish')
    def test_fee(self):
        self.row['_screening_description']+=' Application fee required.';self.assertEqual(screen(self.row,self.cfg,True)[0],'reject')
    def test_expired(self):
        self.row['deadline']='2000-01-01';self.assertEqual(screen(self.row,self.cfg,True)[0],'reject')
    def test_unknown_country(self):
        self.row.update(location='Remote',_screening_description='Unpaid role. No experience required.');self.assertNotEqual(screen(self.row,self.cfg,True)[0],'publish')
