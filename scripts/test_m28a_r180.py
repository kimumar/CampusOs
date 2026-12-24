"""Portable bounded schema tests; not model quality, ORM or runtime acceptance."""
import unittest, json
from unittest.mock import patch
from copy import deepcopy
from cwic.tier_rules_r180 import practice_items,restrict_free_grounded
from cwic.visual_rules_r180 import validate,render_svg
from cwic import model_identity_r180 as model_identity
from cwic.model_identity_r180 import inspect_manifest, MODEL, PUBLISHED_MANIFEST_PREFIX, LAYERS
from accounts.support_rules_r180 import help_text,message
from accounts.supervision_rules_r179 import DEFAULT
from accounts.ai_transition_rules_r177 import require_transport

class Practice(unittest.TestCase):
    def item(self):return {'kind':'recall','question':'What is force?','answer':'A push or pull','options':[]}
    def test_basic(self):self.assertEqual(practice_items([self.item()],plus=False),[self.item()])
    def test_count(self):
        with self.assertRaises(ValueError):practice_items([self.item()]*4,plus=False)
        self.assertEqual(len(practice_items([self.item()]*4,plus=True)),4)
    def test_difficulty(self):
        for change in ({'kind':'theory'},{'question':'Derive the formula'},{'kind':[]},{'question':'Calculate the force'}):
            with self.subTest(change=change),self.assertRaises(ValueError):practice_items([{**self.item(),**change}],plus=False)
    def test_mcq(self):
        q={**self.item(),'kind':'elementary_mcq','options':['A push or pull','Light']}
        self.assertEqual(practice_items([q],plus=False),[q])
        with self.assertRaises(ValueError):practice_items([{**q,'options':['Light','Heat']}],plus=False)
    def test_grounded(self):
        self.assertEqual(restrict_free_grounded({'practice_question':'Define mass','answer':'Amount of matter'},'practice')['answer'],'Amount of matter')
        with self.assertRaises(ValueError):restrict_free_grounded({'practice_question':'Prove the theorem','answer':'Proof'},'practice')
class Visual(unittest.TestCase):
    def spec(self):return {'version':1,'title':'Timeline & law','width':100,'height':100,'objects':[{'kind':'text','x':10,'y':20,'text':'A & B','color':'ink'}]}
    def test_render(self):
        s=self.spec();self.assertEqual(validate(s),s);self.assertIn('A &amp; B',render_svg(s));self.assertNotIn('href=',render_svg(s))
    def test_unsafe(self):
        for change in ({'kind':'script'},{'text':'<script>'},{'text':'https://example.com'},{'color':'url(x)'},{'onload':'x'},{'x':10**400},{'x':float('nan')},{'x':True},{'y':101}):
            s=self.spec();s['objects'][0].update(change)
            with self.subTest(change=str(change)[:100]),self.assertRaises(ValueError):validate(s)
    def test_geometry(self):
        s=self.spec();s['objects']=[{'kind':'circle','x':5,'y':5,'radius':6,'color':'ink'}]
        with self.assertRaises(ValueError):validate(s)
    def test_complexity(self):
        s=self.spec();s['objects']*=129
        with self.assertRaises(ValueError):validate(s)
class Model(unittest.TestCase):
    def manifest(self):
        return {'schemaVersion':2,'config':{'mediaType':'application/vnd.docker.container.image.v1+json','digest':'a'*64,'size':100},'layers':[{'mediaType':kind,'digest':('b'*64 if i==0 else format(i,'064x')),'size':lo} for i,(kind,(_prefix,lo,hi)) in enumerate(LAYERS.items(),1)]}
    def sha(self, manifest):
        import hashlib
        return hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    def test_exact_review(self):
        manifest=self.manifest();sha=self.sha(manifest)
        with patch.object(model_identity,'PUBLISHED_MANIFEST_PREFIX',sha[:12]):
            self.assertEqual(MODEL,'qwen3.5:4b-q4_K_M');self.assertEqual(len(inspect_manifest(manifest,sha,sha)),6)
            with self.assertRaises(ValueError):inspect_manifest(manifest,sha,'f'*64)
    def test_changed_layer(self):
        manifest=self.manifest();sha=self.sha(manifest);changed=deepcopy(manifest);changed['layers'][0]['digest']='f'*64;changed_sha=self.sha(changed)
        with patch.object(model_identity,'PUBLISHED_MANIFEST_PREFIX',sha[:12]):
            with self.assertRaises(ValueError):inspect_manifest(changed,changed_sha,sha)
    def test_retired_2b_manifest_rejected(self):
        manifest=self.manifest();old='1e2d21a4f03a'+'0'*52
        with self.assertRaises(ValueError):inspect_manifest(manifest,old,old)
    def test_runtime_floor(self):
        from cwic.model_identity_r180 import validate_runtime_version
        self.assertEqual(validate_runtime_version('0.40.21'),'0.40.21')
        for version in ('0.12.1','0.40.14','latest'):
            with self.subTest(version=version),self.assertRaises(ValueError):validate_runtime_version(version)
    def test_transport(self):
        with self.assertRaises(ValueError):require_transport()
class Support(unittest.TestCase):
    def test_status(self):
        self.assertIn('currently has Plus',help_text('subscription',DEFAULT,{'paid_access':True}))
        self.assertIn('do not pay again',help_text('subscription',DEFAULT,{'paid_access':False}))
    def test_disabled(self):self.assertIsNone(help_text('bug',{**DEFAULT,'automated_help':False}))
    def test_no_academic_scope(self):
        self.assertIn('does not provide academic generation',help_text('ai_availability',DEFAULT))
        with self.assertRaises(ValueError):help_text('solve_math',DEFAULT)
    def test_message(self):
        self.assertEqual(message('  I need support  '),'I need support')
        for s in ('short','x'*1501,'invalid\x00 message'):
            with self.assertRaises(ValueError):message(s)
