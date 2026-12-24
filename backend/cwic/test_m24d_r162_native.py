"""Native acceptance fixture, using no real model or network."""
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIRequestFactory,force_authenticate
from cwic.academic_assistant_views_r90 import academic_generation
from cwic.feature_gateway_r158 import generation_owner
class AcademicAdaptersNativeR162(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('r162-free@example.test',email_verified=True)
        self.factory=APIRequestFactory()
    def request(self,method,origin,data=None):
        url='/api/v1/auth/academic/assistant/generate/?origin='+origin
        req=self.factory.get(url) if method=='GET' else self.factory.post(url,data,format='json',HTTP_IDEMPOTENCY_KEY='00000000-0000-4000-8000-000000000002')
        force_authenticate(req,user=self.user);return academic_generation(req)
    def test_free_and_unknown_never_generate(self):
        self.assertIsNone(generation_owner(self.user,'coach'))
        with patch('cwic.academic_assistant_views_r90.run_paid') as run,patch('cwic.academic_feature_r162.feature_access',return_value=True):
            resp=self.request('GET','coach');self.assertEqual(resp.status_code,200);self.assertFalse(resp.data['enabled']);self.assertFalse(resp.data['sample']['generated'])
            self.assertEqual(self.request('POST','coach',{}).status_code,403)
            promo=self.request('GET','free_promo');self.assertEqual(promo.status_code,200);self.assertFalse(promo.data['eligible']);self.assertFalse(promo.data['enabled']);run.assert_not_called()
    def test_explicit_adapter_and_mode(self):
        data={'excerpt':'Water freezes at zero degrees Celsius at standard atmospheric pressure.','question':'What temperature?','mode':'explain','consent':True}
        with patch('cwic.academic_assistant_views_r90.permitted',return_value=True),patch('cwic.academic_assistant_views_r90.run_paid',return_value={'generated':True,'verified':False}) as run:
            self.assertEqual(self.request('POST','mock',data).status_code,400);run.assert_not_called()
            data['mode']='practice';self.assertEqual(self.request('POST','mock',data).status_code,200);self.assertEqual(run.call_args.kwargs['origin'],'mock')
