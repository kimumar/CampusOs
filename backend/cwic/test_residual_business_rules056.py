import unittest
from datetime import datetime,timedelta,timezone
from accounts.recovery_rules056 import page_rows
from .entitlement_reconcile_rules056 import tail_preview
from .governance_rules056 import can_withdraw

class ResidualBusinessRules056(unittest.TestCase):
    def test_page_lookahead_and_final(self):
        rows=[(i,{'id':str(i)}) for i in range(1,6)]
        data,cursor=page_rows(rows,max_rows=2)
        self.assertEqual(([r['id'] for r in data],cursor),(['1','2'],2))
        self.assertEqual(page_rows(rows[2:4],max_rows=2),([rows[2][1],rows[3][1]],None))
        self.assertEqual(page_rows([]),([],None))
    def test_byte_budget_does_not_skip(self):
        rows=[(1,{'x':'a'}),(2,{'x':'𐍈'*10})]
        self.assertEqual(page_rows(rows,max_bytes=20),([rows[0][1]],1))
        with self.assertRaises(ValueError):page_rows(rows[1:],max_bytes=20)
    def test_exact_tail_and_gap(self):
        a=datetime(2026,1,1,tzinfo=timezone.utc);b=a+timedelta(days=30);c=b+timedelta(days=90);d=c+timedelta(days=30)
        rows=[(a,b,100000,0),(b,c,300000,300000),(c,d,100000,100000)]
        self.assertEqual(tail_preview(d,rows),{'state':'fully_reversed_tail_for_review','boundary':b,'tail_count':2})
        self.assertEqual(tail_preview(c,rows)['state'],'stored_boundary_differs')
        rows[-1]=(c+timedelta(days=1),d,100000,100000)
        self.assertEqual(tail_preview(d,rows)['tail_count'],1)
    def test_partial_or_historical_reversal(self):
        a=datetime(2026,1,1,tzinfo=timezone.utc);b=a+timedelta(days=30);c=b+timedelta(days=90)
        self.assertEqual(tail_preview(c,[(a,b,100,100),(b,c,300,1)])['state'],'no_fully_reversed_tail')
        for rows in ([(None,b,100,100)],[(a,b,100,101)],[(a,c,300,300),(b,c,100,100)]):
            self.assertEqual(tail_preview(c,rows)['state'],'history_incomplete')
    def test_withdrawal_scope(self):
        self.assertTrue(can_withdraw('account_deletion','pending'))
        for kind,status in [('safeguarding','pending'),('copyright','pending'),('trial_identity_appeal','pending'),('appeal','reviewed'),('data_access','withdrawn'),([], 'pending')]:
            self.assertFalse(can_withdraw(kind,status))

    def test_linked_appeal_policy(self):
        from .governance_rules056 import can_link_appeal, valid_appeal_reference
        self.assertTrue(can_link_appeal('data_access','reviewed'))
        for kind,status in [('appeal','reviewed'),('trial_identity_appeal','reviewed'),('data_access','pending'),('data_access','withdrawn')]:
            self.assertFalse(can_link_appeal(kind,status))
        self.assertTrue(valid_appeal_reference('appeal',10))
        self.assertTrue(valid_appeal_reference('appeal',None))
        for kind,value in [('appeal',True),('appeal',0),('appeal','1'),('data_access',1)]:
            self.assertFalse(valid_appeal_reference(kind,value))
    def test_settlement_exact_allocation(self):
        from .entitlement_reconcile_rules056 import allocation_totals
        good=allocation_totals(10000,200,8800,1000,10000,1000)
        self.assertTrue(good['gross_balanced'] and good['payment_total_matches'] and good['deduction_total_matches'])
        bad=allocation_totals(10000,200,8800,1000,9000,500)
        self.assertEqual(bad['payment_difference_kobo'],1000)
        self.assertEqual(bad['deduction_difference_kobo'],500)
        with self.assertRaises(ValueError):allocation_totals(True,0,1,0,1,0)
    def test_direct_debit_evidence(self):
        from .entitlement_reconcile_rules056 import direct_debit_evidence
        a=datetime(2026,1,1,tzinfo=timezone.utc)
        lines=[('bank',0,100),('provider_clearing',100,0)]
        self.assertTrue(all(direct_debit_evidence(100,-100,a,a,lines).values()))
        bad=direct_debit_evidence(100,-99,a,a+timedelta(days=8),[])
        self.assertFalse(any(bad.values()))
