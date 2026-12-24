"""Portable regressions for R184 recovered work, not ORM or native acceptance."""
import unittest
from contextlib import contextmanager, nullcontext, ExitStack
from unittest.mock import patch, Mock
from cwic import model_admission_r96 as admission_module
from cwic.tier_rules_r180 import restrict_free_grounded
from cwic.chat_router_r161 import route

class QueueAuthority(unittest.TestCase):
    def setUp(self):
        self.stack=self.enterContext(ExitStack())
        self.ticket=self.stack.enter_context(patch('cwic.capacity_m27b.ticket',return_value=nullcontext(3)))
        self.stack.enter_context(patch('cwic.capacity_m27b.permit'))
        self.stack.enter_context(patch('cwic.capacity_m27b.telemetry'))
    def test_denial_before_ticket(self):
        with self.assertRaises(PermissionError):
            with admission_module.admission('paid_academic',authorize=lambda:False):self.fail('not authorized')
        self.ticket.assert_not_called()
    def test_expiry_during_wait(self):
        valid=[True]; attempts=[]
        @contextmanager
        def busy(lane):
            attempts.append(lane);valid[0]=False
            raise RuntimeError('Shared model busy')
            yield
        with patch.object(admission_module,'_admission',busy),patch('time.sleep'):
            with self.assertRaises(PermissionError):
                with admission_module.admission('paid_academic',authorize=lambda:valid[0]):self.fail('expired')
        self.assertEqual(attempts,['paid_academic'])
    def test_expiry_on_lock_acquisition_releases_lock(self):
        valid=[True]; released=[]
        @contextmanager
        def lock(lane):
            valid[0]=False
            try:yield lambda:None
            finally:released.append(lane)
        with patch.object(admission_module,'_admission',lock):
            with self.assertRaises(PermissionError):
                with admission_module.admission('paid_academic',authorize=lambda:valid[0]):self.fail('expired')
        self.assertEqual(released,['paid_academic'])
    def test_expiry_before_publication_releases_lock(self):
        valid=[True]; released=[]
        @contextmanager
        def lock(lane):
            try:yield lambda:None
            finally:released.append(lane)
        with patch.object(admission_module,'_admission',lock):
            with self.assertRaises(PermissionError):
                with admission_module.admission('paid_academic',authorize=lambda:valid[0]):valid[0]=False
        self.assertEqual(released,['paid_academic'])
    def test_valid_and_legacy_internal_call(self):
        with patch.object(admission_module,'_admission',side_effect=lambda lane:nullcontext('fence')):
            with admission_module.admission('paid_academic',authorize=lambda:True) as fence:self.assertEqual(fence,'fence')
            with admission_module.admission() as fence:self.assertEqual(fence,'fence')
    def test_non_boolean_authority_rejected(self):
        for invalid in (True,lambda:1,lambda:None):
            with self.assertRaises(PermissionError):
                with admission_module.admission('paid_academic',authorize=invalid):self.fail('invalid')

class FreeGrounded(unittest.TestCase):
    def test_bounds(self):
        for answer in ('','  ',None,'x'*601):
            with self.assertRaises(ValueError):restrict_free_grounded({'answer':answer},'explain')
        self.assertEqual(restrict_free_grounded({'answer':'x'*600},'explain')['answer'],'x'*600)
    def test_no_advanced_mode(self):
        with self.assertRaises(ValueError):restrict_free_grounded({'answer':'A concept'},'visual')
    def test_practice_still_basic(self):
        self.assertEqual(restrict_free_grounded({'answer':'Mass','practice_question':'Define matter'},'practice')['answer'],'Mass')
        with self.assertRaises(ValueError):restrict_free_grounded({'answer':'Mass','practice_question':'Derive the equation'},'practice')
    def test_no_upload_guidance(self):
        self.assertIn('excerpt is optional',route('Explain photosynthesis')['text'])
        self.assertIn('consent',route('Explain photosynthesis')['text'])

class GatewayTier(unittest.TestCase):
    def test_receipt_and_projection_must_agree(self):
        import sys
        from types import ModuleType, SimpleNamespace
        from cwic.feature_gateway_r158 import generation_owner
        from datetime import datetime, timezone
        current=SimpleNamespace(pk='u',is_staff=False,is_superuser=False)
        class User:
            is_authenticated=True
            pk='u'
            objects=Mock()
        User.objects.filter.return_value.first.return_value=current
        modules={}
        def module(name,**attrs):
            m=ModuleType(name);m.__dict__.update(attrs);modules[name]=m
        state={'paid_access':True}
        module('accounts.assessment_guard_r147',active=lambda u:False)
        module('accounts.remote_enforcement_m11_r36',pending_required=lambda u,k:False)
        module('accounts.remote_enforcement_rules_r36',ACADEMIC_SWITCHES={},feature_legal_keys=lambda f:set())
        module('accounts.closure_rules_r40',feature_allowed=lambda *a:True)
        module('cwic.access056',decisions=lambda u:state)
        module('cwic.generation_entitlement_r99',eligible=lambda u:True)
        module('cwic.ai_quota_m25b',free_promo_runtime_enabled=lambda:True,_ordinary_free=lambda *a:True)
        module('django.utils',timezone=SimpleNamespace(now=lambda:datetime.now(timezone.utc)))
        with patch.dict(sys.modules,modules):
            self.assertIs(generation_owner(User(),'chat'),current)
            self.assertIsNone(generation_owner(User(),'free_promo'))
            state['paid_access']=False
            self.assertIsNone(generation_owner(User(),'chat'))
            self.assertIsNone(generation_owner(User(),'free_promo'))
            state['paid_access']=None
            self.assertIsNone(generation_owner(User(),'chat'))
            self.assertIsNone(generation_owner(User(),'free_promo'))

if __name__=='__main__':unittest.main()
