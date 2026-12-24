import unittest
from accounts.executive_action_rules_r176 import validate,digest
from cwic.rep_rules_r178 import eligible_grants

class R178Rules(unittest.TestCase):
    def test_campaign_plan(self):
        p={'draft_id':'a'*32,'package_id':'b'*32,'starts_at':'2027-01-01T00:00:00Z','ends_at':'2027-01-05T00:00:00Z','university_ids':[2,1,2],'university_ad':True}
        self.assertEqual(validate('campaign_plan',p)['university_ids'],[1,2])
        for patch in ({'draft_id':'../x'},{'package_id':False},{'university_ids':[True]},{'university_ad':1},{'starts_at':'2027-01-05T00:00:00Z'},{'ends_at':'2027-01-05'},{'publish':True}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate('campaign_plan',{**p,**patch})
    def test_package_boundaries(self):
        p={'id':'','title':'Example','kind':'event','placement':'events','amount_kobo':700000,'days':5,'frequency':1,'enabled':False}
        self.assertEqual(validate('campaign_package',p),p)
        for patch in ({'frequency':11},{'amount_kobo':True},{'days':0},{'placement':'home'},{'enabled':0},{'id':'A'*32}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate('campaign_package',{**p,**patch})
    def test_category_and_publication(self):
        self.assertEqual(validate('campaign_category',{'kind':'event','enabled':False}),{'kind':'event','enabled':False})
        self.assertEqual(validate('listing_publish',{'id':'a'*32})['id'],'a'*32)
        for action,raw in [('campaign_category',{'kind':'event','enabled':'yes'}),('listing_publish',{'id':'a'*32,'paid':True}),('listing_publish',{'id':'../x'})]:
            with self.assertRaises(ValueError):validate(action,raw)
    def test_class_limit(self):
        p=(1,'a','principal');d=(2,'b','delegate');e=(3,'c','delegate')
        self.assertEqual(eligible_grants([p,d,e]),[1,2,3]);self.assertEqual(eligible_grants([p]),[1]);self.assertEqual(eligible_grants([d]),[])
        for rows in ([p,d,e,(4,'d','delegate')],[p,(2,'b','principal')],[p,(2,'a','delegate')],[p,(1,'b','delegate')],[p,(2,'b','legacy')]):self.assertEqual(eligible_grants(rows),[])
    def test_confirmation_digest(self):
        a={'id':'a'*32};self.assertNotEqual(digest(a),digest({'id':'b'*32}));self.assertNotEqual(digest({'revision':1}),digest({'revision':2}))
