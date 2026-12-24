"""Staged ORM coverage of the prepaid grant ledger and device-bound report rules."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cwic.models import TrustedDevice,TrustedSession
from cwic.signing import verify
from .offline_allowance_r99 import reserve,reconcile,GrantConflict
from .academic_quota_rules_m24 import window
from .models import AcademicUsageM24,AcademicOfflineGrantR99
from uuid import uuid4
from .legacy_sessions_r57 import marker

@override_settings(CW_REQUEST_PROOF_REQUIRED=True,CW_TRUST_DISTRIBUTION='store')
class OfflineAllowanceR99(TestCase):
    def test_prepaid_once_and_monotonic_reports(self):
        owner=get_user_model().objects.create_user('r99-offline@example.test',email_verified=True)
        key=Ed25519PrivateKey.generate();device=TrustedDevice.objects.create(user=owner,key_id='a'*64,public_key='fixture')
        session=TrustedSession.objects.create(user=owner,device=device,refresh_digest='b'*64,password_marker=marker(owner),expires_at=timezone.now()+timedelta(hours=2))
        req=SimpleNamespace(user=owner,auth={'cw_sid':str(session.pk),'cw_device':device.key_id})
        feature='autopilot';start=str(window(feature,timezone.now())[0]);op=str(uuid4())
        with patch('cwic.access056.allowed',return_value=True),patch('cwic.access056.decisions',return_value={'paid_access':False,'features':{'academics':True}}),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('cwic.keyring055e.keyring',return_value=('fixture',key)):
            one=reserve(req,feature,'academic_coach',op,1,start);two=reserve(req,feature,'academic_coach',op,1,start)
            self.assertEqual(one['grant'],two['grant']);self.assertEqual(AcademicUsageM24.objects.filter(user=owner).count(),1)
            payload=verify(one['grant'],public_keys={'fixture':key.public_key()},account=str(owner.pk),device_key_id=device.key_id,now=timezone.now(),minimum_version=1,required_scope='quota:autopilot')
            self.assertIn('quota-units:1',payload['scope'])
            report={'feature':feature,'window':start,'operation':op,'spent':1}
            self.assertEqual(reconcile(req,[report])['restored_units'],0);reconcile(req,[report]);self.assertEqual(AcademicOfflineGrantR99.objects.get(user=owner).reported_spent,1)
            with self.assertRaises(GrantConflict):reconcile(req,[{**report,'spent':0}])
            self.assertEqual(AcademicUsageM24.objects.filter(user=owner).count(),1)

    def test_r120_conflict_receipts_never_refill_and_window_guard(self):
        from .academic_quota_m24 import consume,QuotaWindowChanged
        owner=get_user_model().objects.create_user('r120-offline@example.test',email_verified=True)
        key=Ed25519PrivateKey.generate();device=TrustedDevice.objects.create(user=owner,key_id='d'*64,public_key='fixture')
        session=TrustedSession.objects.create(user=owner,device=device,refresh_digest='e'*64,password_marker=marker(owner),expires_at=timezone.now()+timedelta(hours=2))
        req=SimpleNamespace(user=owner,auth={'cw_sid':str(session.pk),'cw_device':device.key_id})
        feature='ocr';start=str(window(feature,timezone.now())[0]);op=str(uuid4());other=str(uuid4())
        with patch('cwic.access056.allowed',return_value=True),patch('cwic.access056.decisions',return_value={'paid_access':False,'features':{'academics':True}}),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False),patch('cwic.keyring055e.keyring',return_value=('fixture',key)):
            one=reserve(req,feature,'smart_notes',op,2,start)
            payload=verify(one['grant'],public_keys={'fixture':key.public_key()},account=str(owner.pk),device_key_id=device.key_id,now=timezone.now(),minimum_version=1,required_scope='quota:ocr')
            self.assertIn('quota-policy:'+str(one['policy_revision']),payload['scope'])
            report={'feature':feature,'window':start,'operation':op,'spent':1}
            reconcile(req,[report]);result=reconcile(req,[{**report,'spent':0},{**report,'operation':other}],resolve_conflicts=True)
            self.assertEqual(result['restored_units'],0);self.assertEqual([s['blocked'] for s in result['states']],[True,True]);self.assertEqual(result['states'][0]['spent'],1)
            with self.assertRaises(GrantConflict):reserve(req,feature,'smart_notes',op,2,start)
            with self.assertRaises(QuotaWindowChanged):consume(owner,feature,{'local_operation':'stale'},expected_window='1970-01-01',required_feature='smart_notes')
            self.assertEqual(AcademicUsageM24.objects.filter(user=owner).count(),1)
            self.assertEqual(AcademicOfflineGrantR99.objects.get(user=owner).reported_spent,1)

    def test_m50a_core_pack_reuses_shared_core_bucket(self):
        from .offline_allowance_r99 import reserve_ai_core
        from cwic.ai_quota_rules_m25b import windows
        from cwic.ai_quota_m25b import core_status,CoreQuotaExceeded
        from cwic.assistant_contract_r136 import Authority
        owner=get_user_model().objects.create_user('r253-core@example.test',email_verified=True)
        key=Ed25519PrivateKey.generate();device=TrustedDevice.objects.create(user=owner,key_id='1'*64,public_key='fixture')
        session=TrustedSession.objects.create(user=owner,device=device,refresh_digest='2'*64,password_marker=marker(owner),expires_at=timezone.now()+timedelta(hours=2))
        req=SimpleNamespace(user=owner,auth={'cw_sid':str(session.pk),'cw_device':device.key_id})
        start=str(windows(timezone.now())['day']);op=str(uuid4());data={'action':'prepare_local','amount':3,'expected_window':start}
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.chat_service_r161.authority',return_value=Authority(str(owner.pk),str(owner.browser_security_epoch),frozenset({'guidance'}))),patch('cwic.access056.decisions',return_value={'paid_access':False,'features':{'academics':True}}),patch('cwic.keyring055e.keyring',return_value=('fixture',key)):
            before=core_status(owner)['remaining'];one=reserve_ai_core(req,data,op,lambda:True);two=reserve_ai_core(req,data,op,lambda:True)
            self.assertEqual(one['grant'],two['grant']);self.assertEqual(core_status(owner)['remaining'],before-3)
            payload=verify(one['grant'],public_keys={'fixture':key.public_key()},account=str(owner.pk),device_key_id=device.key_id,now=timezone.now(),minimum_version=1,required_scope='quota:ai_core')
            self.assertIn('quota-tier:free',payload['scope']);self.assertIn('quota-units:3',payload['scope'])
            with self.assertRaises(GrantConflict):reserve_ai_core(req,{**data,'amount':4},op,lambda:True)
            with self.assertRaises(PermissionError):reserve_ai_core(req,data,str(uuid4()),lambda:False)
            self.assertEqual(core_status(owner)['remaining'],before-3);self.assertEqual(AcademicOfflineGrantR99.objects.filter(user=owner,feature='ai_core').count(),1)
            report={'feature':'ai_core','window':start,'operation':op,'spent':2}
            with patch('cwic.access056.allowed',return_value=True),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False):
                self.assertEqual(reconcile(req,[report])['restored_units'],0)
                self.assertEqual(reconcile(req,[report])['restored_units'],0)
                with self.assertRaises(GrantConflict):reconcile(req,[{**report,'spent':1}])
                with self.assertRaises(GrantConflict):reserve_ai_core(req,data,op,lambda:True)
                req.auth['cw_device']='foreign'
                with self.assertRaises(PermissionError):reserve_ai_core(req,data,str(uuid4()),lambda:True)
                with self.assertRaises(PermissionError):reconcile(req,[report])
                req.auth['cw_device']=device.key_id
                TrustedSession.objects.filter(pk=session.pk).update(revoked_at=timezone.now())
                with self.assertRaises(PermissionError):reserve_ai_core(req,data,str(uuid4()),lambda:True)
                with self.assertRaises(PermissionError):reconcile(req,[report])
                self.assertEqual(AcademicOfflineGrantR99.objects.get(user=owner,feature='ai_core').reported_spent,2)
                self.assertEqual(core_status(owner)['remaining'],before-3)


    def test_m44c_stale_or_foreign_session_cannot_reserve_or_reconcile(self):
        owner=get_user_model().objects.create_user('r263-owner@example.test',email_verified=True)
        other=get_user_model().objects.create_user('r263-other@example.test',email_verified=True)
        device=TrustedDevice.objects.create(user=owner,key_id='3'*64,public_key='fixture')
        foreign=TrustedDevice.objects.create(user=other,key_id='4'*64,public_key='fixture')
        session=TrustedSession.objects.create(user=owner,device=device,refresh_digest='5'*64,password_marker=marker(owner),expires_at=timezone.now()+timedelta(hours=2))
        req=SimpleNamespace(user=owner,auth={'cw_sid':str(session.pk),'cw_device':foreign.key_id})
        start=str(window('autopilot',timezone.now())[0]);op=str(uuid4())
        report={'feature':'autopilot','window':start,'operation':op,'spent':1}
        with patch('cwic.access056.allowed',return_value=True),patch('cwic.access056.decisions',return_value={'paid_access':False}),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False):
            with self.assertRaises(PermissionError):reserve(req,'autopilot','academic_coach',op,1,start)
            with self.assertRaises(PermissionError):reconcile(req,[report])
            req.auth['cw_device']=device.key_id
            TrustedSession.objects.filter(pk=session.pk).update(password_marker='stale')
            with self.assertRaises(PermissionError):reserve(req,'autopilot','academic_coach',op,1,start)
            with self.assertRaises(PermissionError):reconcile(req,[report])
            self.assertFalse(AcademicUsageM24.objects.filter(user=owner).exists())
            self.assertFalse(AcademicOfflineGrantR99.objects.filter(user=owner).exists())
