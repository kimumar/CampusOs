"""Focused portable tests: actual source functions, synthetic persistence only."""
import ast,sys,time,unittest,uuid,hmac
from pathlib import Path
from types import SimpleNamespace,ModuleType
from unittest.mock import Mock,patch
from cwic import chat_service_r161 as service
from cwic.assistant_contract_r136 import Authority,ContractDenied
from cwic.chat_delivery_m43b import delivery,HEADER,VERSION
from test_m24c_r161 import Turn
ROOT=Path(__file__).resolve().parents[1]
def function(path,name,ns):
    node=next(n for n in ast.parse((ROOT/path).read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name);node.decorator_list=[]
    exec(compile(ast.Module(body=[node],type_ignores=[]),path,'exec'),ns);return ns[name]
class Publication(unittest.TestCase):
    def test_all_json_denied(self):
        for headers,result in [({}, {'answer':'secret','generated':False}),({HEADER:VERSION},{'reuse_approved':True})]:
            respond=Mock()
            with self.assertRaises(PermissionError):delivery(Mock(headers=headers),result,lambda:False,respond)
            respond.assert_not_called()
    def test_stream_start_and_terminal_revoke(self):
        def stream(rows,**kwargs):
            class Response(dict):pass
            r=Response();r.rows=rows;return r
        http=ModuleType('django.http');http.StreamingHttpResponse=stream
        for states,count in [([True,True,False],0),([True,True,True,False],0),([True,True,True,True,False],1),([True,True,True,True,True],2)]:
            with patch.dict(sys.modules,{'django.http':http}):
                r=delivery(Mock(headers={HEADER:VERSION}),{'answer':'secret','generated':False},Mock(side_effect=states),Mock());self.assertEqual(len(list(r.rows)),count)
class Compound(Turn):
    def test_invalid_later_tool_never_reads_earlier(self):
        one={'kind':'read','tool':'academic.courses.read','args':{'limit':3},'question':'Courses'}
        two={**one,'args':{'limit':3,'account':'other'}}
        r=service.composed_turn(self.u,[one,two],{},lambda:True,True,str(uuid.uuid4()));self.assertIn('No combined records',r['answer']);self.read.assert_not_called()
    def test_apply_or_hidden_tool_denied_before_debit(self):
        for step in [{'kind':'preview','tool':'study.plan.apply','args':{'draft_id':'x'}},{'kind':'numeric','tool':'academic.courses.read'}]:
            with self.assertRaises(ContractDenied):service.composed_turn(self.u,[step],{},lambda:True,True,str(uuid.uuid4()))
        self.reserve.assert_not_called();self.read.assert_not_called()
    def test_publish_requires_unchanged_features_epoch_tier(self):
        check=service.delivery_authorizer(self.u,lambda:True);self.assertTrue(check());self.paid=False;self.assertFalse(check());self.paid=True
        self.auth=Authority('u','2',frozenset());self.assertFalse(check())
    def test_publish_denied_on_session_loss(self):
        auth=Mock(side_effect=[True,False]);check=service.delivery_authorizer(self.u,auth);self.assertFalse(check())
class MFA(unittest.TestCase):
    def test_identity_role_hash_time_and_generation(self):
        def user(pk='u',staff=True,superuser=True,active=True,hash='h'):
            return SimpleNamespace(pk=pk,is_staff=staff,is_superuser=superuser,is_active=active,is_authenticated=True,get_session_auth_hash=lambda:hash)
        actor=user();row=SimpleNamespace(user_id='u',generation='g');current=Mock();current.objects.filter.return_value.first.return_value=actor
        mfa=Mock();mfa.objects.filter.return_value.exists.return_value=True
        ns={'get_user_model':lambda:current,'time':time,'hmac':hmac,'OwnerMFA':mfa};function('backend/cwic/owner_mfa055d.py','privileged',ns);verify=function('backend/cwic/owner_mfa055d.py','verified',ns)
        req=SimpleNamespace(user=actor,session={'cw_owner_mfa':{'uid':'u','generation':'g','at':int(time.time())}});self.assertTrue(verify(req,row))
        self.assertFalse(verify(req,SimpleNamespace(user_id='other',generation='g')))
        for stale in [user(superuser=False),user(staff=False,superuser=False),user(active=False),user(hash='changed'),None]:
            current.objects.filter.return_value.first.return_value=stale;self.assertFalse(verify(req,row))
        current.objects.filter.return_value.first.return_value=actor
        mfa.objects.filter.return_value.exists.return_value=False;self.assertFalse(verify(req,row))
        mfa.objects.filter.return_value.exists.return_value=True
        req.session['cw_owner_mfa']['at']-=901;self.assertFalse(verify(req,row))
class GrantWitness(unittest.TestCase):
    def test_session_filter_requires_account_device_marker_and_freshness(self):
        conf=ModuleType('django.conf');conf.settings=SimpleNamespace(CW_REQUEST_PROOF_REQUIRED=True)
        exc=ModuleType('django.core.exceptions');exc.ValidationError=type('ValidationError',(Exception,),{})
        models=ModuleType('cwic.models');models.TrustedSession=Mock();query=models.TrustedSession.objects.select_for_update.return_value.filter
        legacy=ModuleType('accounts.legacy_sessions_r57');legacy.marker=lambda u:'fresh'
        check=function('backend/accounts/offline_allowance_r99.py','_verified_session',{'__name__':'accounts.offline_allowance_r99','__package__':'accounts'})
        owner=SimpleNamespace(is_active=True,email_verified=True,is_staff=False,is_superuser=False);req=SimpleNamespace(auth={'cw_sid':'s','cw_device':'d'})
        with patch.dict(sys.modules,{'django.conf':conf,'django.core.exceptions':exc,'cwic.models':models,'accounts.legacy_sessions_r57':legacy}):
            query.return_value.first.return_value='verified';self.assertEqual(check(req,owner,100),'verified');query.assert_called_with(pk='s',user=owner,device__user=owner,device__key_id='d',revoked_at__isnull=True,device__revoked_at__isnull=True,expires_at__gt=100,password_marker='fresh')
            query.return_value.first.return_value=None
            with self.assertRaises(PermissionError):check(req,owner,100)
            owner.is_staff=True
            with self.assertRaises(PermissionError):check(req,owner,100)

class Institution(unittest.TestCase):
    def test_circle_membership_and_audience_rechecked(self):
        remote=ModuleType('accounts.remote_m11_r12');remote.current=lambda:(1,{'community_writes_enabled':True})
        row=SimpleNamespace(pk=7,title='Private',department_id=1,university_id=1,private=True)
        own=SimpleNamespace(pk=1,unit_id=1,level=1);new=SimpleNamespace(pk=1,unit_id=2,level=1)
        for latest,count,expected in [(new,1,409),(None,1,409),(own,0,409),(own,1,200)]:
            query=Mock();query.filter.return_value.count.return_value=count
            ns={'member':Mock(side_effect=[own,latest]),'access':lambda *a:True,'circle_query':lambda m:query,'page':lambda *a:([row],None),'current_notices':lambda:{'notices':{'circles':'fixture'}},'Response':lambda payload=None,status=200:status,'opportunity_private':lambda payload:200}
            fn=function('backend/cwic/views.py','circles_data',ns)
            with patch.dict(sys.modules,{'accounts.remote_m11_r12':remote}):self.assertEqual(fn(SimpleNamespace(method='GET',user='u')),expected)

class ProtectedDelivery(unittest.TestCase):
    def test_generated_and_reuse_have_fresh_lane_authorization(self):
        gate=Mock(return_value=False)
        for key in ('generated','reuse_approved'):
            self.assertFalse(service.result_delivery_authorized({key:True,'generation_tier':'plus'},lambda:True,gate));gate.assert_called_once_with('chat');gate.reset_mock()
            for tier in ('free',None,'trial'):
                self.assertFalse(service.result_delivery_authorized({key:True,'generation_tier':tier},lambda:True,gate));gate.assert_not_called()
        self.assertTrue(service.result_delivery_authorized({'generated':False},lambda:True,gate));gate.assert_not_called()
