"""Native fixtures (requires migrated Django/DRF, no real provider/model)."""
from django.test import TestCase, RequestFactory
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from accounts.models import SupportTicket
from accounts.admin import SupportTicketAdmin
from rest_framework.test import APIRequestFactory, force_authenticate
from unittest.mock import patch
from cwic.academic_assistant_views_r90 import academic_generation


class M16R129Native(TestCase):
    def setUp(self):
        model=get_user_model()
        self.student=model.objects.create_user('m16student@example.test',email_verified=True)
        self.owner=model.objects.create_user('m16owner@example.test',email_verified=True,is_staff=True,is_superuser=True)
        self.staff=model.objects.create_user('m16staff@example.test',email_verified=True,is_staff=True)

    def test_ai_reports_owner_only(self):
        ai=SupportTicket.objects.create(user=self.student,category='ai_response',message='Synthetic AI report')
        ordinary=SupportTicket.objects.create(user=self.student,category='general',message='Synthetic support report')
        admin=SupportTicketAdmin(SupportTicket,AdminSite());request=RequestFactory().get('/admin/')
        request.user=self.staff
        self.assertIn(ordinary,admin.get_queryset(request));self.assertNotIn(ai,admin.get_queryset(request))
        self.assertFalse(admin.has_view_permission(request,ai));self.assertFalse(admin.has_change_permission(request,ai))
        request.user=self.owner
        self.assertIn(ai,admin.get_queryset(request));self.assertTrue(admin.has_change_permission(request,ai))
        self.assertFalse(admin.has_delete_permission(request,ai))

    def test_duplicate_json_is_rejected_before_inference(self):
        factory=APIRequestFactory();req=factory.generic('POST','/api/v1/auth/academic/assistant/generate/',b'{"consent":true,"consent":false}',content_type='application/json')
        force_authenticate(req,user=self.student)
        base='cwic.academic_assistant_views_r90.'
        with patch(base+'permitted',return_value=True),patch(base+'configured_policy',return_value={'model':'local'}),patch(base+'generate') as call:
            self.assertEqual(academic_generation(req).status_code,400);call.assert_not_called()
