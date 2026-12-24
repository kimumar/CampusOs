import json,unittest
from datetime import datetime,timedelta,timezone
from accounts.settlement_evidence_m01 import paystack_bank_matches
from .opportunity_rules054 import assess
from .structured_opportunities_m04 import same_page_detail

class ReleaseClosureRules(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,6,tzinfo=timezone.utc)
        self.base='https://university.example/award';self.hosts={'university.example'};self.title='University Student Research Scholarship'
    def page(self,desc=None,url=None,extra='',other=None):
        node={'@type':'Grant','url':url or self.base,'name':self.title,'description':desc or 'Applications are open to Nigerian university students.\nApplication deadline: 2027-03-01'}
        if other:node={'@graph':[node,other]}
        return (extra+'<script type="application/ld+json">'+json.dumps(node)+'</script>').encode()
    def test_exact_structured_detail(self):
        r=assess(self.page(),self.title,self.now,official_url=self.base,hosts=self.hosts)
        self.assertEqual(r['status'],'confirmed');self.assertIn('Nigerian',r['eligibility_excerpt'])
    def test_foreign_or_other_page_not_confirmed(self):
        for url in ('https://evil.example/award','https://university.example/other'):
            self.assertEqual(assess(self.page(url=url),self.title,self.now,official_url=self.base,hosts=self.hosts)['status'],'review')
    def test_visible_restriction_or_fee_wins(self):
        for extra in ('<p>Applications are closed</p>','<p>Application fee is required</p>','<p>Nigerian students are not eligible.</p>'):
            self.assertEqual(assess(self.page(extra=extra),self.title,self.now,official_url=self.base,hosts=self.hosts)['status'],'review')
    def test_ambiguous_structured_detail(self):
        other={'@type':'Grant','url':self.base,'name':self.title,'description':'Applications are closed. No further applications accepted.'}
        self.assertFalse(same_page_detail(self.page(other=other),self.base,self.hosts,self.title))
    def test_no_inferred_region_or_deadline(self):
        raw=self.page(desc='Scholarship for international students.\nApplication deadline: 2027-03-01')
        self.assertEqual(assess(raw,self.title,self.now,official_url=self.base,hosts=self.hosts)['status'],'review')
    def test_settlement_exact(self):
        t=self.now;a=dict(gross=100000,fee=1500,net=97500,deduction=1000,allocated_gross=100000,allocated_deduction=1000,bank_credit=97500,payment_gross=30000,payment_verified_at=t-timedelta(days=2),settled_at=t-timedelta(days=1),bank_at=t,now=t,reference_matches=True)
        self.assertTrue(paystack_bank_matches(**a))
        for change in ({'allocated_gross':99000},{'allocated_deduction':0},{'bank_credit':98000},{'settled_at':t+timedelta(days=1)},{'payment_gross':True},{'reference_matches':False}):self.assertFalse(paystack_bank_matches(**(a|change)))
