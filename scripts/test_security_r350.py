"""Portable execution of actual R350 security guards, with synthetic persistence.
Real ORM and installed/native evidence remain separate."""
import ast,sys,unittest,hmac
from datetime import datetime, timedelta, timezone
from contextlib import nullcontext
from types import SimpleNamespace,ModuleType
from unittest.mock import Mock,patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))

def load(path,name,ns):
    node=next(n for n in ast.parse((ROOT/path).read_text()).body if getattr(n,'name',None)==name)
    if isinstance(node,ast.FunctionDef):node.decorator_list=[]
    exec(compile(ast.Module(body=[node],type_ignores=[]),path,'exec'),ns)
    return ns[name]

class OwnerAdmin(unittest.TestCase):
    def test_existing_session_role_gate(self):
        permit=load('backend/accounts/admin.py','owner_admin_permission',{})
        for auth,active,staff,owner in [(False,True,True,True),(True,False,True,True),(True,True,False,True),(True,True,True,False),(True,True,True,True)]:
            self.assertEqual(permit(SimpleNamespace(user=SimpleNamespace(is_authenticated=auth,is_active=active,is_staff=staff,is_superuser=owner))),all((auth,active,staff,owner)))
        self.assertIn('admin.site.has_permission=owner_admin_permission',(ROOT/'backend/accounts/admin.py').read_text())

class MFA(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,16,tzinfo=timezone.utc);self.actor=SimpleNamespace(pk=1,email='owner@example.test',check_password=Mock(return_value=False))
        self.throttle=ModuleType('accounts.auth_throttles');self.throttle.LoginIPThrottle=object();self.throttle.browser_admit=Mock(return_value=('reservation',0));self.throttle.password_verified=Mock()
        self.model=Mock();self.model.objects.filter.return_value.first.return_value=None
        def render(*args,status=200):return Response(status)
        self.ns={'settings':SimpleNamespace(CW_OWNER_MFA_REQUIRED=True),'privileged':lambda _:True,'current_privilege':lambda _:self.actor,'OwnerMFA':self.model,'verified':lambda *_:False,'render':render,'timezone':SimpleNamespace(now=lambda:self.now),'HttpResponseForbidden':lambda *_:Response(403)}
        self.view=load('backend/cwic/owner_mfa055d.py','mfa',self.ns)
        self.req=SimpleNamespace(user=self.actor,method='POST',POST={'action':'start','password':'wrong','code':''},session={})
    def test_unenrolled_admission_denial_before_password(self):
        self.throttle.browser_admit.return_value=('reservation',21)
        with patch.dict(sys.modules,{'accounts.auth_throttles':self.throttle}):response=self.view(self.req)
        self.assertEqual(response.status_code,429);self.assertEqual(response['Retry-After'],'21')
        self.throttle.browser_admit.assert_called_once_with(self.req,self.throttle.LoginIPThrottle,email=self.actor.email,password=True)
        self.actor.check_password.assert_not_called();self.throttle.password_verified.assert_not_called()
    def test_wrong_password_not_released(self):
        with patch.dict(sys.modules,{'accounts.auth_throttles':self.throttle}):response=self.view(self.req)
        self.assertEqual(response.status_code,403);self.actor.check_password.assert_called_once_with('wrong');self.throttle.password_verified.assert_not_called()
    def test_locked_factor_does_not_hash(self):
        self.model.objects.filter.return_value.first.return_value=SimpleNamespace(locked_until=self.now+timedelta(minutes=1))
        with patch.dict(sys.modules,{'accounts.auth_throttles':self.throttle}):response=self.view(self.req)
        self.assertEqual(response.status_code,403);self.actor.check_password.assert_not_called()

class Response(dict):
    def __init__(self,status=200):self.status_code=status

