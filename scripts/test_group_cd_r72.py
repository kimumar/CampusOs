"""Portable exact-accounting and adjudication regression; not native acceptance."""
import sys,unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.grouped_reversal_rules_r72 import parse,exact_parts,clearing,bank_debit
from accounts.campaign_settlement_rules_r67 import batch_lines
from accounts.campaign_provider_batch_r68 import normalize,match
from accounts.provider_deduction_rules_r72 import link
from accounts.ambassador_prize_rules_r68 import advance_lines
from accounts.group_d_rules_r72 import adjudication_history
from cwic.policy import balanced_posting

class GroupCD72(unittest.TestCase):
    def test_shared_bank_exact_clearing(self):
        allocations=[('direct',1000,10),('m15-a',2000,20),('m15-b',3000,30),('subscription',30000,300)]
        rows=[batch_lines(35640,allocations),clearing(advance_lines(1000,10)),clearing(advance_lines(2000,20)),clearing(advance_lines(3000,30)),[('provider_clearing',30000,0),('deferred_revenue',0,30000)],[('processing_expense',300,0),('provider_clearing',0,300)]]
        for lines in rows:balanced_posting(lines)
        self.assertEqual(sum(d-c for lines in rows for a,d,c in lines if a=='provider_clearing'),0)
        self.assertEqual(sum(d-c for lines in rows for a,d,c in lines if a=='bank'),35640)
        with self.assertRaises(ValueError):batch_lines(35639,allocations)
        with self.assertRaises(ValueError):batch_lines(35640,allocations+[allocations[0]])
    def test_cross_tranche_debit(self):
        parts=parse('2,250\n1,750');self.assertEqual(parts,[(1,750),(2,250)]);self.assertTrue(exact_parts(1000,parts,{1:750,2:350}))
        rows=[bank_debit(1000)]+[clearing([('deferred_revenue',n,0),('bank',0,n)]) for _,n in parts]
        for row in rows:balanced_posting(row)
        self.assertEqual(sum(d-c for row in rows for a,d,c in row if a=='provider_clearing'),0)
        for v in ('1,750\n1,250','1,-2','1,0',''):
            with self.assertRaises(ValueError):parse(v)
        for amount,capacity in ((999,{1:750,2:350}),(1000,{1:749,2:350}),(1000,{1:750})):
            with self.assertRaises(ValueError):exact_parts(amount,parts,capacity)
    def batch(self):
        refs=['cwc_'+'a'*32,'cwc_'+'b'*32,'cw_'+'c'*32]
        batch={'id':12,'status':'success','domain':'live','currency':'NGN','total_processed':6000,'total_fees':60,'total_amount':5940,'effective_amount':5940,'deductions':None}
        rows=[{'reference':ref,'amount':(i+1)*1000,'currency':'NGN'} for i,ref in enumerate(refs)]
        receipts=[{'reference':ref,'gross_kobo':(i+1)*1000,'fee_kobo':(i+1)*10} for i,ref in enumerate(refs)]
        return batch,rows,receipts
    def test_mixed_batch_exact_and_default_off(self):
        batch,rows,receipts=self.batch()
        with self.assertRaises(ValueError):normalize(batch,rows)
        snapshot=normalize(batch,rows,allow_subscriptions=True);self.assertTrue(match(snapshot,receipts,5940))
        with self.assertRaises(ValueError):match(snapshot,receipts[:2],5940)
    def test_explicit_refund_link_only(self):
        batch,rows,receipts=self.batch();batch.update(total_amount=5740,effective_amount=5740,deductions=[{'amount':200}]);s=normalize(batch,rows,allow_subscriptions=True,allow_deductions=True)
        p={'id':51,'domain':'live','currency':'NGN','status':'processed','dispute':None,'settlement':12,'fully_deducted':True,'deducted_amount':200,'amount':200}
        entry=link(p,51,12,200);self.assertTrue(match(s,receipts,5740,deductions=[entry]))
        for patch in ({'settlement':None},{'settlement':13},{'fully_deducted':False},{'deducted_amount':100},{'dispute':1},{'id':52}):
            with self.assertRaises(ValueError):link({**p,**patch},51,12,200)
        with self.assertRaises(ValueError):match(s,receipts,5740)
        with self.assertRaises(ValueError):match(s,receipts,5740,deductions=[entry,entry])
    def test_roster_and_chronology(self):
        start=datetime(2026,12,1,tzinfo=timezone.utc);end=start+timedelta(days=1);config={'limit':2,'mode':'individual'}
        a={'entrant':'a','group':'a','label':'A','unit':1};b={'entrant':'b','group':'b','label':'B','unit':2};roster=[(1,start-timedelta(minutes=1),a),(2,start-timedelta(minutes=1),b)]
        s={'entrant':'a','day':'2026-12-01','digest':'one','size':0};sub=[(3,start,s)];reviews=[(4,start+timedelta(seconds=1),{'submission':3})]
        self.assertTrue(adjudication_history(config,start,end,roster,sub,reviews))
        for bad in ([*roster,(5,start,a)],[(1,start,a),roster[1]],[roster[0],(2,start-timedelta(minutes=1),{**b,'group':'a'})]):
            with self.assertRaises(ValueError):adjudication_history(config,start,end,bad,sub,reviews)
        for bad in ([(3,end,s)],[(3,start,{**s,'day':'wrong'})],[(3,start,{**s,'entrant':'unknown'})],[(3,start,{**s,'size':1048577})],sub+[(5,start,{**s,'entrant':'b'})]):
            with self.assertRaises(ValueError):adjudication_history(config,start,end,roster,bad,reviews)
        with self.assertRaises(ValueError):adjudication_history(config,start,end,roster,sub,[(4,start-timedelta(seconds=1),{'submission':3})])
