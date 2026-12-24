"""Shared delivery option validation and exact complete-set delta contract."""
import unittest
from test_m52a_r302 import synthetic,NOW
from cwic.academic_distribution_r301 import delivery_options,project,partition_response
from cwic.academic_knowledge_r300 import digest
class KnowledgeDelta(unittest.TestCase):
 def test_full_and_unchanged(self):
  self.assertEqual(delivery_options({}),dict(known=None,manifest=False,part=None,set_digest=None))
  self.assertFalse(delivery_options({'manifest':'1'})['manifest'])
  self.assertTrue(delivery_options({'manifest':'1','known':'a'*64})['manifest'])
 def test_reject_invalid_options(self):
  for params in [{'manifest':'0'},{'part':'0'},{'part':'01','set_digest':'a'*64},{'part':'16','set_digest':'a'*64},{'part':'0','set_digest':'x'},{'part':'0','set_digest':'a'*64,'known':'b'*64},{'part':'0','set_digest':'a'*64,'manifest':'1'},{'set_digest':'a'*64}]:
   with self.subTest(params=params),self.assertRaises(ValueError):delivery_options(params)
 def test_actual_fragments(self):
  g,row=synthetic(0);bundle={**project({0:g},[row],NOW,expanded=True),'account':'a','epoch':'e','paid':False,'certificate':'synthetic'}
  opts=delivery_options({'manifest':'1','known':'a'*64});opts.pop('known');manifest=partition_response(bundle,**opts);fragments=[]
  for desc in manifest['partition_manifest']:
   opts=delivery_options({'part':str(desc['index']),'set_digest':bundle['digest']});opts.pop('known');part=partition_response(bundle,**opts)
   self.assertEqual(digest(part['fragment'].encode()),desc['digest']);self.assertNotIn('certificate',part);fragments.append(part['fragment'])
  self.assertEqual('{"partitions":['+','.join(fragments)+'],"schema":2}',bundle['payload'])
  self.assertEqual(manifest['certificate'],'synthetic')
 def test_stale_set_rejected(self):
  g,row=synthetic(0);bundle=project({0:g},[row],NOW,expanded=True);opts=delivery_options({'part':'0','set_digest':'0'*64});opts.pop('known')
  with self.assertRaises(PermissionError):partition_response(bundle,**opts)
if __name__=='__main__':unittest.main()
