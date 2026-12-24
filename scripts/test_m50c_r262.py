"""Portable M50C focused source receipt, gateway and activation lock regressions.
External storage, DB transaction, browser and inference acceptance remain separate.
"""
import ast, hashlib, json, sys, unittest, uuid
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
from cwic.reuse_rules_m35b import binding, issue, verify, eligible_request, eligible_result
from cwic.academic_generation_r90 import validate_output
from cwic.grounded_draft_r130 import constrain_draft
from cwic.course_context_r183 import context_label
from cwic.capacity_rules_m27b import DEFAULT, TARGET_DEFAULT
import test_m35b_reuse as reuse_fixture
from test_m35b_reuse import SECRET, NOW, ID, POLICY
ROOT=Path(__file__).resolve().parents[1]
EVIDENCE='Entropy is a state function of a thermodynamic system.'
SOURCE=EVIDENCE+' A reversible process can be studied using a reference path.'
DATA={'excerpt':SOURCE,'question':'Explain entropy','mode':'explain','consent':True}
def result(data=DATA):
    raw={'done':True,'done_reason':'stop','response':json.dumps({'answer':EVIDENCE,'evidence':EVIDENCE,'practice_question':''})}
    return constrain_draft(validate_output(raw,data['excerpt'],'explain'),data['excerpt'],data['question'],'explain')
class SourceReceipt(unittest.TestCase):
    def test_actual_grounded_validator_and_exact_receipt(self):
        r=result();self.assertTrue(eligible_request(DATA));self.assertTrue(eligible_result(r,data=DATA))
        b=binding('a','epoch','chat','paid_academic',POLICY,DATA,7)
        t=issue(SECRET,b,ID,r,NOW,data=DATA);self.assertIsNotNone(t);self.assertEqual(verify(SECRET,b,t,NOW)[1],ID)
        self.assertNotIn(EVIDENCE,t)
        for changes in ({'answer':EVIDENCE+' Unsupported.'},{'evidence_start':1},{'source_sha256':'a'*64},{'practice_question':'Why?'},{'context_clarification':True},{'calculation':{}},{'evidence':'Entropy is a state function','answer':'Entropy is a state function'}):
            self.assertFalse(eligible_result({**r,**changes},data=DATA),changes)
        self.assertIsNone(issue(SECRET,b,ID,r,NOW))
    def test_boundaries_and_expiry(self):
        b=lambda d=DATA,a='a',e='epoch',p=POLICY,rev=7:binding(a,e,'chat','paid_academic',p,d,rev)
        token=issue(SECRET,b(),ID,result(),NOW,data=DATA)
        for changed in (b({**DATA,'excerpt':SOURCE+' Changed.'}),b(a='b'),b(e='revoked'),b(p={**POLICY,'model':'changed'}),b(rev=8)):
            with self.assertRaises(ValueError):verify(SECRET,changed,token,NOW)
        for d in ({**DATA,'consent':False},{**DATA,'mode':'practice'},{**DATA,'excerpt':''}):self.assertFalse(eligible_request(d))
        with self.assertRaises(ValueError):verify(SECRET,b(),token,NOW+300)
    def test_source_course_witness(self):
        d={**DATA,'question':'Explain entropy for course PHY 101'};c=context_label('PHY 101','Physics');w=('course',1,'a'*64)
        self.assertFalse(eligible_request(d));self.assertTrue(eligible_request(d,c,w));r=result(d)
        t=issue(SECRET,binding('a','e','chat','paid_academic',POLICY,d,context=c,witness=w),ID,r,NOW,data=d)
        self.assertIsNotNone(t)
        with self.assertRaises(ValueError):verify(SECRET,binding('a','e','chat','paid_academic',POLICY,d,context=c,witness=('course',2,'a'*64)),t,NOW)
    def test_actual_gateway_grounded_issue_reuse_without_new_inference(self):
        g=reuse_fixture.Gateway();g.setUp();r=result();g.env.update(admission=Mock(return_value=nullcontext('fence')),scope=Mock(return_value=nullcontext()),verify_installed=Mock(),model_attempt=lambda:nullcontext(),SafetyRejected=RuntimeError,validate_request=lambda d:(d['excerpt'],d['question'],d['mode']),generate=Mock(return_value=r))
        def sign(account,lane,request_id,payload,*,origin,policy,result,check,context,witness,privacy_revision):
            check();return issue(SECRET,binding(account,'e',origin,lane,policy,payload,context=context,witness=witness,privacy_revision=privacy_revision),request_id,result,NOW,data=payload)
        def reuse(account,lane,request_id,payload,*,origin,policy,token,check,context,witness,privacy_revision):
            check();verify(SECRET,binding(account,'e',origin,lane,policy,payload,context=context,witness=witness,privacy_revision=privacy_revision),token,NOW);return token
        g.quota.issue_reuse_receipt=Mock(side_effect=sign);g.quota.reuse_core.side_effect=reuse
        with patch.dict(sys.modules,g.mods):
            fresh=g.run('a',lambda:True,DATA,origin='chat',request_id=ID);self.assertIn('reuse_receipt',fresh)
            returned=g.run('a',lambda:True,DATA,origin='chat',request_id=str(uuid.uuid4()),reuse_receipt=fresh['reuse_receipt']);self.assertTrue(returned['reuse_approved'])
            with self.assertRaises(ValueError):g.run('a',lambda:True,{**DATA,'excerpt':SOURCE+' Changed.'},origin='chat',request_id=str(uuid.uuid4()),reuse_receipt=fresh['reuse_receipt'])
            g.quota.private_deletion_revision.return_value=1
            with self.assertRaises(ValueError):g.run('a',lambda:True,DATA,origin='chat',request_id=str(uuid.uuid4()),reuse_receipt=fresh['reuse_receipt'])
            g.env['generate'].assert_called_once();g.env['admission'].assert_called_once();g.env['scope'].assert_called_once()
