"""Portable witness tests with real authorization code and synthetic scoped queries."""
import sys,unittest,time,hmac
from types import ModuleType,SimpleNamespace
from unittest.mock import Mock,patch
from test_m44c_r263 import function
from test_m24c_r161 import Turn
from cwic import chat_service_r161 as service

class DelayedPublication(Turn):
    def test_bound_witness_after_turn_revocation(self):
        publish=service.delivery_authorizer(self.u,lambda:True)
        witness=Mock(return_value=True);publish.bind(witness)
        self.assertTrue(service.result_delivery_authorized({'generated':False},publish,lambda _:True))
        witness.return_value=False
        self.assertFalse(service.result_delivery_authorized({'generated':False},publish,lambda _:True))
    def test_witness_bound_limit(self):
        publish=service.delivery_authorizer(self.u,lambda:True)
        for _ in range(2):publish.bind(lambda _:True)
        with self.assertRaises(PermissionError):publish.bind(lambda _:True)

class AudienceWitness(unittest.TestCase):
    def setUp(self):
        self.user=SimpleNamespace(pk='account');self.scope=('account',(1,2,'100','updated',3,4),None)
        self.scope_read=Mock(return_value=self.scope)
        self.rows=Mock();self.members=Mock();self.query=Mock()
        self.query.filter.return_value.order_by.return_value.values_list.side_effect=lambda *a:self.rows()
        models=ModuleType('cwic.models');models.CircleMembership=Mock();models.CircleMembership.objects.filter.return_value.order_by.return_value.values_list.side_effect=lambda *a:self.members()
        views=ModuleType('cwic.views');views.member=lambda u:object();views.circle_query=lambda m:self.query
        legal=ModuleType('accounts.remote_enforcement_m11_r36');self.legal=Mock(return_value={'allowed':True});legal.fresh_content_state=self.legal
        class_view=ModuleType('cwic.class_invite_r182');self.class_view=Mock(return_value={'group':{'level':'100'}});class_view.current=self.class_view
        self.modules=patch.dict(sys.modules,{'cwic.models':models,'cwic.views':views,'accounts.remote_enforcement_m11_r36':legal,'cwic.class_invite_r182':class_view});self.modules.start();self.addCleanup(self.modules.stop)
        self.fn=function('backend/cwic/academic_scope052.py','preview_witness',{'__name__':'cwic.academic_scope052','__package__':'cwic','preview_scope':self.scope_read,'user_audience':lambda u:self.query})
    def test_private_circle_removed_or_rejoined_or_changed(self):
        self.rows.return_value=[(7,'Private',4,3,True)];self.members.return_value=[(11,7,'first')]
        check=self.fn(self.user,'study circles',self.scope,rows=[{'id':7,'title':'Private'}]);self.assertTrue(check(self.user))
        self.members.return_value=[];self.assertFalse(check(self.user))
        self.members.return_value=[(12,7,'later')];self.assertFalse(check(self.user))
        self.members.return_value=[(11,7,'first')];self.rows.return_value=[];self.assertFalse(check(self.user))
    def test_announcement_expiry_move_and_title_change(self):
        self.rows.return_value=[(7,'Title',2,3,'100','expiry')]
        check=self.fn(self.user,'class announcements',self.scope,rows=[{'id':7,'title':'Title'}]);self.assertTrue(check(self.user))
        self.rows.return_value=[];self.assertFalse(check(self.user))
        self.rows.return_value=[(7,'Changed',2,3,'100','expiry')];self.assertFalse(check(self.user))
        self.rows.return_value=[(7,'Title',2,3,'100','expiry')];self.scope_read.return_value=('account',(1,99,'100','updated',3,4),None);self.assertFalse(check(self.user))
    def test_class_audience_and_policy_rechecked(self):
        check=self.fn(self.user,'class group',self.scope,view=self.class_view());self.assertTrue(check(self.user))
        self.legal.return_value=None;self.assertFalse(check(self.user))
        self.legal.return_value={};self.class_view.return_value={'group':None};self.assertFalse(check(self.user))
    def test_never_bind_mismatched_title_or_audience(self):
        self.rows.return_value=[(7,'Different',2,3,'100','expiry')]
        with self.assertRaises(PermissionError):self.fn(self.user,'class announcements',self.scope,rows=[{'id':7,'title':'Title'}])

class PrivilegeLock(unittest.TestCase):
    def test_locked_current_identity_required(self):
        def actor(staff=True,superuser=True,hash='h'):
            return SimpleNamespace(pk='u',is_authenticated=True,is_active=True,is_staff=staff,is_superuser=superuser,get_session_auth_hash=lambda:hash)
        current=Mock();query=current.objects.select_for_update.return_value.filter.return_value
        ns={'get_user_model':lambda:current,'hmac':hmac};function('backend/cwic/owner_mfa055d.py','privileged',ns);fn=function('backend/cwic/owner_mfa055d.py','current_privilege',ns)
        old=actor();query.first.return_value=old;self.assertIs(fn(old,lock=True),old)
        for new in [None,actor(superuser=False),actor(hash='rotated'),actor(staff=False,superuser=False)]:
            query.first.return_value=new;self.assertIsNone(fn(old,lock=True))

    def test_sensitive_write_requires_owner_and_current_factor(self):
        settings=SimpleNamespace(CW_OWNER_MFA_REQUIRED=True)
        owner=SimpleNamespace(is_staff=True,is_superuser=True)
        current=Mock(return_value=owner);mfa=Mock();mfa.objects.select_for_update.return_value.filter.return_value.first.return_value='factor'
        verified=Mock(return_value=True)
        fn=function('backend/cwic/owner_mfa055d.py','locked_owner_write',{'current_privilege':current,'settings':settings,'OwnerMFA':mfa,'verified':verified,'time':time})
        req=SimpleNamespace(user=owner,session={'cw_owner_mfa':{'at':int(time.time())}})
        self.assertTrue(fn(req));current.assert_called_with(owner,lock=True)
        verified.return_value=False;self.assertFalse(fn(req))
        verified.return_value=True;req.session['cw_owner_mfa']['at']-=301;self.assertFalse(fn(req))
        current.return_value=SimpleNamespace(is_staff=True,is_superuser=False);self.assertFalse(fn(req))
        current.return_value=None;self.assertFalse(fn(req))

class PreviewBinding(unittest.TestCase):
    def test_live_preview_captures_witness_not_private_rows_in_metadata(self):
        scope=ModuleType('cwic.academic_scope052');scope.preview_scope=Mock(return_value=('witness',));witness=Mock(return_value=True);scope.preview_witness=Mock(return_value=witness)
        views=ModuleType('cwic.views');views.announcements_data=lambda request:SimpleNamespace(status_code=200,data={'results':[{'id':7,'title':'Authorized title','body':'Private body'}]});views.circles_data=views.announcements_data
        publish=Mock()
        with patch.dict(sys.modules,{'cwic.academic_scope052':scope,'cwic.views':views}):
            answer=service._local_live_preview('u',SimpleNamespace(features={'connect'}),'class announcements',False,publish)
        publish.bind.assert_called_once_with(witness);self.assertIn('Authorized title',answer);self.assertNotIn('Private body',answer)
