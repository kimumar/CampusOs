"""Django runtime tests: synthetic only, no scheduled task or provider action."""
from contextlib import nullcontext
from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase
from .models import AutopilotCycle056
from accounts.worker_run056y import WorkerStop


class WorkerRuntimeM07(TestCase):
    def test_held_guard_does_not_overwrite_cycle(self):
        from .recovery056 import begin_cycle
        token=begin_cycle()
        with patch('cwic.management.commands.cwic_autopilot.cycle_lock',return_value=nullcontext(False)), patch('cwic.management.commands.cwic_autopilot.tick') as tick:
            out=StringIO();call_command('cwic_autopilot',stdout=out)
            self.assertIn('skipped_existing_worker',out.getvalue());tick.assert_not_called()
        self.assertEqual(AutopilotCycle056.objects.get(pk=1).token,token)

    def test_interrupted_cycle_is_not_completed(self):
        with patch('cwic.management.commands.cwic_autopilot.cycle_lock',return_value=nullcontext(True)), patch('cwic.management.commands.cwic_autopilot.tick',side_effect=WorkerStop('synthetic stop')):
            with self.assertRaises(WorkerStop):call_command('cwic_autopilot',stdout=StringIO())
        self.assertIsNone(AutopilotCycle056.objects.get(pk=1).finished_at)

    def test_completed_cycle_records_finish(self):
        with patch('cwic.management.commands.cwic_autopilot.cycle_lock',return_value=nullcontext(True)), patch('cwic.management.commands.cwic_autopilot.tick',return_value={}):
            call_command('cwic_autopilot',stdout=StringIO())
        self.assertIsNotNone(AutopilotCycle056.objects.get(pk=1).finished_at)
