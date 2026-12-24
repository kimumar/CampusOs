import unittest
from copy import deepcopy
from accounts.ai_transition_rules_r177 import DEFAULT,MODEL,validate,require_transport
from accounts.executive_action_rules_r176 import validate as action,digest
from accounts.promotion_config_rules_r177 import DEFAULT as PROMOTIONS
from accounts.staff_rules_r176 import staff_authorized
from accounts.registry_review_rules_r177 import validate_refresh

class TransitionPolicy(unittest.TestCase):
    def test_exclusive_model(self):
        self.assertEqual(validate(DEFAULT)['model'],MODEL)
        with self.assertRaises(ValueError):validate({**DEFAULT,'model':'qwen2.5:0.5b'})
    def test_suspended_lanes(self):
        for key in ('generation_enabled','visual_drawings','image_understanding'):
            with self.subTest(key=key),self.assertRaises(ValueError):validate({**DEFAULT,key:True})
        with self.assertRaises(ValueError):require_transport()
    def test_budget_bounds(self):
        for patch in ({'concurrency':2},{'loaded_models':2},{'memory_mib':4097},{'context_tokens':8192},{'normal_tokens':True},{'extended_tokens':32},{'context_tokens':512},{'budget_warning_pct':90}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate({**DEFAULT,**patch})
    def test_configuration_revision(self):
        edited={**DEFAULT,'normal_tokens':256}
        self.assertEqual(action('ai_transition',edited),edited)
        self.assertNotEqual(digest(DEFAULT),digest(edited))
    def test_promotions(self):
        self.assertEqual(action('internal_promotion',deepcopy(PROMOTIONS)),PROMOTIONS)
        bad=deepcopy(PROMOTIONS);bad['home']['enabled']=1
        with self.assertRaises(ValueError):action('internal_promotion',bad)
    def test_no_external_creative(self):
        bad=deepcopy(PROMOTIONS);bad['home']['url']='https://example.test'
        with self.assertRaises(ValueError):action('internal_promotion',bad)
    def test_no_privileged_staff(self):
        self.assertFalse(staff_authorized({'state':'accepted','access_enabled':True}))
    def test_no_arbitrary_scheduler(self):
        self.assertEqual(action('outer_worker',{'worker':'daily','operation':'pause'})['operation'],'pause')
        with self.assertRaises(ValueError):action('outer_worker',{'worker':'powershell','operation':'start'})
    def test_service_notice(self):
        r={'id':'maintenance','title':'Scheduled maintenance','body':'Read this notice','expires_at':'2027-01-01T00:00:00Z','withdraw':False}
        self.assertEqual(action('service_notice',r),r)
        with self.assertRaises(ValueError):action('service_notice',{**r,'url':'https://example.test'})
    def test_retry_bound(self):
        self.assertEqual(action('discovery_retry',{'source_id':1}),{'source_id':1})
        for value in (0,True,-1):
            with self.assertRaises(ValueError):action('discovery_retry',{'source_id':value})
    def test_registry_scope(self):
        row={'key':'ng-test-fixture','name':'Synthetic test record','abbreviation':'TEST','aliases':[],'state':'Lagos','ownership':'Federal','kind':'university','source':'https://www.nuc.edu.ng/','reviewed_on':'2026-12-12'}
        self.assertEqual(validate_refresh({'rows':[row]})['rows'][0],row)
        for patch in ({'ownership':'Private'},{'source':'https://nuc.edu.ng.example.test'},{'source':'http://nuc.edu.ng'},{'source':'https://user@nuc.edu.ng/'},{'key':'../bad'}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate_refresh({'rows':[{**row,**patch}]})
        with self.assertRaises(ValueError):validate_refresh({'rows':[row]*21})
