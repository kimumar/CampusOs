"""Pure allocation and fail-closed gate tests; no provider traffic."""
import unittest
from accounts.opay_grouped_rules_r350 import normalize,require_allocation,GROUPED_SETTLEMENT_CONTRACT_ACCEPTED

class GroupRules(unittest.TestCase):
    def setUp(self):
        self.a={'campaign':'a'*32,'order':'123','paid_at':'2026-12-16T10:00:00+01:00','gross_total':1000,'fee_total':17,'gross':400,'fee':6}
        self.b={**self.a,'campaign':'b'*32,'order':'124','gross':500,'fee':8}
        self.d='d'*64;self.e='e'*64
    def n(self,items=None,net=886,request=None):
        return normalize({'digest':self.d,'items':items if items is not None else [self.b,self.a]},self.e,request if request is not None else [(self.a['campaign'],400),(self.b['campaign'],500)],net)
    def test_exact_grouping_and_canonical_date(self):
        result=self.n()
        self.assertEqual(result['items'][0]['paid_at'],'2026-12-16T09:00:00+00:00')
        self.assertEqual(result,self.n(result['items']))
        for item in result['items']:require_allocation(item,0,item['gross'],item['fee'])
    def test_duplicate_and_other_amounts_rejected(self):
        for items in ([self.a,self.a],[self.a,{**self.b,'order':self.a['order']}],[self.a,{**self.b,'gross':True}],[self.a,{**self.b,'fee_total':5000}],[self.a,{**self.b,'paid_at':'2026-12-16T10:00:00'}],[self.a,{**self.b,'extra':1}]):
            with self.subTest(items=items),self.assertRaises(ValueError):self.n(items)
        with self.assertRaises(ValueError):self.n(net=885)
        with self.assertRaises(ValueError):self.n(net=-886)
        with self.assertRaises(ValueError):self.n(request=[('a'*32,400)])
    def test_separate_evidence_and_excess_prior_denied(self):
        with self.assertRaises(ValueError):normalize({'digest':self.d,'items':[self.a]},self.d,[('a'*32,400)],394)
        with self.assertRaises(ValueError):require_allocation(self.a,0,400,7)
        with self.assertRaises(ValueError):require_allocation(self.a,700,400,6)
        require_allocation({**self.a,'gross':600,'fee':11},400,600,11)
    def test_sponsorship_and_commercial_share_exact_net(self):
        sponsor={k:v for k,v in self.b.items() if k!='campaign'}
        sponsor['agreement']=7
        report=self.n([sponsor,self.a],request=[(self.a['campaign'],400)])
        self.assertEqual(report['items'][1]['agreement'],7)
        for bad in ({**sponsor,'agreement':True},{**sponsor,'order':self.a['order']},{**sponsor,'campaign':'b'*32}):
            with self.assertRaises(ValueError):self.n([self.a,bad],request=[(self.a['campaign'],400)])
        with self.assertRaises(ValueError):self.n([self.a,sponsor],net=887,request=[(self.a['campaign'],400)])
        self.assertEqual(self.n([sponsor],net=492,request=[])['items'][0]['agreement'],7)
    def test_unaccepted_external_contract(self):
        self.assertIs(GROUPED_SETTLEMENT_CONTRACT_ACCEPTED,False)
if __name__=='__main__':unittest.main()
