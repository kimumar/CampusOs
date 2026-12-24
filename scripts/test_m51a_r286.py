import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from accounts import opay_contract_m51a as c
from accounts.promotion_rules_m15 import reservation_matches
from accounts.personal_policy_rules_m13 import chronological_periods

class LiveTransportGate(unittest.TestCase):
    def test_hard_gate_default(self):
        self.assertIs(c.LIVE_CONTRACT_ACCEPTED,False)
        with self.assertRaises(c.OPayContractError):c.LiveCredentials('12345','synthetic')
    def test_no_sandbox_credential_fallback(self):
        creds=c.SandboxCredentials('12345','synthetic',True)
        with patch.object(c,'LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(c.OPayContractError):c.LiveClient(creds)
    def test_live_host_separate(self):
        self.assertEqual(c.LiveClient._base,'https://liveapi.opaycheckout.com/api/v1/international/')
        self.assertNotEqual(c.SandboxClient._base,c.LiveClient._base)
    def test_gate_checked_at_transport(self):
        with patch.object(c,'LIVE_CONTRACT_ACCEPTED',True):client=c.LiveClient(c.LiveCredentials('12345','synthetic'))
        with patch.object(c.SandboxClient,'_post') as transport:
            with self.assertRaises(c.OPayContractError):client._post('payment/create',{})
            transport.assert_not_called()

class SharedFinancialRules(unittest.TestCase):
    def test_promotion_provider_bound(self):
        values=dict(campaign_id=1,policy_id=2,code='TEST',base=30000,discount=10000,charged=20000)
        quote={'campaign_id':1,'policy_id':2,'code':'TEST','base_amount_kobo':30000,'discount_kobo':10000,'charged_amount_kobo':20000,'provider':'opay_web'}
        self.assertTrue(reservation_matches(quote,provider='opay_web',**values))
        self.assertFalse(reservation_matches(quote,**values))
    def test_commission_chronology_cross_provider(self):
        a=datetime(2026,1,1,tzinfo=timezone.utc);b=a+timedelta(days=31);d=b+timedelta(days=28)
        self.assertEqual(chronological_periods([('opay',2,b,d,70000),('paystack',1,a,b,30000)],a),{('paystack',1):1,('opay',2):2})
    def test_cross_provider_overlap_rejected(self):
        a=datetime(2026,1,1,tzinfo=timezone.utc);b=a+timedelta(days=31)
        with self.assertRaises(ValueError):chronological_periods([('opay',2,a,b,70000),('paystack',1,a,b,30000)],a)
