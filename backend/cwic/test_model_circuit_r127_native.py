"""Staged DB behavioral checks; run against isolated migrated SQLite and PostgreSQL."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from cwic.model_circuit_r127 import model_attempt

class ModelCircuitNative(TestCase):
    def test_success_reset_and_three_failures_cooldown(self):
        for i in range(2):
            with self.assertRaisesRegex(RuntimeError,'synthetic'):
                with model_attempt():raise RuntimeError('synthetic')
        with model_attempt():pass
        for i in range(3):
            with self.assertRaisesRegex(RuntimeError,'synthetic'):
                with model_attempt():raise RuntimeError('synthetic')
        with self.assertRaisesRegex(RuntimeError,'cooling down'):
            with model_attempt():self.fail('No runtime admission during cooldown')
        with patch('django.utils.timezone.now',return_value=timezone.now()+timedelta(seconds=301)):
            with model_attempt():pass
