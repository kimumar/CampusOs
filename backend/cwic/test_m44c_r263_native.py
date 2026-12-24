"""Staged real ORM authorization checks; not counted as executed by portable CI."""
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from types import SimpleNamespace
import time
from cwic.models import OwnerMFA
from cwic.owner_mfa055d import verified

@override_settings(CW_TRUST_ENABLED=False)
class OwnerAuthorizationM44C(TestCase):
    def test_role_downgrade_invalidates_mfa_witness(self):
        user=get_user_model().objects.create_user('r263-mfa@example.test',is_staff=True,is_superuser=True,email_verified=True)
        row=OwnerMFA.objects.create(user=user,encrypted_secret='fixture')
        request=SimpleNamespace(user=user,session={'cw_owner_mfa':{'uid':str(user.pk),'generation':str(row.generation),'at':int(time.time())}})
        self.assertTrue(verified(request,row))
        get_user_model().objects.filter(pk=user.pk).update(is_superuser=False)
        self.assertFalse(verified(request,row))

    def test_bulk_security_transition_revokes_native_restore_and_mfa(self):
        from datetime import timedelta
        from cwic.models import TrustedDevice,TrustedSession,AndroidRestoreCredentialR109
        from accounts.legacy_sessions_r57 import marker
        user=get_user_model().objects.create_user('r264-owner@example.test',password='SyntheticTestOnly!452',is_staff=True,is_superuser=True,email_verified=True)
        device=TrustedDevice.objects.create(user=user,key_id='a'*64,public_key='fixture')
        end=timezone.now()+timedelta(hours=2)
        session=TrustedSession.objects.create(user=user,device=device,refresh_digest='b'*64,password_marker=marker(user),expires_at=end)
        restore=AndroidRestoreCredentialR109.objects.create(user=user,device=device,source_session=session,credential_id='fixture-r264',public_key=b'fixture',account_marker=marker(user),expires_at=end)
        row=OwnerMFA.objects.create(user=user,encrypted_secret='fixture')
        request=SimpleNamespace(user=user,session={'cw_owner_mfa':{'uid':str(user.pk),'generation':str(row.generation),'at':int(time.time())}})
        get_user_model().objects.filter(pk=user.pk).update(is_staff=False,is_superuser=False)
        get_user_model().objects.filter(pk=user.pk).update(is_staff=True,is_superuser=True)
        session.refresh_from_db();restore.refresh_from_db()
        self.assertIsNotNone(session.revoked_at);self.assertIsNotNone(restore.revoked_at)
        self.assertFalse(verified(request,row))

    def test_mfa_middleware_denies_stale_factor_and_write(self):
        from django.test import RequestFactory
        from django.http import HttpResponse
        from cwic.owner_mfa055d import OwnerMFAMiddleware
        from uuid import uuid4
        user=get_user_model().objects.create_user('r264-staff@example.test',is_staff=True,email_verified=True)
        row=OwnerMFA.objects.create(user=user,encrypted_secret='fixture')
        middleware=OwnerMFAMiddleware(lambda req:HttpResponse('allowed'))
        request=RequestFactory().post('/api/v1/control/fixture/');request.user=user
        request.session={'cw_owner_mfa':{'uid':str(user.pk),'generation':str(row.generation),'at':int(time.time())-301}}
        with override_settings(CW_OWNER_MFA_REQUIRED=True):
            self.assertEqual(middleware(request).status_code,403)
            request.session['cw_owner_mfa']['at']=int(time.time());self.assertEqual(middleware(request).status_code,200)
            OwnerMFA.objects.filter(pk=row.pk).update(generation=uuid4());self.assertEqual(middleware(request).status_code,403)

class AudienceAuthorizationM44C(TestCase):
    def test_private_circle_removal_and_class_move_deny_publication(self):
        from unittest.mock import patch
        from datetime import timedelta
        from cwic.models import University,Department,AcademicUnit,AcademicMembership,ClassMembershipR182,Circle,CircleMembership,Announcement
        from cwic.academic_scope052 import preview_scope,preview_witness
        user=get_user_model().objects.create_user('r264-student@example.test',email_verified=True)
        institution=University.objects.create(code='r264-u',name='Fixture University');dept=Department.objects.create(code='r264-d',name='Fixture Department')
        unit=AcademicUnit.objects.create(university=institution,department=dept,faculty='Fixture')
        AcademicMembership.objects.create(user=user,unit=unit,level='100',verified=True)
        explicit=ClassMembershipR182.objects.create(user=user,unit=unit,level='100')
        circle=Circle.objects.create(creator=user,private=True,department=dept,university=institution,title='Fixture circle')
        membership=CircleMembership.objects.create(user=user,circle=circle)
        notice=Announcement.objects.create(university=institution,unit=unit,level='100',publisher=user,title='Fixture notice',body='Fixture',expires_at=timezone.now()+timedelta(days=1))
        with patch('accounts.remote_enforcement_m11_r36.fresh_content_state',return_value={'allowed':True}):
            circle_check=preview_witness(user,'study circles',preview_scope(user,'study circles'),rows=[{'id':circle.pk,'title':circle.title}])
            notice_check=preview_witness(user,'class announcements',preview_scope(user,'class announcements'),rows=[{'id':notice.pk,'title':notice.title}])
            self.assertTrue(circle_check(user));self.assertTrue(notice_check(user))
            membership.delete();self.assertFalse(circle_check(user))
            ClassMembershipR182.objects.filter(pk=explicit.pk).update(level='200');self.assertFalse(notice_check(user))

