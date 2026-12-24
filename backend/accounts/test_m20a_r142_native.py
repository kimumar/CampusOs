from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,Client,override_settings
from django.urls import reverse
from django.utils.crypto import salted_hmac
from django.utils import timezone
from accounts.models import StudentUser
from accounts import campaigns_r64 as svc
from accounts.campus_life_r142 import catalogue,assistant_read
from accounts.campaign_delivery_r65 import permitted
from cwic.assistant_contract_r136 import Authority,ContractDenied

@override_settings(CW_TRUST_ENABLED=False)
class M20ANative(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner-r142@example.invalid')
        self.business=StudentUser.objects.create_user(email='merchant-r142@example.invalid',email_verified=True)
        self.student=StudentUser.objects.create_user(email='student-r142@example.invalid',email_verified=True)
        self.uid=str(self.business.pk);self.now=timezone.now()
        self.p=svc.append('partner',self.uid,{'name':'Verified merchant','state':'approved'},self.owner)
        self.data={'partner':self.uid,'terms':{'kind':'event','placement':'events','amount_kobo':10000,'days':2,'frequency':1},'state':'approved','title':'Reviewed event','copy':'Public event','starts_at':(self.now-timedelta(hours=1)).isoformat(),'ends_at':(self.now+timedelta(hours=1)).isoformat(),'university':None,'partner_revision':self.p.pk}
        self.c=svc.append('campaign','r142-fixture',self.data,self.owner);svc.append('switch','event',{'enabled':True},self.owner)
    @patch('accounts.campaigns_r64.funding',return_value=(True,10000,0))
    def test_partner_reapproval_does_not_revive_campaign(self,funding):
        self.assertTrue(svc.delivery_ready(self.c.payload,self.now))
        svc.append('partner',self.uid,{**self.p.payload,'state':'suspended'},self.owner)
        svc.append('partner',self.uid,{**self.p.payload,'state':'approved'},self.owner)
        self.assertFalse(svc.delivery_ready(self.c.payload,self.now))
    @patch('accounts.campaigns_r64.funding',return_value=(False,0,0))
    def test_funding_not_bypassed(self,funding):
        self.assertFalse(svc.delivery_ready(self.c.payload,self.now))
    @patch('accounts.group_f_r75.privacy_ready',return_value=True)
    @patch('accounts.campaigns_r64.funding',return_value=(True,10000,0))
    def test_paid_and_expired_placement_denied(self,funding,privacy):
        from .commercial_availability_m27c import publish, current
        revision, config=current();self.assertFalse(permitted(self.student,self.c.payload,"events",self.now))
        publish(self.owner,revision,{**config,"paid_delivery":True},"Synthetic enabled campaign fixture")
        with patch('cwic.access056.decisions',return_value={'features':{'connect':True,'campus_life':True,'account':True},'paid_access':True}):self.assertFalse(permitted(self.student,self.c.payload,'events',self.now))
        with patch('cwic.access056.decisions',return_value={'features':{'connect':True,'campus_life':True,'account':True},'paid_access':False}):
            self.assertTrue(permitted(self.student,self.c.payload,'events',self.now));self.assertFalse(permitted(self.student,self.c.payload,'events',self.now+timedelta(hours=2)));self.assertFalse(permitted(self.student,self.c.payload,'gigs',self.now))
    @patch('accounts.campus_life_r142.permits_feature_content',return_value=True)
    def test_assistant_no_career_data_or_other_account(self,access):
        a=Authority(str(self.student.pk),'r',frozenset({'connect'}))
        with self.assertRaises(PermissionError):catalogue(self.student,'deals')
        from .commercial_availability_m27c import publish,current
        revision,config=current();publish(self.owner,revision,{**config,'student_deals':True},'Synthetic catalogue test')
        self.assertEqual(catalogue(self.student,'deals'),{'merchants':[],'offers':[]})
        self.assertFalse(assistant_read('campus.life.read',{'section':'events','limit':1},a,a,user=self.student)['generated'])
        for u,section in ((self.business,'deals'),(self.student,'gigs'),(self.student,'opportunities')):
            with self.assertRaises(ContractDenied):assistant_read('campus.life.read',{'section':section,'limit':1},a,a,user=u)

    @override_settings(DEBUG=True)
    @patch('accounts.student_web_r133.UserRateThrottle.allow_request',return_value=True)
    @patch('accounts.campus_life_r142.permits_feature_content',return_value=True)
    @patch('accounts.campus_life_web_r142.placements_enabled',return_value=True)
    @patch('accounts.group_f_r75.privacy_ready',return_value=True)
    @patch('accounts.campaign_delivery_r65.serve',return_value={'token':'a'*32,'title':'Optional fixture','copy':'Reviewed copy'})
    @patch('accounts.campaign_delivery_r65.view')
    def test_browser_visit_and_csrf(self,view,serve,privacy,enabled,access,throttle):
        c=Client(enforce_csrf_checks=True);c.force_login(self.student);url=reverse('cw_student_campus_life_r142')
        with patch('cwic.access056.decisions',return_value={'features':{'connect':True,'campus_life':True,'account':True},'paid_access':False}):
            response=c.get(url,secure=True);self.assertEqual(response.status_code,200);self.assertContains(response,'Optional fixture');self.assertEqual(serve.call_count,1)
            marker=salted_hmac('cw.student.web.form.r133',f'{c.session.session_key}:{self.student.pk}',algorithm='sha256').hexdigest();data={'action':'impression','account_marker':marker,'token':'a'*32}
            self.assertEqual(c.post(url,data,secure=True,HTTP_ORIGIN='https://testserver').status_code,403);view.assert_not_called()
            csrf=c.cookies['csrftoken'].value
            self.assertEqual(c.post(url,{**data,'account_marker':'wrong'},secure=True,HTTP_ORIGIN='https://testserver',HTTP_X_CSRFTOKEN=csrf).status_code,403);view.assert_not_called()
            self.assertEqual(c.post(url,data,secure=True,HTTP_ORIGIN='https://testserver',HTTP_X_CSRFTOKEN=csrf).status_code,200);view.assert_called_once()
        with patch('cwic.access056.decisions',return_value={'features':{'connect':True,'campus_life':True,'account':True},'paid_access':True}):
            self.assertNotContains(c.get(url,secure=True),'Optional fixture');self.assertEqual(c.post(url,data,secure=True,HTTP_ORIGIN='https://testserver',HTTP_X_CSRFTOKEN=csrf).status_code,403);self.assertEqual(serve.call_count,1)
