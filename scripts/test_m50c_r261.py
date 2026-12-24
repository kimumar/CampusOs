import unittest, datetime, base64, json
from cwic.capacity_rules_m27b import DEFAULT,TARGET_DEFAULT,validated,activated_policy,validate_activation_attestation,offline_core_lane
from cwic.ai_quota_rules_m25b import reserve_decision
from cwic.reuse_rules_m35b import binding,issue,verify,eligible_request,eligible_result
from cwic.course_context_r183 import context_label
from accounts.academic_quota_rules_m24 import offline_report_state
from test_m35b_reuse import DATA,RESULT,SECRET,NOW,ID,POLICY
class Residual(unittest.TestCase):
 def test_source_scoped_receipt(self):
  d={**DATA,'question':'Give 1 arithmetic practice question for course MTH 101'};c=context_label('MTH 101','Mathematics');w=('record',1,'a'*64)
  self.assertTrue(eligible_request(d,c,w));self.assertFalse(eligible_request(d));self.assertFalse(eligible_request(d,c,None));self.assertFalse(eligible_request(d,context_label('PHY 101','Physics'),w))
  def b(ctx=c,wi=w,account='a'):return binding(account,'e','chat','paid_academic',POLICY,d,context=ctx,witness=wi)
  t=issue(SECRET,b(),ID,RESULT,NOW);self.assertTrue(t);verify(SECRET,b(),t,NOW)
  for k in (b(wi=('record',2,'a'*64)),b(wi=('record',1,'b'*64)),b(ctx=context_label('MTH 101','Algebra')),b(account='b')):
   with self.assertRaises(ValueError):verify(SECRET,k,t,NOW)
 def test_exact_practice_count(self):
  rows=[{'kind':'calculation','question':f'calculate {i}*2','answer':str(i*2),'options':[]} for i in range(1,7)]
  r={**RESULT,'practice_question':rows[0]['question'],'practice_items':rows,'answer':'\n'.join(f"{i}. {x['question']}\nChecked computation: {x['answer']}" for i,x in enumerate(rows,1))}
  self.assertTrue(eligible_result(r,'Give 6 practice questions in arithmetic'));self.assertFalse(eligible_result(r,'Give 2 practice questions in arithmetic'))
 def test_future_activation(self):
  with self.assertRaises(ValueError):validated({**DEFAULT,'core_plus':500})
  p,limits=activated_policy(DEFAULT,TARGET_DEFAULT);self.assertEqual([p[k] for k in ('core_plus','plus_daily','plus_monthly')],[500,5,100]);self.assertEqual([p[k] for k in ('core_free','promo_daily','promo_monthly')],[30,0,0]);self.assertEqual(p,validated(p,activated=limits));self.assertEqual(DEFAULT['core_plus'],150)
  now=datetime.datetime(2026,12,14,tzinfo=datetime.timezone.utc);kw=dict(commit='a'*40,target_hash='b'*64,calibration_hash='c'*64,review_hash='d'*64,now=now);r=dict(schema=1,commit=kw['commit'],unit='M50C',source_closed=True,owner_authorized=True,target_sha256=kw['target_hash'],calibration_sha256=kw['calibration_hash'],model_review_sha256=kw['review_hash'],reviewed_at=now.isoformat(),expires_at=(now+datetime.timedelta(days=1)).isoformat())
  self.assertTrue(validate_activation_attestation(r,**kw))
  for change in ({'source_closed':False},{'owner_authorized':False},{'unit':'M50B'},{'calibration_sha256':'f'*64},{'expires_at':now.isoformat()},{'reviewed_at':None}):
   with self.assertRaises(ValueError):validate_activation_attestation({**r,**change},**kw)
 def test_core_storage_and_offline_reporting(self):
  hashes=[str(i) for i in range(499)];self.assertEqual(reserve_decision(499,500,'new',hashes),'reserve');self.assertEqual(reserve_decision(500,500,'new',hashes),'exhausted');self.assertEqual(reserve_decision(499,500,'0',hashes),'replay')
  def cert(scope):return base64.urlsafe_b64encode(json.dumps({'scope':scope}).encode()).decode().rstrip('=')+'.synthetic'
  self.assertEqual(offline_core_lane(cert(['quota:ai_core','quota-tier:plus'])),'paid_academic');self.assertEqual(offline_core_lane(cert(['quota:ai_core','quota-tier:free'])),'free_promo');self.assertIsNone(offline_core_lane(cert(['quota:ai_core','quota-tier:plus','quota-tier:free'])));self.assertIsNone(offline_core_lane('invalid'))
  self.assertEqual(offline_report_state(10,3,7),(7,False));self.assertEqual(offline_report_state(10,7,7),(7,False));self.assertEqual(offline_report_state(10,7,3),(7,True))