@override_settings(CW_TRUST_REQUIRED=True,CW_REQUEST_PROOF_REQUIRED=True,CW_TRUST_ENABLED=False,CW_OWNER_MFA_REQUIRED=False)
class ActualProofM44C(TestCase):
    def test_signed_request_replay_and_foreign_device_token(self):
        from datetime import timedelta
        from django.test import RequestFactory
        from rest_framework.request import Request
        from rest_framework.exceptions import AuthenticationFailed
        from rest_framework_simplejwt.tokens import AccessToken
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
        from cwic.models import TrustedDevice,TrustedSession
        from cwic.trust_primitives052 import request_bytes,device_id
        from cwic.signing import b64
        from cwic.session_auth052 import SessionAuthentication
        from cwic.request_proof054 import enforce
        from accounts.legacy_sessions_r57 import marker
        user=get_user_model().objects.create_user('r264-proof@example.test',email_verified=True)
        key=Ed25519PrivateKey.generate();pub=b64(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
        device=TrustedDevice.objects.create(user=user,key_id=device_id(pub),public_key=pub)
        session=TrustedSession.objects.create(user=user,device=device,refresh_digest='a'*64,password_marker=marker(user),expires_at=timezone.now()+timedelta(hours=1))
        token=AccessToken.for_user(user);token['cw_sid']=str(session.pk);token['cw_device']=device.key_id
        self.assertEqual(SessionAuthentication().get_user(token).pk,user.pk)
        raw=str(token);path='/api/v1/auth/me/';nonce='n'*22;stamp=str(int(timezone.now().timestamp()))
        sig=b64(key.sign(request_bytes('GET',path,raw,b'',nonce,stamp)))
        req=Request(RequestFactory().get(path,HTTP_AUTHORIZATION='Bearer '+raw,HTTP_X_CW_NONCE=nonce,HTTP_X_CW_TIMESTAMP=stamp,HTTP_X_CW_SIGNATURE=sig))
        enforce(req,session)
        with self.assertRaises(AuthenticationFailed):enforce(req,session)
        token['cw_device']='foreign'
        with self.assertRaises(AuthenticationFailed):SessionAuthentication().get_user(token)
        token['cw_device']=device.key_id;TrustedSession.objects.filter(pk=session.pk).update(revoked_at=timezone.now())
        with self.assertRaises(AuthenticationFailed):SessionAuthentication().get_user(token)

@override_settings(CW_TRUST_ENABLED=False,CW_OWNER_MFA_REQUIRED=True)
class PrivilegedRouteM44C(TestCase):
    def test_non_owner_is_denied_on_security_and_governance_routes(self):
        from django.test import RequestFactory
        from cwic.governance054 import owner_governance
        from cwic.community055n import owner_invite
        from cwic.trust_review055f import console as trust_console
        from cwic.incident055g import console as incident_console
        from cwic.task_control_m07 import dashboard
        from cwic.recovery_owner056 import replay
        staff=get_user_model().objects.create_user('r264-limited@example.test',is_staff=True,email_verified=True)
        student=get_user_model().objects.create_user('r264-ordinary@example.test',email_verified=True)
        factory=RequestFactory()
        with override_settings(CWIC_CANDIDATE_ENABLED=True):
            for actor in (staff,student):
                for handler in (owner_governance,owner_invite,trust_console,incident_console,dashboard,lambda request:replay(request,1)):
                    req=factory.post('/control/fixture/',{});req.user=actor;req.session={};req._dont_enforce_csrf_checks=True
                    self.assertIn(handler(req).status_code,(302,403))

from django.test import TransactionTestCase,skipUnlessDBFeature

@override_settings(CW_TRUST_ENABLED=False,CW_OWNER_MFA_REQUIRED=True)
class ConcurrentOwnerAuthorizationM44C(TransactionTestCase):
    @skipUnlessDBFeature('has_select_for_update')
    def test_waiting_owner_write_rechecks_committed_role_and_factor(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from django.db import transaction,close_old_connections
        from uuid import uuid4
        from cwic.owner_mfa055d import locked_owner_write
        User=get_user_model()
        for change in ('role','factor'):
            user=User.objects.create_user(f'r264-concurrent-{change}@example.test',is_staff=True,is_superuser=True,email_verified=True)
            row=OwnerMFA.objects.create(user=user,encrypted_secret='fixture')
            started=Event();request=SimpleNamespace(user=user,session={'cw_owner_mfa':{'uid':str(user.pk),'generation':str(row.generation),'at':int(time.time())}})
            def waiting():
                close_old_connections()
                try:
                    started.set()
                    with transaction.atomic():return locked_owner_write(request)
                finally:close_old_connections()
            with ThreadPoolExecutor(max_workers=1) as pool:
                with transaction.atomic():
                    User.objects.select_for_update().get(pk=user.pk)
                    future=pool.submit(waiting);self.assertTrue(started.wait(5))
                    if change=='role':User.objects.filter(pk=user.pk).update(is_superuser=False)
                    else:OwnerMFA.objects.filter(pk=row.pk).update(generation=uuid4())
                self.assertFalse(future.result(timeout=10))
