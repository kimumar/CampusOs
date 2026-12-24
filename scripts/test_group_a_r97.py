import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from contextlib import ExitStack
from accounts.infra_reservation_rules_r97 import validate_reservation,projected_admission,validate_settlement
from accounts.infra_budget_rules_r96 import budget
from cwic.source_admission_r97 import file_admission,host_lane,global_lanes,SourceBusy,GLOBAL_SLOTS

class ReservationRules(unittest.TestCase):
    def test_input_boundaries(self):
        self.assertEqual(validate_reservation('existing:01',1,'hosting'),('existing:01',1,'hosting'))
        for amount in (0,-1,True,500001,1.1):
            with self.assertRaises(ValueError):validate_reservation('id',amount,'hosting')
        with self.assertRaises(ValueError):validate_reservation('id with space',1,'hosting')
    def test_forecast_and_exposure_cap(self):
        self.assertTrue(projected_admission(budget(100000,0,0,499999,0),1))
        self.assertFalse(projected_admission(budget(100000,0,0,499999,0),2))
        self.assertFalse(projected_admission({'admission_allowed':False},1))
        self.assertFalse(projected_admission(budget(500000,0,0,0,0),1))
    def test_actual_overage_must_be_recordable(self):
        self.assertEqual(validate_settlement(500001),500001)
        self.assertEqual(validate_settlement(0),0)
        for value in (True,-1,1.1):
            with self.assertRaises(ValueError):validate_settlement(value)

class SourceCapacity(unittest.TestCase):
    def test_host_canonical_and_bounded(self):
        self.assertEqual(host_lane('EXAMPLE.COM.'),host_lane('example.com'))
        self.assertEqual(len(set(global_lanes('example.com'))),GLOBAL_SLOTS)
    def test_same_host_excluded_and_release(self):
        with TemporaryDirectory() as d:
            identity=str(Path(d)/'database')
            with file_admission(identity,'example.com'):
                with self.assertRaises(SourceBusy):
                    with file_admission(identity,'EXAMPLE.COM.'):pass
            with file_admission(identity,'example.com'):pass
    def test_global_capacity_and_recovery(self):
        hosts=[];lanes=set()
        for i in range(100):
            host=f'host{i}.test';lane=host_lane(host)
            if lane not in lanes:hosts.append(host);lanes.add(lane)
            if len(hosts)==5:break
        with TemporaryDirectory() as d:
            identity=str(Path(d)/'database')
            with ExitStack() as stack:
                for host in hosts[:4]:stack.enter_context(file_admission(identity,host))
                with self.assertRaises(SourceBusy):
                    with file_admission(identity,hosts[4]):pass
            with file_admission(identity,hosts[4]):pass
    def test_exception_releases(self):
        with TemporaryDirectory() as d:
            identity=str(Path(d)/'db')
            with self.assertRaises(RuntimeError):
                with file_admission(identity,'example.com'):raise RuntimeError('interruption')
            with file_admission(identity,'example.com'):pass

class BoundedBody(unittest.TestCase):
    def test_read_cap_and_guard(self):
        from io import BytesIO
        from cwic.bounded_read_r97 import bounded_read
        checks=[]
        self.assertEqual(bounded_read(BytesIO(b'abc'),3,lambda:checks.append(1)),b'abc')
        self.assertGreaterEqual(len(checks),2)
        with self.assertRaises(ValueError):bounded_read(BytesIO(b'abcd'),3,lambda:None)
    def test_guard_loss_prevents_delivery(self):
        from io import BytesIO
        from cwic.bounded_read_r97 import bounded_read
        count=0
        def check():
            nonlocal count
            count+=1
            if count>1:raise SourceBusy('lost')
        with self.assertRaises(SourceBusy):bounded_read(BytesIO(b'abc'),3,check)
    def test_deadline_not_reset_by_partial_reads(self):
        from io import BytesIO
        from cwic.bounded_read_r97 import bounded_read
        ticks=iter([0,0,0,30])
        with self.assertRaises(TimeoutError):bounded_read(BytesIO(b'a'),10,lambda:None,clock=lambda:next(ticks))

class LegacyRecovery(unittest.TestCase):
    def test_authoritative_tombstone_and_no_payload_leak(self):
        from datetime import datetime,timezone
        from accounts.recovery_rules056 import legacy_record,legacy_write_allowed
        now=datetime.now(timezone.utc)
        for db_deleted,payload in ((True,{'text':'private','is_deleted':False}),(False,{'text':'private','deleted':True})):
            row=legacy_record('lesson_note','n',payload,db_deleted,now)
            self.assertTrue(row['deleted']);self.assertNotIn('text',row['payload'])
            self.assertFalse(legacy_write_allowed(db_deleted,payload,False))
            self.assertTrue(legacy_write_allowed(db_deleted,payload,True))
        self.assertTrue(legacy_write_allowed(False,{},False))
        self.assertEqual(legacy_record('recall_session','a',{},True,now)['payload']['session_id'],'a')
    def test_live_payload_unchanged(self):
        from datetime import datetime,timezone
        from accounts.recovery_rules056 import legacy_record
        payload={'id':'n','text':'note'}
        row=legacy_record('lesson_note','n',payload,False,datetime.now(timezone.utc))
        self.assertFalse(row['deleted']);self.assertEqual(row['payload'],payload)
