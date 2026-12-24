import json,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from cwic.visual_rules_r180 import validate,render_svg
from cwic.tutor_rules_r181 import validated_response
F=Path(__file__).parent/'fixtures/safe_visual_r323.json'
class VisualContractR323(unittest.TestCase):
 def test_shared_safety_contract(self):
  for row in json.loads(F.read_text()):
   with self.subTest(name=row['name']):
    spec=row['spec'];raw={'done':True,'done_reason':'stop','response':json.dumps(spec)}
    if row['valid']:
     self.assertEqual(validate(spec),spec)
     self.assertEqual(validated_response(raw,'visual',plus=True)['drawing'],spec)
     root=ET.fromstring(render_svg(spec));self.assertTrue(all(e.tag.split('}')[-1] in ('svg','title','desc','text','circle') for e in root.iter()))
     self.assertIn('𝑥² + α & β',[e.text for e in root.iter()])
    else:
     for f in (validate,render_svg,lambda x:validated_response(raw,'visual',plus=True)):
      with self.assertRaises(ValueError):f(spec)
    with self.assertRaises(ValueError):validated_response(raw,'visual',plus=False)
 def test_lone_surrogates(self):
  for cp in (0xd800,0xdc00):
   spec=json.loads(F.read_text())[0]["spec"];spec["objects"][0]["text"]=chr(cp)
   with self.assertRaises(ValueError):validate(spec)
 def test_duplicate_json_and_auto_mode(self):
  raw={'done':True,'done_reason':'stop','response':'{"version":1,"version":1}'}
  with self.assertRaises(ValueError):validated_response(raw,'visual',plus=True)
  spec=json.loads(F.read_text())[0]['spec'];raw['response']=json.dumps({'mode':'visual','content':spec})
  self.assertEqual(validated_response(raw,'auto',plus=True)['drawing'],spec)
  with self.assertRaises(ValueError):validated_response(raw,'auto',plus=False)
if __name__=='__main__':unittest.main()
