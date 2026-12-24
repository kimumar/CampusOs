import unittest
from .remote_rules_r35 import content_text,EXTRA_CATEGORIES
from .report_rules_m12_r35 import campus_rows,combine_provider_totals
from .r12_rules import release_config

class RemoteRulesR35(unittest.TestCase):
    def test_text_is_bounded_to_known_slots(self):
        self.assertEqual(content_text({'academic':' Reviewed note '},{'academic'}),{'academic':'Reviewed note'})
        self.assertEqual(content_text({}, {'academic'}),{})
        for value in [{'unregistered':'text'}, {'academic':True}, {'academic':'\x00'}, {'academic':'a'*2001}, []]:
            with self.assertRaises(ValueError):content_text(value,{'academic'})
    def test_categories_are_explicit(self):
        config=dict(minimum_build=0,recommended_build=0,update_url='',disabled_notifications=list(EXTRA_CATEGORIES),retention_push_enabled=True,community_writes_enabled=True)
        self.assertEqual(set(release_config(config,EXTRA_CATEGORIES)['disabled_notifications']),EXTRA_CATEGORIES)
        for name in ('security','receipt','account_deletion','verification'):
            with self.assertRaises(ValueError):release_config({**config,'disabled_notifications':[name]},EXTRA_CATEGORIES)

class ReportingRulesR35(unittest.TestCase):
    def test_campus_totals_and_separate_provider_refunds(self):
        def row(uni,provider,gross,net,refund):
            return {'university':uni,'score':5,'metrics':{'verified_new_paid':1},'gross_collected_kobo':100,'conversion_review_count':1,'subscription_evidence':{provider:{'payments':1,'gross_kobo':gross,'bank_net_kobo':net,'recorded_refund_gross_kobo':refund}}}
        values=campus_rows([row(1,'google',70000,60000,0),row(1,'paystack',30000,29000,1000),row(1,'paystack',70000,68000,0),row(2,'google',100000,90000,100000)])
        self.assertEqual(values[0]['metrics']['verified_new_paid'],3)
        self.assertEqual(values[0]['score'],15);self.assertEqual(values[0]['conversion_review_count'],3)
        self.assertEqual(values[0]['subscription_evidence']['paystack'],{'payments':2,'gross_kobo':100000,'bank_net_kobo':97000,'recorded_refund_gross_kobo':1000})
        self.assertEqual(values[1]['subscription_evidence']['google']['recorded_refund_gross_kobo'],100000)
    def test_invalid_evidence_rejected(self):
        base={'payments':1,'gross_kobo':70000,'bank_net_kobo':60000,'recorded_refund_gross_kobo':0}
        for provider,changes in [('unknown',{}),('google',{'bank_net_kobo':70001}),('paystack',{'payments':True}),('google',{'recorded_refund_gross_kobo':70001})]:
            with self.assertRaises(ValueError):combine_provider_totals({}, {provider:{**base,**changes}})
