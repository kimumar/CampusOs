import unittest
from datetime import datetime, timedelta, timezone
from .commerce_closure_rules_m01 import (invoice_candidates, matched_invoice, contiguous_invoice, case_identity, next_cursor, switching_state, settlement_total, verify_bank_result)

class ClosureRules(unittest.TestCase):
    def row(self,code='INV_one',tx=123):
        return {'invoice_code':code,'transaction':tx,'domain':'live','paid':True,'amount':100000,'createdAt':'2026-12-01T00:00:00Z'}
    def test_older_invoice(self):
        r=self.row(); newer=self.row('INV_two',124); self.assertEqual(matched_invoice({'invoices':[r],'most_recent_invoice':newer},'INV_one',123),r)
    def test_duplicate_same_evidence(self):
        r=self.row();self.assertEqual(len(invoice_candidates({'invoices':[r],'most_recent_invoice':r})),1)
    def test_conflicting_identity(self):
        with self.assertRaises(ValueError):invoice_candidates({'invoices':[self.row(),self.row(tx=124)]})
    def test_wrong_amount(self):
        r=self.row();r['amount']=30000
        with self.assertRaises(ValueError):invoice_candidates({'invoices':[r]})
    def test_unpaid(self):
        r=self.row();r['paid']=False;self.assertEqual(invoice_candidates({'invoices':[r]}),[])
    def test_wrong_mode(self):
        r=self.row();r['domain']='test'
        with self.assertRaises(ValueError):invoice_candidates({'invoices':[r]})
    def test_contiguous(self):
        d=datetime(2026,12,1,tzinfo=timezone.utc); args=dict(paid=d,earliest=d,now=d+timedelta(days=5),paid_until=d,previous_end=d)
        self.assertTrue(contiguous_invoice(**args));args['paid_until']=d+timedelta(days=1);self.assertFalse(contiguous_invoice(**args))
    def test_case_digest(self):
        a=case_identity('google','unknown_purchase','secret-token');self.assertEqual(a,case_identity('google','unknown_purchase','secret-token'));self.assertNotIn('secret',str(a))
        with self.assertRaises(ValueError):case_identity('google','unknown_purchase','token',reference='bad / reference')
    def test_cursor(self):
        self.assertEqual(next_cursor('new','old'),'new');self.assertEqual(next_cursor(None,'old'),'')
        with self.assertRaises(ValueError):next_cursor('old','old')
    def test_switching_priority(self):
        self.assertEqual(switching_state(active=True,uncertain=True,open_reservation=True,settled_conflict=True),'review_conflict')
        self.assertEqual(switching_state(active=False,uncertain=False,open_reservation=False,settled_conflict=False),'eligible')
        self.assertEqual(switching_state(active=False,uncertain=True,open_reservation=False,settled_conflict=False),'review_provider')
    def test_exact_allocation(self):
        self.assertEqual(settlement_total([(1,85000),(2,25500)],110500),110500)
        for rows,amount in [([(1,85000),(1,85000)],170000),([(1,85000)],84000),([(True,1)],1),([],1)]:
            with self.subTest(rows=rows),self.assertRaises(ValueError):settlement_total(rows,amount)
    def test_bank_match(self):
        self.assertTrue(verify_bank_result({'account_number':'0123456789','account_name':'ADA  OKAFOR'},'0123456789','Ada Okafor'))
        with self.assertRaises(ValueError):verify_bank_result({'account_number':'0123456788','account_name':'Ada Okafor'},'0123456789','Ada Okafor')
        with self.assertRaises(ValueError):verify_bank_result({'account_number':'0123456789','account_name':'Other Name'},'0123456789','Ada Okafor')
