from django.test import TransactionTestCase, override_settings
from .models import StudentUser
from .infra_budget_r96 import observe_budget,observe_provider
from .provider_credit_r94 import reserve,change_allowance,CreditDenied
from rest_framework.test import APIClient

@override_settings(CW_TRUST_ENABLED=False,CW_TRUST_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
class AuditAccountsR113(TransactionTestCase):
    def test_browser_security_epoch_does_not_resurrect(self):
        user=StudentUser.objects.create_user('r113-browser@example.test','SyntheticPassword!113',email_verified=True)
        original=user.get_session_auth_hash()
        self.client.force_login(user)
        user.email_verified=False;user.save(update_fields=['email_verified'])
        user.email_verified=True;user.save(update_fields=['email_verified'])
        self.assertNotEqual(user.get_session_auth_hash(),original)
        from django.contrib.auth import get_user
        from django.test import RequestFactory
        req=RequestFactory().get('/');req.session=self.client.session
        self.assertFalse(get_user(req).is_authenticated)
    def test_provider_reapproval_never_resets_counters(self):
        owner=StudentUser.objects.create_superuser('r113-provider@example.test','SyntheticPassword!113')
        observe_budget(owner,actual=0,committed=0,reserved=0,projected=0,evidence='synthetic budget evidence')
        params={'provider':'fcm_wake','action':'approve','daily':2,'monthly':3,'evidence':'synthetic allowance evidence','confirmed':True}
        row=change_allowance(owner,**params)
        observe_provider(owner,provider='fcm_wake',remaining=3,hard_cap=True,evidence='synthetic observation reference')
        reserve('fcm_wake');change_allowance(owner,provider='fcm_wake',action='revoke')
        change_allowance(owner,**params)
        with self.assertRaises(CreditDenied):reserve('fcm_wake')
        observe_provider(owner,provider='fcm_wake',remaining=2,hard_cap=True,evidence='synthetic new observation')
        reserve('fcm_wake')
        row.refresh_from_db();self.assertEqual(row.consumed,2)
        with self.assertRaises(CreditDenied):reserve('fcm_wake')
    def test_one_remote_network_cannot_spend_other_password_lane(self):
        user=StudentUser.objects.create_user('r113-login@example.test','SyntheticPassword!113',email_verified=True)
        client=APIClient()
        for _ in range(10):client.post('/api/v1/auth/login/',{'email':user.email,'password':'wrong'},format='json',REMOTE_ADDR='192.0.2.1')
        self.assertEqual(client.post('/api/v1/auth/login/',{'email':user.email,'password':'SyntheticPassword!113'},format='json',REMOTE_ADDR='192.0.2.2').status_code,200)
