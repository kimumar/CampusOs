"""Native placement/owner/concurrency fixtures; synthetic campaigns, no paid service."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta,datetime,timezone as tz
from threading import Barrier
from uuid import uuid4
from unittest.mock import patch
from django.db import connection,close_old_connections
from django.test import TransactionTestCase
from django.utils import timezone
from .models import StudentUser,StudentProfile
from cwic.models import DomainEvent,University,AcademicMembership
from . import campaign_delivery_r65 as d,campaigns_r64 as s,placement_policy_m27b as p

class SharedPlacement(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='r172-owner@example.test')
        self.viewer=StudentUser.objects.create_user(email='r172-free@example.test',email_verified=True)
        self.enterContext(patch('accounts.commercial_availability_m27c.paid_allowed',return_value=True))
        self.access={'features':{'connect':True,'academics':True},'paid_access':False}
        for name,kwargs in [('accounts.group_d_r70.placements_enabled',{'return_value':True}),('accounts.group_f_r75.privacy_ready',{'return_value':True}),('accounts.campaign_delivery_r65._budget',{'return_value':None}),('accounts.campaigns_r64.delivery_ready',{'return_value':True}),('accounts.campaign_delivery_r65.decisions',{'side_effect':lambda *a,**k:self.access})]:self.enterContext(patch(name,**kwargs))
        for i in range(7):
            partner=str(StudentUser.objects.create_user(email=f'r172-business-{i}@example.test',email_verified=True).pk)
            if i==0:self.first_partner=partner
            s.append('partner',partner,{'name':partner,'state':'approved'},self.owner)
            for j in range(2):self.campaign(partner,f'{partner}-{j}')
    def campaign(self,partner,cid,**extra):
        return s.append('campaign',cid,{'partner':partner,'state':'approved','title':cid,'copy':'Reviewed synthetic event','terms':{'kind':'event','placement':'events','frequency':10},'ends_at':(timezone.now()+timedelta(days=1)).isoformat(),**extra},self.owner)
    def test_limits_replay_views_and_paid(self):
        visit=str(uuid4());one=d.serve(self.viewer,'home',visit);self.assertIsNotNone(one)
        self.assertEqual(d.serve(self.viewer,'home',visit),one);self.assertIsNone(d.serve(self.viewer,'events',visit))
        token=one['token'];d.view(self.viewer,token);d.view(self.viewer,token);d.click(self.viewer,token);d.click(self.viewer,token)
        self.assertEqual(DomainEvent.objects.filter(kind=d.VIEWED).count(),1);self.assertEqual(DomainEvent.objects.filter(kind=d.CLICK).count(),1)
        for _ in range(19):self.assertIsNotNone(d.serve(self.viewer,'home',str(uuid4())))
        self.assertIsNone(d.serve(self.viewer,'home',str(uuid4())))
        events=list(DomainEvent.objects.filter(kind=d.SERVED).values_list('payload',flat=True));self.assertEqual(len(events),20)
        for partner in {x['advertiser'] for x in events}:self.assertLessEqual(sum(x['advertiser']==partner for x in events),3)
        self.access['paid_access']=True;self.assertIsNone(d.serve(self.viewer,'home',visit))
        with self.assertRaises(ValueError):d.click(self.viewer,token)
        with self.assertRaises(PermissionError):d.served_media(self.viewer,token,'image')
    def test_owner_policy_revision_and_no_replacement(self):
        visit=str(uuid4());one=d.serve(self.viewer,'home',visit);self.assertIsNotNone(one)
        with self.assertRaises(PermissionError):p.publish(self.viewer,0,p.DEFAULT,'not owner')
        row=p.publish(self.owner,0,{**p.DEFAULT,'mode':'allowlist'},'Restrict placements')
        with self.assertRaises(ValueError):p.publish(self.owner,0,p.DEFAULT,'stale revision')
        self.assertIsNone(d.serve(self.viewer,'home',visit))
        p.publish(self.owner,row.pk,p.DEFAULT,'Restore allowed hosts');self.assertEqual(d.serve(self.viewer,'home',visit),one)
        e=DomainEvent.objects.get(key='campaign-served:'+one['token']);old=s.latest('campaign',e.payload['campaign']);s.append('campaign',e.payload['campaign'],{**old.payload,'state':'paused'},self.owner)
        self.assertIsNone(d.serve(self.viewer,'home',visit))
    def test_lagos_day_and_real_preference(self):
        from .university_preference_m27a import set_selection
        u=University.objects.create(name='Synthetic R172 university',code='r172a')
        c=self.campaign(self.first_partner,'targeted',university=u.pk)
        self.assertFalse(d.permitted(self.viewer,c.payload,'home',timezone.now()));set_selection(self.viewer,u.pk)
        self.assertTrue(d.permitted(self.viewer,c.payload,'home',timezone.now()));self.assertFalse(AcademicMembership.objects.filter(user=self.viewer).exists())
        visit=str(uuid4());before=datetime(2026,12,12,22,59,tzinfo=tz.utc)
        with patch('django.utils.timezone.now',return_value=before):one=d.serve(self.viewer,'home',visit)
        with patch('django.utils.timezone.now',return_value=before+timedelta(minutes=2)):
            self.assertEqual(d.serve(self.viewer,'home',visit),one)
            self.assertIsNotNone(d.serve(self.viewer,'home',str(uuid4())))
        self.assertEqual(len(set(DomainEvent.objects.filter(kind=d.SERVED).values_list('payload__day',flat=True))),2)
    def test_cta_revalidates_and_never_returns_unapproved_destination(self):
        p.publish(self.owner,0,{**p.DEFAULT,'mode':'allowlist','allowlists':{'home':['feature_sponsor']}},'Isolate reviewed sponsor')
        self.campaign(self.first_partner,'cta',terms={'kind':'feature_sponsor','placement':'home','frequency':3},creative={'website':'https://example.test/offer','contact_consent':True})
        one=d.serve(self.viewer,'home',str(uuid4()));self.assertTrue(one['creative']['website']);self.assertIs(one['creative']['website'],True)
        self.assertEqual(d.cta(self.viewer,one['token'],'home','website'),'https://example.test/offer')
        with self.assertRaises(ValueError):d.cta(self.viewer,one['token'],'home','arbitrary')
        self.access['paid_access']=True
        with self.assertRaises(ValueError):d.cta(self.viewer,one['token'],'home','website')
    def test_house_fallback_paid_priority_and_isolation(self):
        # No paid campaign eligible (not a disabled host), static fallback remains stable.
        with patch.object(s,'delivery_ready',return_value=False):
            visit=str(uuid4());house=d.serve(self.viewer,'home',visit)
            self.assertEqual(house['kind'],'internal_plus');self.assertIn('token',house)
            from .commercial_metrics_m27c import HOUSE_VIEW,HOUSE_CLICK
            for _ in range(2):
                d.internal_interaction(self.viewer,house['token'],'home',viewed=True)
                d.internal_interaction(self.viewer,house['token'],'home')
            self.assertEqual(DomainEvent.objects.filter(kind=HOUSE_VIEW).count(),1)
            self.assertEqual(DomainEvent.objects.filter(kind=HOUSE_CLICK).count(),1)
            with self.assertRaises(PermissionError):d.click(self.viewer,house['token'],'home')
            self.assertEqual(d.serve(self.viewer,'home',visit),house)
            self.assertEqual(DomainEvent.objects.filter(kind=d.INTERNAL_SERVED).count(),1)
            self.assertEqual(DomainEvent.objects.filter(kind__in=[d.SERVED,d.VIEWED,d.CLICK]).count(),0)
            self.assertIsNone(d.serve(self.viewer,'focus',str(uuid4())))
        # Paid campaign becomes eligible: only new visits can replace the internal card.
        self.assertEqual(d.serve(self.viewer,'home',visit),house)
        paid=d.serve(self.viewer,'home',str(uuid4()));self.assertIn('token',paid)
        self.access['paid_access']=True
        self.assertIsNone(d.serve(self.viewer,'home',visit))
        self.assertIsNone(d.serve(self.viewer,'home',str(uuid4())))

    def test_house_serves_share_daily_cap(self):
        with patch.object(s,'delivery_ready',return_value=False):
            for _ in range(20):self.assertEqual(d.serve(self.viewer,'home',str(uuid4()))['kind'],'internal_plus')
            self.assertIsNone(d.serve(self.viewer,'home',str(uuid4())))
        self.assertIsNone(d.serve(self.viewer,'home',str(uuid4())))
        self.assertEqual(DomainEvent.objects.filter(kind=d.INTERNAL_SERVED).count(),20)
        self.assertEqual(DomainEvent.objects.filter(kind=d.SERVED).count(),0)

    def test_postgresql_cross_device_single_visit(self):
        if connection.vendor!='postgresql':self.skipTest('Requires PostgreSQL connections')
        visit=str(uuid4());barrier=Barrier(5)
        def call(i):
            close_old_connections()
            try:
                user=StudentUser.objects.get(pk=self.viewer.pk);barrier.wait(10);return d.serve(user,'home',visit)
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=5) as ex:results=list(ex.map(call,range(5)))
        self.assertTrue(all(r is not None and r==results[0] for r in results));self.assertEqual(DomainEvent.objects.filter(kind=d.SERVED).count(),1)
