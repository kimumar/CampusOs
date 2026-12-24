"""Native-only regression fixtures; do not contact payment providers."""
from datetime import date,timedelta
from unittest.mock import patch
from django.test import TestCase,Client,override_settings
from django.utils import timezone
from cwic.models import DomainEvent
from cwic.services import record_event
from cwic.governance054 import set_feature
from cwic.access056 import decisions
from .models import StudentUser
from .remote_m11_r12 import publish_legal
from .legal_acceptance_m11_r35 import acknowledge,status
from . import performance_m12_r12 as performance

class ClosureR40ORM(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r40-owner@example.test','Synthetic-R40-Only!')
        self.user=StudentUser.objects.create_user(email='r40-student@example.test',password='Synthetic-R40-Only!',email_verified=True,complimentary_lifetime=True)
    def test_parent_switch_restricts_academic_tier_without_revoking_account(self):
        self.assertTrue(decisions(self.user)['features']['pulse'])
        set_feature(self.owner,'academics',None,False)
        result=decisions(self.user)
        self.assertFalse(result['features']['pulse'])
        self.assertFalse(result['features']['connect_integration'])
        self.assertTrue(result['features']['account'])
        self.assertTrue(result['features']['worklife'])
    @override_settings(DEBUG=True, ALLOWED_HOSTS=["testserver"])
    def test_cv_legal_gate(self):
        client=Client();client.force_login(self.user)
        doc=publish_legal(self.owner,'terms','Terms','R40 synthetic terms',0)
        self.assertEqual(client.get("/cv/",secure=True).status_code,302)
        acknowledge(self.user,doc.pk,next(x['document_sha256'] for x in status(self.user) if x['id']==doc.pk))
        self.assertEqual(client.get("/cv/",secure=True).status_code,200)
    def test_stale_report_retry_replaces_even_identical_evidence(self):
        day=date(2026,11,2);value={'week':day.isoformat(),'ranking_status':'provisional_local_evidence_only'}
        with patch.object(performance,'report',return_value=value):
            created,first=performance.refresh_week(day);self.assertTrue(created)
            failure=performance.record_refresh_failure(day)
            self.assertGreater(failure.pk,first.pk)
            self.assertEqual(performance.record_refresh_failure(day).pk,failure.pk)
            created,second=performance.refresh_week(day);self.assertTrue(created);self.assertGreater(second.pk,failure.pk)
            self.assertFalse(performance.refresh_week(day)[0])
