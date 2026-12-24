"""M38B portable contracts; synthetic draft responses, not model accuracy."""
import json,unittest
from cwic.tier_rules_r180 import practice_items,practice_limit
from cwic.tutor_rules_r181 import validated_response,effective_mode,context_lookup,CONTEXT_HELP
from cwic.chat_router_r161 import route
from cwic.academic_generation_r90 import general_payload,generate_general,preflight_context,generate,INSUFFICIENT
from cwic.model_identity_r180 import MODEL
from scripts.test_m16_r131 import Moderator,response,verdict_response

def raw(x):return {'done':True,'done_reason':'stop','response':json.dumps(x)}
def checked(rows,q='Give me 20 practice questions on arithmetic',plus=True):return validated_response(raw(rows),'practice',plus=plus,question=q)
def item(q,a,kind='calculation',options=None):return {'kind':kind,'question':q,'answer':a,'options':options or []}
class PracticeM38B(unittest.TestCase):
 def test_compact_batch(self):
  rows=[['calculation',f'calculate {i}*2',str(i*2)] for i in range(1,21)]
  result=checked(rows);self.assertEqual(len(result['practice_items']),20);self.assertIn('Checked computation',result['answer']);self.assertEqual(effective_mode('Give me 20 practice questions on arithmetic','auto'),'practice')
  with self.assertRaises(ValueError):checked(rows+[['calculation','calculate 21*2','42']])
  with self.assertRaises(ValueError):checked(rows,'Give me 4 practice questions')
  self.assertEqual(practice_limit('Give me 99 questions',plus=True),20);self.assertEqual(practice_limit('Give me 20 questions',plus=False),3)
 def test_invalid_keys(self):
  for q,a in [('calculate 2*3','7'),('calculate 1/0','0'),('calculate sqrt(-1)^0','1'),('calculate force','5 N'),('calculate m*a where m=2 kg, a=3 m/s^2 in N','6 kg'),('solve x^2=4','2'),('solve x^2=4','-3,3'),('solve x^2+1=0','0'),('solve x=x','1')]:
   with self.subTest(q=q,a=a),self.assertRaises(ValueError):checked([item(q,a)])
 def test_valid_keys(self):
  for q,a in [('calculate 2*3','6'),('calculate m*a where m=2 kg, a=3 m/s^2 in N','6 N'),('solve x^2=4','2,-2'),('integrate x^2 from 0 to 3','9'),('mean of 1,2,3','2')]:
   with self.subTest(q=q,a=a):self.assertEqual(checked([item(q,a)])['practice_items'][0]['kind'],'calculation')
 def test_structural_ambiguity(self):
  for rows in [[item('Define energy','Work','recall'),item('define Energy?','Heat','recall')],[item('Refer to the diagram and identify X','X','theory')],[item('Define energy','Unknown','recall')],[item('Energy','Energy','recall')],[item('Which is correct?','a','elementary_mcq',['a','A'])]]:
   with self.subTest(rows=rows),self.assertRaises(ValueError):checked(rows)
 def test_free_bounds_and_draft_status(self):
  x=item('Name the photosynthetic pigment','chlorophyll','recall');self.assertIn('Draft answer',checked([x],plus=False)['answer'])
  for r in [item('calculate 2*3','6','recall'),item('Explain entropy','A draft','theory')]:
   with self.assertRaises(ValueError):checked([r],plus=False)
  with self.assertRaises(ValueError):checked([x]*4,plus=False)
 def test_clarification(self):
  for q in ['Give me 20 practice questions on MEE407','Quiz me on MEE 407','Explain the governing equation we used in MEE407','Quiz me on entropy using my notes']:
   r=route(q,plus=True);self.assertFalse(r.get('academic_generation'));self.assertEqual(r['typed_action']['kind'],'notes_find');self.assertIn('optional',r['text'])
  self.assertTrue(route('Explain entropy in course MEE407',plus=True)['academic_generation']);self.assertTrue(route('Explain photosynthesis')['academic_generation']);self.assertFalse(route('Quiz me on my documents').get('academic_generation'))
  for mode in ['auto','practice','explain','assess']:
   r=validated_response(raw({'clarification':'missing_context'}),mode,plus=True,question='Explain the equation');self.assertTrue(r['context_clarification']);self.assertEqual(r['answer'],CONTEXT_HELP);self.assertNotIn('practice_items',r)
  with self.assertRaises(ValueError):validated_response(raw({'clarification':'send credentials'}),'practice',plus=True,question='Explain energy')
 def test_one_draft_transport(self):
  q='Give me 20 practice questions on arithmetic';rows=[['calculation',f'calculate {i}*2',str(i*2)] for i in range(1,21)];calls=[]
  c=Moderator().connection([verdict_response('safe'),response(rows),verdict_response('safe')],calls)
  result=generate_general(MODEL,q,'auto',plus=True,connection=c)
  self.assertEqual(len(calls),3);self.assertEqual(len(result['practice_items']),20);self.assertFalse(result['verified']);self.assertEqual(calls[1]['options']['num_predict'],450)
  self.assertIn('up to 20',calls[1]['system']);self.assertIn('Checked computation',json.loads(calls[2]['prompt'])['answer'])
 def test_invalid_batch_withheld_without_retry(self):
  calls=[];c=Moderator().connection([verdict_response('safe'),response([item('calculate 2*3','9')]),verdict_response('safe')],calls)
  r=generate_general(MODEL,'Quiz me on arithmetic','auto',plus=True,connection=c)
  self.assertEqual(len(calls),3);self.assertTrue(r['context_clarification']);self.assertNotIn('practice_items',r);self.assertIn('withheld',r['answer']);self.assertNotIn('9',r['answer'])
 def test_grounded_insufficient(self):
  excerpt='Photosynthesis converts light energy into chemical energy.';calls=[]
  c=Moderator().connection([verdict_response('safe'),response({'answer':INSUFFICIENT,'evidence':excerpt,'practice_question':''}),verdict_response('safe')],calls)
  r=generate(MODEL,excerpt,'Quiz me on photosynthesis using the missing equation','practice',connection=c);self.assertEqual(len(calls),3);self.assertTrue(r['context_clarification']);self.assertEqual(r['practice_question'],'');self.assertEqual(r['evidence'],excerpt);self.assertFalse(r['verified'])
  from cwic.tier_rules_r180 import restrict_free_grounded
  self.assertEqual(restrict_free_grounded(r,'practice'),r)
 def test_context_budget(self):
  policy={'model':MODEL,'release_commit':'fixture','context_tokens':2048,'normal_tokens':128}
  stages=preflight_context(policy,'Give me 20 practice questions on arithmetic','auto','',plus=True)
  self.assertTrue(all(i+o<=2048 for _,i,o in stages))
if __name__=='__main__':unittest.main()
