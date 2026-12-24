"""Candidate native acceptance tests, no real provider or money movement."""
from datetime import timedelta
from django.test import TestCase,RequestFactory
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from cwic.governance054 import set_feature
from .models import StudentUser
from .remote_m11_r12 import publish_legal
from .legal_acceptance_m11_r35 import status,acknowledge
from .remote_enforcement_m11_r36 import enforce
from .performance_m12_r12 import private_reports

class RemoteEnforcementR36(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r36-owner@example.test','Synthetic-R36-Only!')
        self.user=StudentUser.objects.create_user(email='r36-student@example.test',password='Synthetic-R36-Only!',email_verified=True,complimentary_lifetime=True)
    def test_reacceptance_and_switch(self):
        req=RequestFactory().get('/api/v1/auth/academic/exam-rescue/')
        doc=publish_legal(self.owner,'terms','Terms','Synthetic terms',0)
        with self.assertRaises(PermissionDenied):enforce(req,self.user)
        acknowledge(self.user,doc.pk,status(self.user)[0]['document_sha256'])
        enforce(req,self.user)
        set_feature(self.owner,'exam_rescue',None,False)
        with self.assertRaises(PermissionDenied):enforce(req,self.user)
        enforce(RequestFactory().get('/api/v1/auth/policies/'),self.user)
        set_feature(self.owner,'exam_rescue',None,True)
        enforce(req,self.user)
    def test_empty_archive_scope(self):
        self.assertEqual(private_reports(self.user),[])

    def test_indirect_content_uses_current_legal_and_entitlement_policy(self):
        from accounts.remote_enforcement_m11_r36 import permits_feature_content
        from unittest.mock import patch
        with patch('cwic.access056.allowed',return_value=True):
            self.assertTrue(permits_feature_content(self.user,'connect'))
            doc=publish_legal(self.owner,'terms','Terms','Synthetic current terms',0)
            self.assertFalse(permits_feature_content(self.user,'connect'))
            acknowledge(self.user,doc.pk,status(self.user)[0]['document_sha256'])
            self.assertTrue(permits_feature_content(self.user,'connect'))
        with patch('cwic.access056.allowed',return_value=False):
            self.assertFalse(permits_feature_content(self.user,'connect'))

    def test_legal_reacceptance_does_not_block_narrow_rights_operations(self):
        from unittest.mock import patch
        publish_legal(self.owner,'terms','Terms','Synthetic terms',0)
        with patch('cwic.access056.allowed',return_value=False):
            enforce(RequestFactory().post('/api/v1/gigs/jobs/1/report/'),self.user)
            enforce(RequestFactory().delete('/api/v1/gigs/jobs/1/application/'),self.user)
            enforce(RequestFactory().delete('/api/v1/cwic/circles/1/membership/'),self.user)
            with self.assertRaises(PermissionDenied):enforce(RequestFactory().get('/api/v1/gigs/jobs/1/'),self.user)
            with self.assertRaises(PermissionDenied):enforce(RequestFactory().post('/api/v1/gigs/jobs/1/saved/'),self.user)
