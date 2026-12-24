import unittest
from datetime import datetime,timedelta,timezone
from accounts.evidence_rules_m13 import exact_batch_net,chronological
from accounts.attribution_rules_m13 import complete_history

class RewardEvidenceRules(unittest.TestCase):
    def row(self,provider='opay',source=1,offset=0):
        start=datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(days=offset)
        return dict(provider=provider,source_id=source,gross_kobo=70000,net_kobo=69000,service_start=start,service_end=start+timedelta(days=30),bank_at=start+timedelta(days=1))
    def test_exact_standalone(self): self.assertTrue(exact_batch_net('opay',1,70000,69000))
    def test_grouped_not_accepted(self):
        with self.assertRaises(ValueError):exact_batch_net('opay',2,140000,138000,itemised=True)
    def test_cross_provider_chronology(self):
        rows=chronological([self.row('opay',1,30),self.row('paystack',1,0),self.row('google',1,60)])
        self.assertEqual([x['provider'] for x in rows],['paystack','opay','google'])
    def test_duplicate(self):
        with self.assertRaises(ValueError):chronological([self.row(),self.row(offset=30)])
    def test_overlap(self):
        with self.assertRaises(ValueError):chronological([self.row(),self.row('paystack',1,10)])
    def test_history_missing(self):
        with self.assertRaises(ValueError):complete_history([('opay',1),('paystack',1)],[self.row()])
    def test_not_mislabelled(self):
        with self.assertRaises(ValueError):complete_history([('opay',1)],[self.row('paystack')])
    def test_amount_bound(self):
        with self.assertRaises(ValueError):exact_batch_net('opay',1,70000,70001)

if __name__=='__main__':unittest.main()
