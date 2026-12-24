from django.test import TestCase
from django.utils import timezone
from unittest.mock import patch
from campus_gigs.models import MaintenanceRun
from .models import OperationRun
from .task_control_m07 import CONTROL
from .operations_intelligence056 import task_health
from .worker_receipts_r111 import start_receipt,mark_started,mark_returned

class M4M6NativeR115(TestCase):
    def test_batched_health_preserves_latest_control_and_missing_rows(self):
        now=timezone.now()
        OperationRun.objects.create(task='observed',next_due=now)
        for handler,action in [('observed','pause'),('observed','resume'),('missing','pause')]:
            MaintenanceRun.objects.create(task=CONTROL,details={'handler':handler,'action':action},started_at=now)
        with patch('cwic.autopilot052.tasks',return_value={'observed':(60,None),'missing':(60,None)}):
            with self.assertNumQueries(2):rows={r['task']:r for r in task_health(now)}
        self.assertNotEqual(rows['observed']['state'],'paused')
        self.assertEqual(rows['missing']['state'],'paused')
    def test_receipt_cannot_return_before_start_or_twice(self):
        now=timezone.now()
        row=OperationRun.objects.create(task='operational_event_aggregation',next_due=now,lease_id='test')
        receipt=start_receipt(row,now)
        outcome={'interval':60,'summary':{'done':1}}
        with self.assertRaises(RuntimeError):mark_returned(receipt.pk,outcome)
        mark_started(receipt.pk);mark_returned(receipt.pk,outcome)
        with self.assertRaises(RuntimeError):mark_returned(receipt.pk,outcome)
        receipt.refresh_from_db();self.assertEqual(receipt.details['result_outcome'],'success')
