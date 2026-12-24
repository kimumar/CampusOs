import unittest
from collections import Counter
from cwic.institution_registry_rules_r174 import load_rows,reconcile,normalize
from accounts.business_acquisition_rules_m26a import university_ad_count_commission

class PublicRegistry(unittest.TestCase):
    def setUp(self):self.rows=load_rows()
    def test_canonical_public_counts(self):
        self.assertEqual(len(self.rows),241)
        self.assertEqual(Counter(r['kind'] for r in self.rows),{'university':146,'polytechnic':95})
        self.assertEqual(len(reconcile(self.rows,[])),241)
        self.assertTrue(all(r['source'].startswith('https://') and r['reviewed_on']=='2026-12-12' for r in self.rows))
    def test_existing_primary_key_retained(self):
        r=self.rows[0]
        plan=reconcile(self.rows,[{'id':77,'code':r['abbreviation'],'name':r['aliases'][0]}])
        self.assertEqual(plan[0][0],77)
        self.assertEqual(sum(pk is not None for pk,_ in plan),1)
    def test_ambiguous_conflict_denied(self):
        r=self.rows[0]
        with self.assertRaises(ValueError):reconcile(self.rows,[{'id':1,'code':r['abbreviation'],'name':r['name']},{'id':2,'code':r['key'],'name':r['aliases'][0]}])
    def test_no_duplicate_alias(self):
        a,b=self.rows[:2]
        with self.assertRaises(ValueError):reconcile([a,{**b,'aliases':[a['name']]}],[])
    def test_afit_dual_class(self):
        afit=[r for r in self.rows if normalize(r['abbreviation'])=='afit']
        self.assertEqual(len(afit),1)
        self.assertEqual(set(afit[0]['type_tags']),{'university','polytechnic'})
    def test_rename_aliases(self):
        aliases=[normalize(v) for r in self.rows for v in r['aliases']]
        self.assertIn(normalize('Lagos State Polytechnic'),aliases)
    def test_commission_schedule(self):
        self.assertEqual([university_ad_count_commission(700000,i)[0] for i in range(1,7)],[200000,175000,175000,175000,175000,0])
        self.assertEqual(university_ad_count_commission(900000,1)[0],200000)
