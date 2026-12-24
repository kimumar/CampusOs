"""Staged Django integration checks. Not executed by portable source verification."""
from django.test import SimpleTestCase
from django.urls import reverse,resolve
from django.template.loader import render_to_string
from . import student_profile_web_r251 as profile

class ProfileServicesNative(SimpleTestCase):
    def test_resolve_profile_services(self):
        for name,view in [('inbox',profile.inbox),('referrals',profile.referrals),('security',profile.security)]:
            self.assertEqual(resolve(reverse('cw_student_'+name+'_r251')).func,view)
    def test_inbox_internal_link_allowlist(self):
        self.assertEqual(profile.inbox_links({'kind':'circle','path':'circles/12/sessions/'}),reverse('cw_student_circle_r241',kwargs={'pk':12}))
        self.assertEqual(profile.inbox_links({'kind':'circle','path':'https://example.com'}),'')
    def test_ad_only_between_update_sections(self):
        item={'title':'First update','kind':'service_notice'}
        html=render_to_string('accounts/student_profile_services_r251.html',{'screen':'inbox_r251','inbox_first':[item],'inbox_rest':[{'title':'Second update','kind':'service_notice'}],'placement_available':True,'promotion':{'kind':'internal_plus','title':'Test promotion','token':'test'}})
        self.assertLess(html.index('First update'),html.index('Test promotion'));self.assertLess(html.index('Test promotion'),html.index('Second update'))
        html=render_to_string('accounts/student_profile_services_r251.html',{'screen':'inbox_r251','inbox_first':[item],'inbox_rest':[],'placement_available':True,'promotion':{'kind':'internal_plus','title':'Test promotion'}})
        self.assertNotIn('Test promotion',html)
    def test_sensitive_screens_never_render_ads(self):
        for screen in ('referrals_r251','security_r251'):
            html=render_to_string('accounts/student_profile_services_r251.html',{'screen':screen,'placement_available':True,'promotion':{'kind':'internal_plus','title':'Test promotion'}})
            self.assertNotIn('Test promotion',html)
