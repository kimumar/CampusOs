"""Staged native Django checks; execute on an installed backend."""
from django.test import SimpleTestCase
from django.urls import reverse, resolve
from django.template.loader import render_to_string
from unittest.mock import patch
from . import student_hub_web_r249 as hub

class StudentHubNative(SimpleTestCase):
    def test_approved_route_names_reverse(self):
        for section in hub.SECTIONS:
            path=reverse('cw_student_hub_section_r249',kwargs={'section':section})
            self.assertEqual(resolve(path).kwargs['section'],section)
        for host in hub.HOSTS:
            self.assertEqual(resolve(reverse('cw_overview_placement_r249',kwargs={'host':host})).kwargs['host'],host)
    def test_hub_render_has_six_existing_categories(self):
        html=render_to_string('accounts/student_hub_r249.html',{'hub_section':'hub','placement_available':False})
        for label in ('WorkLife Tools','Student Finance','Career Tools','My Documents','Personal Planner','Student Support'):
            self.assertIn(label,html)
        self.assertNotIn('data-m27b-view',html)
    def test_ineligible_placement_does_not_serve(self):
        with patch.object(hub,'placements_enabled',return_value=True),patch.object(hub.delivery,'placement_context_allowed',return_value=False),patch.object(hub.delivery,'serve') as serve:
            self.assertIsNone(hub.overview_promotion(object(),'hub')['promotion'])
            serve.assert_not_called()
