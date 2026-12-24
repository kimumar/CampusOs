"""Portable R187 contracts. Synthetic transport only, never live model acceptance."""
import base64,hashlib,io,json,unittest
from unittest.mock import patch
from cwic.adaptive_progress_r187 import progression,request_context
from cwic.vision_rules_r187 import sanitize,request,bound_transport
from cwic.vision_generation_r187 import accepted_vision,generate_image
from cwic.geometry_r187 import plot
from cwic.visual_rules_r180 import render_svg
from cwic.replacement_benchmark_r187 import payload,synthetic_image
from cwic.model_identity_r180 import MODEL
from accounts.support_optional_r187 import checked_answer,reference
from PIL import Image,PngImagePlugin

class R187(unittest.TestCase):
    def test_adaptive_bounded_and_consent(self):
        self.assertEqual(progression(['confident']*3)['suggested_difficulty'],'extend')
        self.assertEqual(progression(['confident','again'])['suggested_difficulty'],'foundation')
        self.assertEqual(progression(['confident'])['suggested_difficulty'],'reinforce')
        for x in ([],['again']*9,['grade A'],['again',{}]):
            with self.assertRaises(ValueError):progression(x)
        data={'progression':['again'],'mode':'assess','excerpt':'','consent':True}
        self.assertEqual(request_context(data,plus=True),progression(['again']))
        for change in ({'consent':False},{'excerpt':'Private record'},{'mode':'explain'}):
            with self.assertRaises(PermissionError):request_context({**data,**change},plus=True)
        with self.assertRaises(PermissionError):request_context(data,plus=False)
    def test_image_normalization_and_grant(self):
        src=Image.new('RGBA',(700,350),(255,0,0,127));f=io.BytesIO();src.save(f,format='PNG');s=base64.b64encode(f.getvalue()).decode()
        data={'image':s,'question':'Explain the picture','mode':'explain_image','consent':True}
        with self.assertRaises(PermissionError):request(data,plus=False)
        with self.assertRaises(ValueError):request({**data,'consent':False},plus=True)
        q,m,img=request(data,plus=True);self.assertEqual((q,m),(data['question'],data['mode']))
        with Image.open(io.BytesIO(img)) as im:self.assertEqual(im.size,(512,256));self.assertEqual(im.mode,'RGB');self.assertNotIn('exif',im.info)
        digest=hashlib.sha256(img).hexdigest();body={'images':[base64.b64encode(img).decode()]};bound_transport(body,digest)
        for invalid in ({'images':[]},{'images':[s]},{'images':body['images']*2}):
            with self.assertRaises(ValueError):bound_transport(invalid,digest)
        with self.assertRaises(ValueError):bound_transport(body,'0'*64)
        self.assertFalse(accepted_vision(None))
    def test_image_bounds_metadata_and_malformed(self):
        for size in ((2049,20),(1500,1500),(10,10)):
            f=io.BytesIO();Image.new('RGB',size).save(f,format='PNG')
            with self.assertRaises(ValueError):sanitize(base64.b64encode(f.getvalue()).decode())
        f=io.BytesIO();meta=PngImagePlugin.PngInfo();meta.add_text('large','text',zip=True);Image.new('RGB',(20,20)).save(f,format='PNG',pnginfo=meta)
        with self.assertRaises(ValueError):sanitize(base64.b64encode(f.getvalue()).decode())
        with self.assertRaises(ValueError):sanitize('not base64')
    def test_geometry(self):
        data={'operation':'plot','family':'linear','coefficients':[1,0],'x_min':-10,'x_max':10,'y_min':-2,'y_max':2}
        result=plot(data);self.assertTrue(any(x['color']=='blue' for x in result['objects']));self.assertLessEqual(len(result['objects']),128);self.assertIn('<svg',render_svg(result))
        for change in ({'coefficients':[float('inf'),0]},{'family':'exec'},{'x_max':-10},{'family':'sine','coefficients':[1,10000,0]}):
            with self.assertRaises(ValueError):plot({**data,**change})
    def test_support_is_vetted_reference_only(self):
        excerpt,_=reference('report');answer=excerpt.split('. ')[0]+'.'
        self.assertIn(answer,checked_answer('report',{'answer':answer}))
        with self.assertRaises(ValueError):checked_answer('report',{'answer':'Send your private password.'})
        with self.assertRaises(ValueError):reference('gigs')
    def test_benchmark_only_approved_model_and_fixed_image(self):
        body={'model':MODEL,'system':'educational synthetic fixture','prompt':'triangle','stream':False,'format':'json','keep_alive':'30s','options':{'num_ctx':4096,'num_predict':32,'temperature':0}}
        self.assertIs(json.loads(payload(json.dumps(body)))['think'],False)
        fixed=[base64.b64encode(synthetic_image()).decode()];self.assertEqual(json.loads(payload(json.dumps({**body,'images':fixed})))['images'],fixed)
        for changes in ({'model':'retired:q4'},{'think':True},{'images':['different']},{'options':{'num_ctx':5000,'num_predict':32,'temperature':0}}):
            with self.assertRaises(ValueError):payload(json.dumps({**body,**changes}))
    def test_vision_rejects_unapproved_model_before_transport(self):
        with self.assertRaises(ValueError):generate_image('retired','What?', 'explain_image',synthetic_image(),connection=lambda *a,**k:self.fail('transport reached'))