class Cache(unittest.TestCase):
    def test_sensitive_paths_no_store(self):
        cache=ModuleType('django.utils.cache');cache.patch_vary_headers=Mock()
        middleware=load('backend/cwic/trust_logs055g.py','TrustNoStoreMiddleware',{})(lambda _:Response())
        with patch.dict(sys.modules,{'django.utils.cache':cache}):
            for path in ('/admin/login/','/admin/accounts/studentuser/','/partners/','/partners/activate/uid/tok/','/subscription/unsubscribe/token/','/reset-password/','/control/','/app/','/api/v1/auth/me/'):
                self.assertEqual(middleware(SimpleNamespace(path=path))['Cache-Control'],'private, no-store, max-age=0')
            self.assertNotIn('Cache-Control',middleware(SimpleNamespace(path='/')))
            self.assertEqual(cache.patch_vary_headers.call_count,9)

class Proof(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,16,tzinfo=timezone.utc);self.actor=SimpleNamespace(pk=1);self.device=SimpleNamespace(key_id='device-key',public_key='public-key')
        self.session=SimpleNamespace(pk='session-id',user_id=1,device_id=2,device=self.device,password_marker='current')
        self.current=SimpleNamespace(device=self.device,password_marker='current')
        self.user=Mock();self.user.objects.select_for_update.return_value.filter.return_value.first.return_value=self.actor
        self.model=Mock();self.query=self.model.objects.select_for_update.return_value.select_related.return_value.filter;self.query.return_value.first.return_value=self.current
        self.replay=Mock();self.sig=Mock();self.failed=type('AuthenticationFailed',(Exception,),{});self.integrity=type('IntegrityError',(Exception,),{})
        self.view=load('backend/cwic/request_proof054.py','enforce',dict(timedelta=timedelta,hmac=hmac,get_user_model=lambda:self.user,check_account=lambda u:u,account_marker=lambda u:'current',timezone=SimpleNamespace(now=lambda:self.now),transaction=SimpleNamespace(atomic=nullcontext),IntegrityError=self.integrity,AuthenticationFailed=self.failed,RequestReplay=self.replay,TrustedSession=self.model,request_bytes=Mock(return_value=b'message'),verify_signature=self.sig))
        self.req=SimpleNamespace(META={'HTTP_X_CW_NONCE':'nonce','HTTP_X_CW_TIMESTAMP':str(int(self.now.timestamp())),'HTTP_X_CW_SIGNATURE':'sig','HTTP_AUTHORIZATION':'Bearer fixture'},_request=SimpleNamespace(get_full_path=lambda:'/api/v1/auth/me/',method='GET',body=b''))
    def test_valid_fresh_proof_requires_current_account_device_and_session(self):
        self.view(self.req,self.session)
        self.query.assert_called_once_with(pk=self.session.pk,user=self.actor,device__user=self.actor,device_id=self.session.device_id,device__key_id=self.device.key_id,revoked_at__isnull=True,device__revoked_at__isnull=True,expires_at__gt=self.now)
        self.replay.objects.create.assert_called_once_with(session=self.current,nonce='nonce',expires_at=self.now+timedelta(minutes=3))
    def test_revoked_stale_marker_or_changed_key_never_reserve_nonce(self):
        for current in (None,SimpleNamespace(password_marker='stale',device=self.device),SimpleNamespace(password_marker='current',device=SimpleNamespace(public_key='changed'))):
            self.query.return_value.first.return_value=current
            with self.assertRaises(self.failed):self.view(self.req,self.session)
        self.replay.objects.create.assert_not_called()
    def test_expired_while_waiting_on_lock_and_replayed_nonce_denied(self):
        self.view.__globals__['timezone']=SimpleNamespace(now=Mock(side_effect=[self.now,self.now+timedelta(seconds=61)]))
        with self.assertRaises(self.failed):self.view(self.req,self.session)
        self.replay.objects.create.assert_not_called()
        self.view.__globals__['timezone']=SimpleNamespace(now=lambda:self.now)
        self.replay.objects.create.side_effect=self.integrity('duplicate nonce')
        with self.assertRaises(self.failed):self.view(self.req,self.session)

if __name__=='__main__':unittest.main()
