import hashlib,json,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from cwic.chat_delivery_m43b import frames,delivery,VERSION,HEADER,MAX_BYTES

class Delivery(unittest.TestCase):
 def test_frames_preserve_unicode_and_metadata(self):
  answer='α∑🧪\n'+('x'*1200)
  result={'answer':answer,'generated':False,'premium':True,'intent':'gigs','usage':{'remaining':3},'destination':'gigs'}
  rows=[json.loads(r) for r in frames(result)]
  self.assertEqual([r['seq'] for r in rows],list(range(len(rows))))
  self.assertEqual(''.join(r['text'] for r in rows[:-1]),answer)
  self.assertEqual(rows[-1]['sha256'],hashlib.sha256(answer.encode()).hexdigest())
  self.assertEqual(rows[-1]['result'],{k:v for k,v in result.items() if k!='answer'})
  self.assertEqual(result['answer'],answer)
 def test_generated_never_verified_by_transport(self):
  for marker in (None,True,1,'false'):
   with self.subTest(marker=marker),self.assertRaises(ValueError):frames({'answer':'x','generated':True,'verified':marker})
  result={'answer':'Draft','generated':True,'verified':False,'source_kind':'general_knowledge','evidence':''}
  self.assertIs(json.loads(frames(result)[-1])['result']['verified'],False)
 def test_missing_or_bad_answer(self):
  self.assertIsNone(frames({'reuse_approved':True}))
  for value in ('','x'*5001,None,42):
   with self.subTest(value=type(value)),self.assertRaises(ValueError):frames({'answer':value,'generated':False})
 def test_reject_oversize_and_nonfinite_metadata(self):
  for m in ('x'*MAX_BYTES,float('nan')):
   with self.assertRaises(ValueError):frames({'answer':'safe','generated':False,'metadata':m})
 def test_legacy_and_receipt_not_streamed(self):
  responder=Mock(return_value='json');auth=Mock(return_value=True)
  self.assertEqual(delivery(Mock(headers={}),{'answer':'x','generated':False},auth,responder),'json')
  self.assertEqual(delivery(Mock(headers={HEADER:VERSION}),{'reuse_approved':True},auth,responder),'json')
  self.assertEqual(responder.call_count,2);self.assertEqual(auth.call_count,2)
 def test_revocation_prevents_stream(self):
  responder=Mock();auth=Mock(return_value=False)
  with self.assertRaises(PermissionError):delivery(Mock(headers={HEADER:VERSION}),{'answer':'x','generated':False},auth,responder)
  responder.assert_not_called()
 def test_source_routes_use_existing_turn_and_only_opt_in(self):
  root=Path(__file__).resolve().parents[1]
  for name in ('backend/cwic/chat_api_r161.py','backend/accounts/chat_web_r161.py'):
   src=(root/name).read_text();self.assertIn('result=turn(',src);self.assertIn('delivery(request,result,authorize,',src)
  self.assertIn("'private, no-store'",(root/'backend/cwic/chat_delivery_m43b.py').read_text())
 def test_maximum_answer_bounded_parts(self):
  rows=frames({'answer':'🧪'*5000,'generated':False});self.assertEqual(len(rows),15);self.assertLess(sum(map(len,rows)),MAX_BYTES)
