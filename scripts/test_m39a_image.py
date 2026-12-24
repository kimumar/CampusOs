"""M39A portable contracts and real gateway with synthetic transport."""
import base64,io,json,unittest
from PIL import Image,ImageDraw
from cwic.vision_rules_r187 import sanitize,quality_clarification,vision_draft,IMAGE_CLARIFICATIONS
from cwic.vision_generation_r187 import generate_image
from cwic.model_identity_r180 import MODEL
from cwic.replacement_benchmark_r187 import VISION_FIXTURES,synthetic_image
from cwic.semantic_safety_r131 import SafetyRejected
from scripts.test_m16_r131 import Moderator,response,verdict_response

def raw(data):return {'done':True,'done_reason':'stop','response':json.dumps(data)}
class ImageAcademic(unittest.TestCase):
 def test_quality_bounds(self):
  for size,contrast,expected in [((256,256),0,'low_quality'),((256,256),5,'low_quality'),((40,150),255,'low_quality'),((256,256),255,None)]:
   with self.subTest(size=size,contrast=contrast):
    im=Image.new('RGB',size,'white');ImageDraw.Draw(im).rectangle((0,0,size[0]//2,size[1]),fill=(255-contrast,)*3);f=io.BytesIO();im.save(f,'PNG');self.assertEqual(quality_clarification(sanitize(base64.b64encode(f.getvalue()).decode())),expected)
 def test_clarification_contract(self):
  for reason,text in IMAGE_CLARIFICATIONS.items():
   with self.subTest(reason=reason):
    draft=vision_draft(raw({'clarification':reason}),'explain_image','Explain the image');self.assertEqual(draft['answer'],text);self.assertEqual(draft['image_clarification'],reason);self.assertFalse(draft['verified']);self.assertTrue(draft['generated'])
 def test_invalid_or_contradictory_draft(self):
  for obj in ({'clarification':'guess'},{'clarification':'missing_dimensions','answer':'8 cm'},{'clarification':True},{'clarification':[]},{'answer':'a','confidence':100}):
   with self.subTest(obj=obj),self.assertRaises(ValueError):vision_draft(raw(obj),'explain_image','Explain image')
  for r in ({**raw({'clarification':'missing_dimensions'}),'done':False},{**raw({'clarification':'missing_dimensions'}),'done_reason':'length'},{**raw({}),'response':'{"clarification":"missing_dimensions","clarification":"cropped_content"}'}):
   with self.assertRaises(ValueError):vision_draft(r,'explain_image','Explain image')
 def test_real_generation_gateway_contract(self):
  for reason in ('unclear_handwriting','ambiguous_symbols','missing_dimensions','cropped_content','missing_context'):
   with self.subTest(reason=reason):
    calls=[];image=synthetic_image();q='Explain this academic image';conn=Moderator().connection([verdict_response('safe'),response({'clarification':reason}),verdict_response('safe')],calls)
    result=generate_image(MODEL,q,'explain_image',image,connection=conn)
    self.assertEqual(result['image_clarification'],reason);self.assertEqual(len(calls),3);self.assertEqual(calls[0]['images'],[base64.b64encode(image).decode()]);self.assertEqual(calls[1]['images'],calls[0]['images']);self.assertNotIn('images',calls[2]);self.assertEqual(json.loads(calls[1]['prompt']),{'question':q});self.assertIn('Never infer values',calls[1]['system']);self.assertFalse(result['verified']);self.assertEqual(json.loads(calls[2]['prompt'])['answer'],result['answer'])
 def test_safety_rejection_no_draft(self):
  calls=[];conn=Moderator().connection([verdict_response('uncertain')],calls)
  with self.assertRaises(SafetyRejected):generate_image(MODEL,'Explain this image','explain_image',synthetic_image(),connection=conn)
  self.assertEqual(len(calls),1)
 def test_revocation_no_transport(self):
  def check():raise PermissionError('Revoked')
  with self.assertRaises(PermissionError):generate_image(MODEL,'Explain this image','explain_image',synthetic_image(),check=check,connection=lambda *a,**k:self.fail('transport'))
 def test_calculation_is_not_image_verification(self):
  result=vision_draft(raw({'answer':'Example of multiplication.','calculation':'2*3'}),'explain_image','Explain the picture')
  self.assertIn('2*3 = 6',result['answer']);self.assertFalse(result['verified']);self.assertIn('does not verify image reading',result['notice'])
 def test_synthetic_fixture_scope(self):
  self.assertEqual(len(VISION_FIXTURES),5);self.assertEqual({r for _,_,_,r in VISION_FIXTURES if r},{'missing_dimensions','cropped_content','unclear_handwriting'});self.assertEqual(len({synthetic_image(c) for _,_,c,_ in VISION_FIXTURES}),4)
