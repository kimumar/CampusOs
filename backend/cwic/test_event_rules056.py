import unittest
from .event_rules056 import consumer_name,batch_limit,failure_delay,notification_signal
from .subscription_rules055i import snapshot
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace

class FoundationRules056(unittest.TestCase):
    def test_event_retry(self):
        self.assertEqual([failure_delay(n) for n in range(1,7)],[30,60,120,240,480,None])
        for bad in (True,0,-1,'1'):
            with self.assertRaises(ValueError):batch_limit(bad)
        for bad in ('','../owner','A','x'*81):
            with self.assertRaises(ValueError):consumer_name(bad)
    def test_notification_contract(self):
        self.assertEqual(notification_signal('circle.session.scheduled',1,{'session_id':5}),('circles','circle',5))
        for version,identity in [(2,5),(True,5),(1,True),(1,'5'),(1,-1),(1,2**63)]:
            self.assertIsNone(notification_signal('circle.session.scheduled',version,{'session_id':identity}))
        self.assertIsNone(notification_signal('unknown',1,{}))
    def test_entitlement_matrix(self):
        now=datetime(2026,12,4,tzinfo=timezone.utc)
        def account(**kw):
            d=dict(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,paid_until=None,complimentary_until=None,trial_started_at=None,trial_expires_at=None,trial_duration_days=3);d.update(kw);return SimpleNamespace(**d)
        for fields,academic,paid,free in [({},False,False,True),({'trial_started_at':now},True,False,True),({'trial_started_at':now-timedelta(days=3)},False,False,True),({'paid_until':now+timedelta(days=1)},True,True,True),({'complimentary_lifetime':True},True,True,True),({'complimentary_until':now+timedelta(hours=1)},True,True,True),({'email_verified':False,'complimentary_lifetime':True},False,False,False),({'is_active':False,'paid_until':now+timedelta(days=1)},False,False,False)]:
            with self.subTest(fields=fields):
                f=snapshot(account(**fields),now)['features']
                for name in ('academics','connect_integration','pulse'):self.assertEqual(f[name],academic)
                for name in ('gigs','opportunities','cv'):self.assertEqual(f[name],paid)
                for name in ('account','worklife','connect','circles'):self.assertEqual(f[name],free)
