"""Portable behavioral checks for the approved two-AI architecture.
No model calls, student data, production activation or paid services.
"""
import json, unittest
from unittest.mock import patch
from cwic.academic_compute_r188 import evaluate, ComputeError
from cwic.academic_generation_r90 import validate_output, LocalModelConnection
from cwic.grounded_draft_r130 import constrain_draft
from cwic.chat_router_r161 import route
from cwic.model_identity_r180 import MODEL
from cwic.model_policy_r99 import configured_policy
from cwic.inference_gateway_r136 import AdmissionDenied

class ArchitectureCompliance(unittest.TestCase):
    def test_calculation_delegates_to_library(self):
        import numexpr
        with patch.object(numexpr,'evaluate',wraps=numexpr.evaluate) as library:
            self.assertEqual(evaluate('2+3*4'),14)
            self.assertEqual(library.call_count,1)
            for value in ('open(1)','().__class__','[1,2]','__import__(1)','(lambda: 1)()'):
                with self.assertRaises(ComputeError):evaluate(value)
            self.assertEqual(library.call_count,1)
    def test_new_subject_not_feature_command(self):
        for question in ('Explain opportunity cost','Explain memory recall','Explain assignment operators in Python','Explain the Rankine cycle','Describe a semiconductor junction','Derive the ideal gas law','Explain photosynthesis'):
            with self.subTest(question=question):
                result=route(question);self.assertTrue(result.get('academic_generation'));self.assertNotIn('tool',result)
        self.assertEqual(route('show my withdrawal status')['tool'],'finance.withdrawals.read')
        self.assertNotIn('tool',route('withdraw money'))
    def test_grounded_model_selects_formula_without_subject_catalogue(self):
        def response(evidence,question,expression,unit=''):
            raw={'done':True,'done_reason':'stop','response':json.dumps({'answer':'Calculation','evidence':evidence,'practice_question':'','calculation':{'expression':expression,'unit':unit}})}
            return constrain_draft(validate_output(raw,evidence,'explain'),evidence,question,'explain')
        for evidence,question,expr,unit,want in (
            ('The sample has mass 50 grams and volume 10 cubic centimetres. Density equals mass divided by volume.','Find density','50/10','g/cm³','5'),
            ('A force of 12 newtons acts over a displacement of 7 metres along its direction. Work is force multiplied by displacement.','Find work','12*7','J','84'),
            ('The firm has revenue of 230 naira and expenses of 80 naira. Profit is revenue less expenses.','Calculate profit','230-80','NGN','150')):
            result=response(evidence,question,expr,unit)
            self.assertFalse(result['verified']);self.assertIn(' = '+want,result['answer']);self.assertIn('not verified',result['answer']);self.assertEqual(result['evidence'],evidence)
        evidence='A force of 12 newtons acts over a displacement of 7 metres. Work is force multiplied by displacement.'
        for expr in ('12*9','12*7+100','__import__(12)','12/0'):
            with self.subTest(expr=expr),self.assertRaises(ValueError):response(evidence,'Find work',expr)
    def test_model_transport_is_exclusive_and_suspended(self):
        self.assertEqual(MODEL,'qwen3.5:4b-q4_K_M')
        with patch.dict('os.environ',{'CW_ACADEMIC_LOCAL_AI_R90':'1','CW_ACADEMIC_LOCAL_REVIEW_R127':'legacy.json'}):self.assertIsNone(configured_policy())
        conn=LocalModelConnection('127.0.0.1',11434,timeout=1)
        with patch('http.client.HTTPConnection.request') as transport:
            for body in ({'model':'qwen2.5:0.5b'},{'model':MODEL,'think':True}):
                with self.assertRaises(AdmissionDenied):conn.request('POST','/api/generate',json.dumps(body))
            transport.assert_not_called()
        conn.close()

    def test_root_controlled_replacement_evidence(self):
        import hashlib,sys,types
        from datetime import timedelta
        from test_m15_r127 import benchmark,NOW
        from cwic import release_gate056 as release
        from cwic.model_policy_r99 import replacement_policy
        from cwic.replacement_acceptance_r187 import CHECKS,GENERAL,LICENSE
        from cwic.model_identity_r180 import PUBLISHED_MANIFEST_PREFIX
        from accounts.ai_transition_rules_r177 import DEFAULT,validate,require_transport
        sha='a'*64;commit='b'*40
        identity={'model':MODEL,'license':LICENSE,'activation':False,'manifest_sha256':PUBLISHED_MANIFEST_PREFIX.ljust(64,'a'),'runtime_sha256':sha,'staging_receipt_sha256':sha,'runtime_version':'0.40.21'}
        from cwic.tutor_rules_r181 import validated_response
        from cwic.career_ai_rules_r139 import safe_daily_seconds
        def raw(content):return {'done':True,'done_reason':'stop','response':json.dumps(content)}
        practice=[{'kind':'definition','question':'Define a term','answer':'Synthetic answer','options':[]}]
        drawing={'version':1,'title':'Synthetic triangle','width':100,'height':100,'objects':[{'kind':'line','color':'ink','x1':1,'y1':1,'x2':90,'y2':90}]}
        contents=[{'answer':'Synthetic response'},practice,{'feedback':'Review your attempt','hint':'Multiply','correction':'Eight','next_question':'Try another question','difficulty':'reinforce','calculation':'2*4'},drawing,practice]
        # Every added synthetic teaching fixture must have a corresponding replay row.
        contents += [{'answer':'Synthetic theory response','example':'Synthetic example'} for _ in GENERAL[len(contents):]]
        report={**benchmark(sha),'schema':4,'model':MODEL,'identity':identity,'activation':False,'operator_network_isolation_attested':True,'general_probes':[{'fixture':i,'mode':m,'plus':p,'seconds':1.0,'valid':True,'raw':raw(c),'draft':{**validated_response(raw(c),m,plus=p,question=q),'generated':True,'verified':False,'source_kind':'general_knowledge','evidence':'','source_sha256':None}} for i,((m,p,q),c) in enumerate(zip(GENERAL,contents),1)]}
        from cwic.replacement_benchmark_r187 import VISION_FIXTURES,synthetic_image
        from cwic.vision_rules_r187 import vision_draft
        import hashlib
        report['vision_probes']=[]
        for i,(m,q,case,reason) in enumerate(VISION_FIXTURES,1):
            r=raw({'clarification':reason} if reason else drawing if m=='reconstruct_image' else {'answer':'Synthetic description'})
            report['vision_probes'].append({'fixture':i,'mode':m,'image_sha256':hashlib.sha256(synthetic_image(case)).hexdigest(),'seconds':1.0,'valid':True,'raw':r,'draft':vision_draft(r,m,q)})
        encode=lambda v:json.dumps(v).encode();hash_bytes=lambda v:hashlib.sha256(v).hexdigest()
        owner={'schema':4,'model':MODEL,'benchmark_sha256':hash_bytes(encode(report)),**{k:identity[k] for k in ('manifest_sha256','runtime_sha256','staging_receipt_sha256')},'reviewed_at':NOW.isoformat(),'expires_at':(NOW+timedelta(days=1)).isoformat(),'checks':dict.fromkeys(CHECKS,True),'monthly_infrastructure_kobo':400000,'vision_verified':False,'per_minute':2,'per_day':15,'measurements':{'peak_ram_bytes':100,'host_ram_bytes':200,'peak_cpu_percent':40,'p95_latency_seconds':1.0,'model_disk_bytes':500,'monthly_incremental_cost_kobo':0,'safe_daily_seconds':500}}
        files={'model-identity.json':encode(identity),'model-benchmark.json':encode(report),'model-review.json':encode(owner)}
        def bind():
            files['model-activation.json']=encode({'schema':1,'commit':commit,'model':MODEL,'owner_authorized':True,**{k+'_sha256':hash_bytes(files['model-'+k+'.json']) for k in ('identity','benchmark','review')}})
        bind()
        transition=types.ModuleType('accounts.ai_transition_r177');config={**DEFAULT,'generation_enabled':True};transition.current=lambda:(7,config)
        with patch.dict('os.environ',{'CW_ACADEMIC_LOCAL_AI_R90':'auto','CW_RELEASE_CANDIDATE_SHA':commit}),patch.object(release,'trusted_directory'),patch.object(release,'trusted_read',side_effect=lambda path,limit:files[path.name]),patch.object(release,'production_blockers',return_value=[]) as blockers,patch.dict(sys.modules,{'accounts.ai_transition_r177':transition}):
            candidate=replacement_policy(NOW);self.assertIsNotNone(candidate);self.assertEqual(candidate['release_commit'],commit)
            self.assertEqual(candidate['evidence_sha256'],hash_bytes(files['model-review.json']))
            compute={'version':1,'owner_reviewed':True,'model_digest':candidate['digest'],'acceptance_sha256':candidate['evidence_sha256'],'safe_daily_seconds':500,'expires_at':owner['expires_at']}
            self.assertEqual(safe_daily_seconds(compute,candidate,NOW),500)
            with self.assertRaises(ValueError):safe_daily_seconds({**compute,'safe_daily_seconds':501},candidate,NOW)
            # Re-sign altered evidence to verify content replay, not merely file hashes.
            for field,alteration in [('general_probes',{'draft':{'answer':'forged'}}),('general_probes',{'seconds':0}),('general_probes',{'raw':raw({'answer':'wrong'})}),('vision_probes',{'draft':{'answer':'forged'}})]:
                modified={**report,field:[{**report[field][0],**alteration},*report[field][1:]]}
                files['model-benchmark.json']=encode(modified);files['model-review.json']=encode({**owner,'benchmark_sha256':hash_bytes(files['model-benchmark.json']),'vision_verified':field=='vision_probes'});bind()
                self.assertIsNone(replacement_policy(NOW))
            files['model-benchmark.json']=encode(report)
            for bad in ({'peak_ram_bytes':201},{'p95_latency_seconds':.5},{'safe_daily_seconds':86401}):
                files['model-review.json']=encode({**owner,'measurements':{**owner['measurements'],**bad}});bind();self.assertIsNone(replacement_policy(NOW))
            files['model-review.json']=encode({**owner,'vision_verified':True});bind();self.assertTrue(replacement_policy(NOW)['vision_verified'])
            files['model-review.json']=encode(owner);bind()

            self.assertIsNone(replacement_policy(NOW+timedelta(days=1)))
            self.assertEqual(configured_policy(NOW)['owner_policy_revision'],7)
            config['generation_enabled']=False;self.assertIsNone(configured_policy(NOW));config['generation_enabled']=True
            blockers.return_value=['blocked'];self.assertIsNone(replacement_policy(NOW));blockers.return_value=[]
            files['model-review.json']=encode({**owner,'monthly_infrastructure_kobo':500001});self.assertIsNone(replacement_policy(NOW));bind();self.assertIsNone(replacement_policy(NOW))
            files['model-review.json']=encode(owner);bind()
            with patch('cwic.model_policy_r99.replacement_policy',return_value=candidate):
                self.assertTrue(validate(config)['generation_enabled']);self.assertEqual(require_transport()['model'],MODEL)
                with self.assertRaises(ValueError):validate({**config,'image_understanding':True})
            with patch.dict('os.environ',{'CW_RELEASE_CANDIDATE_SHA':'c'*40}):self.assertIsNone(replacement_policy(NOW))

if __name__=='__main__':unittest.main()
