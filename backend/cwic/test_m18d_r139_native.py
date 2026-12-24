"""Native DB acceptance for the bounded career AI cache and shared budget."""
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from django.test import TransactionTestCase
from . import career_ai_r139 as service
from .models import CareerAISelectionR139,ResourceAdmissionR119
from .career_ai_rules_r139 import key_for,parse_selection,slot_for
import json

NOW=datetime(2026,12,10,12,tzinfo=timezone.utc)
TEXT='Technical specialist\nNo prior\nexperience required.\nWork in Lagos.'
QUOTE='No prior\nexperience required.'
KEY=key_for('gigs','source','job',TEXT,{'model':'local'},'beginner_evidence_missing')
SPAN=parse_selection({'done':True,'done_reason':'stop','response':json.dumps({'quote':QUOTE})},TEXT)

class CareerStorageTests(TransactionTestCase):
    def test_cache_identity_expiry_and_retry(self):
        with patch('django.utils.timezone.now',return_value=NOW):
            service._cache_write('gigs',KEY,SPAN)
            self.assertEqual(service._cache_read('gigs',KEY,TEXT),(True,'No prior experience required.'))
            other=KEY[:8]+('a' if KEY[8]!='a' else 'b')+KEY[9:]
            self.assertEqual(slot_for('gigs',other),slot_for('gigs',KEY))
            self.assertEqual(service._cache_read('gigs',other,TEXT),(False,None))
            service._cache_write('gigs',KEY,None,retry=True)
            self.assertEqual(service._cache_read('gigs',KEY,TEXT),(True,None))
            self.assertEqual(CareerAISelectionR139.objects.count(),1)
        with patch('django.utils.timezone.now',return_value=NOW+timedelta(hours=1)):
            self.assertEqual(service._cache_read('gigs',KEY,TEXT),(False,None))
    def test_budget_and_paid_priority(self):
        with patch('django.utils.timezone.now',return_value=NOW):
            for lane in ('gigs','opportunities'):
                service._reserve(lane,2400)
                with self.assertRaises(ValueError):service._reserve(lane,2400)
            service.paid_demand()
            with self.assertRaises(ValueError):service._quiet()
            with self.assertRaises(ValueError):service._reserve('gigs',7200)
            self.assertEqual(ResourceAdmissionR119.objects.get(pk='career-model-seconds-r139:gigs').reserved_bytes,120)
        with patch('django.utils.timezone.now',return_value=NOW+timedelta(seconds=120)):
            service._quiet();service._reserve('gigs',7200)
        with patch('django.utils.timezone.now',return_value=NOW+timedelta(days=1)):
            service._reserve('gigs',2400)
            self.assertEqual(ResourceAdmissionR119.objects.get(pk='career-model-seconds-r139:gigs').reserved_bytes,120)