class GatewayIssue(unittest.TestCase):
 def test_actual_gateway_issue_and_reuse_of_validated_schema(self):
  from test_m35b_reuse import Gateway
  from cwic.tutor_rules_r181 import validated_response
  from unittest.mock import Mock,patch
  from contextlib import nullcontext
  import sys,uuid
  g=Gateway();g.setUp();d={**DATA,'question':'Give 1 arithmetic practice question for course MTH 101','mode':'auto'};ctx=context_label('MTH 101','Mathematics');w=('record',1,'a'*64);g.context.return_value=(ctx,w)
  result=validated_response({'done':True,'done_reason':'stop','response':json.dumps({'mode':'practice','content':RESULT['practice_items']})},'auto',plus=True,question=d['question']);result.update(evidence='',source_sha256=None,source_kind='general_knowledge',verified=False,generated=True)
  self.assertTrue(eligible_result(result,d['question']))
  g.env.update(admission=Mock(return_value=nullcontext('fence')),scope=Mock(return_value=nullcontext()),verify_installed=Mock(),model_attempt=lambda:nullcontext(),SafetyRejected=RuntimeError)
  g.mods['cwic.academic_generation_r90'].generate_general=Mock(return_value=result)
  g.env['configured_policy']=lambda:{**POLICY}
  g.quota.private_deletion_revision.return_value=7
  def issue_current(account,lane,request_id,payload,*,origin,policy,result,check,context,witness,privacy_revision):
   check();return issue(SECRET,binding(account,'e',origin,lane,policy,payload,context=context,witness=witness,privacy_revision=privacy_revision),request_id,result,NOW)
  g.quota.issue_reuse_receipt=Mock(side_effect=issue_current)
  with patch.dict(sys.modules,g.mods):
   fresh=g.run('a',lambda:True,d,origin='chat',request_id=ID)
   self.assertIn('reuse_receipt',fresh);g.quota.issue_reuse_receipt.assert_called_once();g.env['admission'].assert_called_once()
   def verify_current(account,lane,request_id,payload,*,origin,policy,token,check,context,witness,privacy_revision):
    check();verify(SECRET,binding(account,'e',origin,lane,policy,payload,context=context,witness=witness,privacy_revision=privacy_revision),token,NOW);return token
   g.quota.reuse_core.side_effect=verify_current
   r=g.run('a',lambda:True,d,origin='chat',request_id=str(uuid.uuid4()),reuse_receipt=fresh['reuse_receipt']);self.assertTrue(r['reuse_approved']);g.env['admission'].assert_called_once()
   self.assertEqual(g.quota.issue_reuse_receipt.call_args.kwargs['privacy_revision'],7);self.assertEqual(g.quota.reuse_core.call_args.kwargs['privacy_revision'],7)
   g.quota.private_deletion_revision.return_value=8
   with self.assertRaises(ValueError):g.run('a',lambda:True,d,origin='chat',request_id=str(uuid.uuid4()),reuse_receipt=fresh['reuse_receipt'])
   g.quota.private_deletion_revision.return_value=7
   g.context.return_value=(ctx,('record',2,'a'*64))
   with self.assertRaises(ValueError):g.run('a',lambda:True,d,origin='chat',request_id=str(uuid.uuid4()),reuse_receipt=fresh['reuse_receipt'])
