"""Portable behavioral and integration-contract cases; no database execution."""
import ast,hashlib,sys,unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.community_outreach_rules_m48c import TEMPLATES,CONSENT,CONSENT_DIGEST,proposal,transition,visible,checkin
NOW=datetime(2026,12,15,tzinfo=timezone.utc);START=NOW+timedelta(hours=1);END=START+timedelta(hours=1)
class Rules(unittest.TestCase):
    def params(self,**change):return dict(kind='orientation',scope='department',title=' Study session ',venue=' Hall A ',start=START,end=END,capacity=20,now=NOW,can_campus=False)|change
    def test_scope_and_templates(self):
        self.assertEqual(set(TEMPLATES),{'orientation','academic_advocacy','exam_preparation','outreach'})
        self.assertEqual(proposal(**self.params()),('Study session','Hall A'))
        self.assertEqual(proposal(**self.params(scope='campus',can_campus=True)),('Study session','Hall A'))
        for change in ({'scope':'campus'},{'scope':'regional'},{'kind':'sales'},{'can_campus':1,'scope':'campus'}):
            with self.subTest(change=change),self.assertRaises(ValueError):proposal(**self.params(**change))
    def test_time_capacity_and_text(self):
        for change in ({'start':NOW},{'start':NOW+timedelta(days=91),'end':NOW+timedelta(days=91,hours=1)},{'end':START+timedelta(minutes=14)},{'end':START+timedelta(hours=9)},{'start':START.replace(tzinfo=None)},{'capacity':0},{'capacity':1001},{'capacity':True},{'title':'https://example.test'},{'venue':'name@example.test'},{'title':'bad\ninput'},{'title':'x'*121}):
            with self.subTest(change=change),self.assertRaises(ValueError):proposal(**self.params(**change))
    def test_owner_transitions_and_stale_revision(self):
        self.assertEqual(transition('proposed','approve',1,1,START,NOW,True),'approved')
        self.assertEqual(transition('proposed','reject',1,1,START,NOW,False),'rejected')
        self.assertEqual(transition('approved','cancel',2,2,START,NOW,False),'cancelled')
        for args in [('proposed','approve',1,0,START,NOW,True),('proposed','approve',1,True,START,NOW,True),('proposed','approve',1,1,START,START,True),('proposed','approve',1,1,START,NOW,False),('cancelled','approve',1,1,START,NOW,True)]:
            with self.subTest(args=args),self.assertRaises(ValueError):transition(*args)
    def test_exact_scope(self):
        self.assertTrue(visible('campus',1,2,1,3));self.assertTrue(visible('department',1,2,1,2))
        for args in [('campus',1,2,2,2),('department',1,2,1,3),('department',1,2,2,2),('regional',1,2,1,2)]:self.assertFalse(visible(*args))
    def check_params(self,**change):return dict(state='approved',start=START,end=END,now=START,eligible=True,token='a'*32,provided='a'*32,consent=CONSENT_DIGEST,accepted=True,existing=False,count=0,capacity=1)|change
    def test_checkin_replay_and_capacity(self):
        self.assertEqual(checkin(**self.check_params()),'record');self.assertEqual(checkin(**self.check_params(existing=True,count=1)),'existing')
        with self.assertRaises(ValueError):checkin(**self.check_params(count=1))
    def test_consent_time_and_token_guards(self):
        self.assertEqual(CONSENT_DIGEST,hashlib.sha256(CONSENT.encode()).hexdigest());self.assertIn('audit history is retained',CONSENT)
        for change in ({'consent':'wrong'},{'accepted':False},{'accepted':1},{'now':NOW},{'now':END},{'state':'cancelled'},{'eligible':False},{'provided':'b'*32},{'provided':None},{'existing':True,'eligible':False}):
            with self.subTest(change=change),self.assertRaises(ValueError):checkin(**self.check_params(**change))
class Wiring(unittest.TestCase):
    def read(self,p):return (ROOT/p).read_text()
    def test_atomic_scope_and_no_financial_mutation(self):
        s=self.read('backend/accounts/community_outreach_m48c.py');tree=ast.parse(s)
        for name in ('propose','review','attend','withdraw'):
            node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name);self.assertIn('transaction.atomic',[ast.unparse(d) for d in node.decorator_list])
        for token in ('community.owner(actor,lock=True)','order_by(\'pk\')','Event.objects.select_for_update()','Attendance.objects.filter(event_id=event_id,user=user)','accepted_at__isnull=False','promoter_id=uid','campaign_eligible(campaign,now)'):self.assertIn(token,s)
        for forbidden in ('Campaign.objects.create','commission.objects','entitlement.objects','payment.objects','campaign.save('):self.assertNotIn(forbidden,s)
    def test_existing_clients_and_database_constraints(self):
        for p in ('backend/accounts/business_views_m09.py','backend/accounts/templates/accounts/ambassador_m12.html','mobile/lib/screens/ambassador_m16_screen.dart'):
            s=self.read(p)
            for a in ('community_outreach_propose','community_outreach_checkin','community_outreach_withdraw'):self.assertIn(a,s,p)
        for p in ('backend/accounts/growth_campaigns_m03.py','backend/accounts/templates/accounts/growth_campaigns_m03.html'):self.assertIn('review_outreach',self.read(p))
        m=self.read('backend/accounts/migrations/0082_community_outreach_event.py');ast.parse(m);self.assertIn('UniqueConstraint',m)
if __name__=='__main__':unittest.main()