class ActivationLock(unittest.TestCase):
    def test_actual_activation_function_denies_before_write(self):
        path=ROOT/'backend/cwic/capacity_m27b.py';module=ast.parse(path.read_text());fn=next(x for x in module.body if isinstance(x,ast.FunctionDef) and x.name=='activate_targets')
        calls=[];created=Mock();evidence=Mock(side_effect=ValueError('Missing protected evidence'))
        def mod(name,**attrs):
            m=ModuleType(name);m.__dict__.update(attrs);return m
        actor=SimpleNamespace(pk='owner');locked=object()
        mods={'django':mod('django',db=mod('django.db',transaction=SimpleNamespace(atomic=lambda:nullcontext()))),'django.db':mod('django.db',transaction=SimpleNamespace(atomic=lambda:nullcontext())), 'accounts.business_m09':mod('accounts.business_m09',owner=lambda x:calls.append(('owner',x))), 'accounts.models':mod('accounts.models',StudentUser=SimpleNamespace(objects=SimpleNamespace(get=lambda **k:locked))), 'accounts.infra_reservation_r97':mod('accounts.infra_reservation_r97',lock_gate=lambda **k:calls.append(('cost',k))), 'cwic.resource_admission_r119':mod('cwic.resource_admission_r119',lock=lambda k:calls.append(('capacity',k))), 'cwic.models':mod('cwic.models',DomainEvent=SimpleNamespace(objects=SimpleNamespace(create=created)))}
        from cwic.capacity_rules_m27b import activated_policy,TARGET_REVISION
        env={'__package__':'cwic','GATE':'capacity-gate','POLICY':'policy','TARGET_REVISION':TARGET_REVISION,'configuration':lambda:(3,DEFAULT,TARGET_DEFAULT),'_activation_evidence':evidence,'activated_policy':activated_policy}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),'exec'),env)
        with patch.dict(sys.modules,mods):
            with self.assertRaises(ValueError):env['activate_targets'](actor,2,'review')
            evidence.assert_not_called();created.assert_not_called();calls.clear()
            with self.assertRaises(ValueError):env['activate_targets'](actor,3,'review')
            self.assertEqual(calls,[('cost',{'read_only':True}),('capacity','capacity-gate'),('owner',locked)]);evidence.assert_called_once_with(TARGET_DEFAULT);created.assert_not_called()
    def test_backend_only_metrics_only_after_successful_debit(self):
        from cwic import chat_service_r161
        tree=ast.parse(Path(chat_service_r161.__file__).read_text());turn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='turn')
        # Two added paths, plus the ordinary logical path; no metrics in the
        # consent-offer/no-debit branch or before the research call.
        calls=[x for x in ast.walk(turn) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='sampled_logical_metric']
        self.assertEqual(len(calls),3)
        text=Path(chat_service_r161.__file__).read_text();self.assertIn("answer=research(parsed,check=recheck);recheck()\n        from .capacity_m27b import sampled_logical_metric",text)
        self.assertIn("sampled_logical_metric('paid_academic' if initial_paid else 'free_promo','backend_logical',request_id)\n            return {'answer':message",text)
if __name__=='__main__':unittest.main()
