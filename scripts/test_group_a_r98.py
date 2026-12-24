import unittest
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from accounts.academic_sync_rules_r98 import metadata,validate_batch,decision,payload_digest
from cwic.resource_limits_r98 import inventory,check_capacity,MIN_FREE

NOW=datetime(2026,12,9,tzinfo=timezone.utc)
COURSE={'id':'c1','code':'ME101','title':'Mechanics','units':3,'created_at':NOW.isoformat(),'updated_at':NOW.isoformat(),'is_deleted':False}

def change(**kw):
    return {'kind':'course','id':'c1','expected_revision':0,'expected_digest':None,'deleted':False,'payload':COURSE.copy(),**kw}

class Metadata(unittest.TestCase):
    def test_new_metadata_and_canonical_digest(self):
        row=validate_batch([change()],NOW)[0]
        self.assertEqual(row[5],COURSE)
        self.assertEqual(decision(0,False,None,0,None,False,row[5]),'write')
        self.assertEqual(payload_digest(COURSE),payload_digest(dict(reversed(list(COURSE.items())))))
    def test_stale_device_and_restored_revision(self):
        new={**COURSE,'title':'New'};d=payload_digest(COURSE)
        self.assertEqual(decision(5,False,COURSE,4,d,False,new),'conflict')
        self.assertEqual(decision(5,False,new,5,d,False,{**COURSE,'title':'Other'}),'conflict')
        self.assertEqual(decision(5,False,COURSE,5,d,False,new),'write')
    def test_idempotent_retry(self):
        self.assertEqual(decision(5,False,COURSE,0,None,False,COURSE),'accepted')
    def test_deletion_is_minimal_and_irreversible(self):
        tomb=metadata('course','c1',COURSE,True)
        self.assertEqual(set(tomb),{'id','updated_at','is_deleted'})
        self.assertEqual(decision(8,True,tomb,8,payload_digest(tomb),False,COURSE),'conflict')
    def test_no_notes_and_no_duplicate_records(self):
        for row in [change(kind='lesson_note'),change(payload={**COURSE,'note':'secret'}),change(expected_revision=2),change(payload={**COURSE,'title':'data:application/pdf;base64,AAA'})]:
            with self.assertRaises(ValueError):validate_batch([row],NOW)
        with self.assertRaises(ValueError):validate_batch([change(),change()],NOW)
    def test_lecture_interval(self):
        l={'id':'l','course_id':'c1','day':1,'start_minute':120,'end_minute':121,'created_at':NOW.isoformat(),'updated_at':NOW.isoformat()}
        metadata('lecture','l',l,False)
        with self.assertRaises(ValueError):metadata('lecture','l',{**l,'end_minute':120},False)

class Resource(unittest.TestCase):
    def test_limits(self):
        check_capacity(MIN_FREE+1,1,94.9)
        for free,required,mem in [(MIN_FREE,1,None),(MIN_FREE,0,95),(MIN_FREE,-1,None)]:
            with self.assertRaises(ValueError):check_capacity(free,required,mem)
    def test_bounded_inventory_no_deletion(self):
        with TemporaryDirectory() as d:
            for i in range(3):(Path(d)/str(i)).write_bytes(b'abc')
            self.assertEqual(inventory(d,2),{'files':2,'bytes':6,'truncated':True})
            self.assertEqual(len(list(Path(d).iterdir())),3)
