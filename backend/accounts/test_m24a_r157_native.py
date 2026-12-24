"""Native ORM ownership and template checks (requires the Django runtime)."""
from types import SimpleNamespace
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.urls import reverse
from django.template.loader import render_to_string
from .models import StudentUser
from . import campaigns_r64 as svc

@override_settings(DEBUG=True)
class AwardHistoryNativeR157(TestCase):
    def setUp(self):
        self.u=StudentUser.objects.create_user('m24a-a@example.invalid',email_verified=True)
        self.other=StudentUser.objects.create_user('m24a-b@example.invalid',email_verified=True)
        self.client.force_login(self.u)
        self.url=reverse('cw_student_competitions_r144')
        for target,value in [('accounts.academic_workspace_r141.permits_feature_content',True),('accounts.student_web_r133.UserRateThrottle.allow_request',True)]:
            p=patch(target,return_value=value);p.start();self.addCleanup(p.stop)
    def test_own_history_and_held_render(self):
        for user,cid in [(self.u,'own'),(self.other,'private')]:
            svc.append('entrant',cid,{'campaign':cid,'entrant':str(user.pk),'group':'1','label':cid},user)
        final=SimpleNamespace(payload={'cancelled':False})
        with patch('accounts.award_history_r157.d.campaign',side_effect=lambda cid:SimpleNamespace(payload={'title':cid+' title'})),patch('accounts.award_history_r157.d.display_final',return_value=(None,final)):
            page=self.client.get(self.url+'?view=history',secure=True)
            self.assertContains(page,'own title');self.assertNotContains(page,'private title');self.assertContains(page,'No award authorized.');self.assertNotContains(page,'Verification code:')
    def test_branded_certificate_and_provisional_league(self):
        html=render_to_string('accounts/award_history_r157.html',{'history':{'rows':[{'title':'<script>test</script>','group':'A','state':'final','cash_kobo':120,'certificate':{'rank':1,'trophy':True,'code':'CW-D-fixture','issued_at':'2026-12-11'}}]}})
        self.assertIn('CW-D-fixture',html);self.assertIn('Campus Walk winner trophy',html);self.assertNotIn('<script>test</script>',html)
        html=render_to_string('accounts/league_student_r157.html',{'seasons':[{'title':'Season','final':False,'table':[{'champion':True,'label':'A','rank':1}]}]})
        self.assertIn('Provisional season',html);self.assertNotIn('Campus Walk champion trophy',html)
