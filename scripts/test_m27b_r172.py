"""Portable executable rules and concurrent synthetic admissions (not native DB proof)."""
import unittest,threading,uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from cwic import capacity_rules_m27b as c,capacity_m27b as live
from accounts import placement_rules_m27b as a

class Capacity(unittest.TestCase):
    def test_policy_and_stop(self):
        self.assertEqual(c.effective(7200,{**c.DEFAULT,'daily_seconds':6000,'mode':'conserve'}),3000)
        self.assertEqual(c.effective(7200,{**c.DEFAULT,'shutdown':True}),0)
        self.assertFalse(c.lane_allowed(c.DEFAULT,'free_promo'))
        self.assertFalse(c.lane_allowed({**c.DEFAULT,'free_promo':True},'free_promo'))
        with self.assertRaises(ValueError):c.require_publishable({**c.DEFAULT,'free_promo':True})
        for change in ({'queue_limit':9},{'daily_seconds':True},{'mode':'unknown'},{'wait_seconds':4},{'shutdown':1}):
            with self.assertRaises(ValueError):c.validated({**c.DEFAULT,**change})
        with patch.object(live,'current',return_value=(1,{**c.DEFAULT,'shutdown':True})):
            for lane in (*c.LANES,'staging_benchmark'):
                with self.assertRaises(ValueError):live.permit(lane)
        with patch.object(live,'current',return_value=(2,c.DEFAULT)):
            self.assertEqual(live.permit('paid_academic'),2)
            with self.assertRaises(ValueError):live.permit('free_promo')
    def test_chat04_bounded_owner_controls(self):
        self.assertEqual(c.chat_limits(c.DEFAULT)['archive_days'],30)
        changed={**c.DEFAULT,'core_free':15,'plus_daily':5,'archive_days':60,'context_plus':2,'browser_history_bytes':65536}
        self.assertEqual(c.validated(changed),changed);self.assertEqual(c.chat_limits(changed)['context_plus'],2)
        for patch in ({'core_free':31},{'core_plus':151},{'plus_daily':11},{'plus_monthly':201},{'archive_days':0},{'context_plus':4},{'mobile_history_bytes':7*1024*1024},{'promo_daily':1,'promo_monthly':0}):
            with self.assertRaises(ValueError):c.validated({**c.DEFAULT,**patch})
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        quota=(root/'backend/cwic/ai_quota_m25b.py').read_text()
        self.assertIn("current()[1]['core_plus'",quota)
        self.assertIn("limits['plus_daily']",quota)
        self.assertIn("limits['promo_daily']",quota)
        browser=(root/'backend/accounts/static/accounts/chat_ui_r161.js').read_text()
        self.assertIn('archiveInactive(state,Date.now(),archiveDays())',browser)
        self.assertIn('encrypted.length>(raw?.length||0)',browser)
        mobile=(root/'mobile/lib/screens/campus_ai_r161.dart').read_text()
        self.assertIn('days:archiveDays',mobile);self.assertIn('size(next)>ChatHistoryR161.size(v.state)',mobile)
    def test_queue_expiry_and_bound(self):
        self.assertEqual(c.queue_slot([101,0,0,0,0,0,0,0],100,2),1)
        self.assertIsNone(c.queue_slot([101,102,0,0,0,0,0,0],100,2))
        self.assertEqual(c.queue_slot([101,102,0,0,0,0,0,0],102,2),0)
        self.assertIsNone(c.queue_slot([0]*8,102,0))
    def test_borrow_and_legacy(self):
        used=dict.fromkeys(c.LANES,0)
        self.assertEqual(c.reserve_lanes(1200,used,0,'paid_academic',1200),(1200,1200,1200))
        self.assertIsNone(c.reserve_lanes(1200,used,0,'free_promo',121))
        self.assertIsNone(c.reserve_lanes(1200,used,1200,'paid_academic',1))
        with self.assertRaises(ValueError):c.reserve_lanes(1200,{**used,'paid_academic':1},0,'paid_academic',1)
    def test_10_50_100_concurrent_synthetic_users(self):
        for n in (10,50,100):
            with self.subTest(users=n):
                safe=n*120;used=dict.fromkeys(c.LANES,0);master=0;guard=threading.Lock();barrier=threading.Barrier(n)
                def request(i):
                    nonlocal master
                    lane=c.LANES[1+i%2] if i<n//2 else 'paid_academic';barrier.wait(10)
                    with guard:
                        out=c.reserve_lanes(safe,used,master,lane,120)
                        if out:_,master,used[lane]=out
                        return bool(out)
                with ThreadPoolExecutor(max_workers=n) as pool:results=list(pool.map(request,range(n)))
                self.assertEqual(master,sum(used.values()));self.assertEqual(master,120*sum(results));self.assertLessEqual(master,safe)
                for lane in c.LANES[1:]:self.assertLessEqual(used[lane],safe//10)
                # Plus borrows all remaining optional capacity.
                while master<safe:
                    out=c.reserve_lanes(safe,used,master,'paid_academic',120);self.assertIsNotNone(out);_,master,used['paid_academic']=out
                self.assertIsNone(c.reserve_lanes(safe,used,master,'paid_academic',120))

class Placement(unittest.TestCase):
    def fixture(self,kind='event',host='events',**kw):return {'title':'Approved event','terms':{'kind':kind,'placement':host},**kw}
    def test_context_and_hybrid_allowlist(self):
        for host in ('focus','assessment','ai_answer','private_chat','payment','auth','emergency','push','gigs'):
            self.assertFalse(a.compatible(self.fixture(),host,a.DEFAULT))
            with self.assertRaises(ValueError):a.policy({**a.DEFAULT,'allowlists':{host:['event']}})
        self.assertTrue(a.compatible(self.fixture(),'home',a.DEFAULT))
        self.assertFalse(a.compatible(self.fixture(),'student_deals',a.DEFAULT))
        self.assertFalse(a.compatible(self.fixture(),'home',{**a.DEFAULT,'mode':'allowlist'}))
        hybrid={**a.DEFAULT,'mode':'hybrid','allowlists':{'home':['campus_business']}}
        self.assertFalse(a.compatible(self.fixture(),'home',hybrid));self.assertTrue(a.compatible(self.fixture(),'events',hybrid))
        self.assertFalse(a.compatible(self.fixture('feature_sponsor','campus_life'),'home',a.DEFAULT))
    def test_consent_and_limits(self):
        self.assertFalse(a.compatible(self.fixture(creative={'website':'https://example.test'}),'home',a.DEFAULT))
        self.assertTrue(a.compatible(self.fixture(creative={'website':'https://example.test','contact_consent':True}),'home',a.DEFAULT))
        self.assertEqual((a.DEFAULT['daily_limit'],a.DEFAULT['advertiser_limit']),(20,3))
        self.assertEqual(a.advertiser_count([{'advertiser':'a'},{'advertiser':'b'},{'advertiser':'a'}],'a'),2)
        for raw in ({'daily_limit':101},{'advertiser_limit':True},{'media_hour_bytes':-1}):
            with self.assertRaises(ValueError):a.policy({**a.DEFAULT,**raw})
    def test_stable_rotation_and_account_scope(self):
        v=str(uuid.uuid4());self.assertEqual(a.token('secret','A',v),a.token('secret','A',v));self.assertNotEqual(a.token('secret','A',v),a.token('secret','B',v))
        candidates=['a','b','c'];seen=[]
        for _ in range(3):seen.append(a.rank('secret',v,candidates,seen)[0])
        self.assertEqual(set(seen),set(candidates));self.assertEqual(a.rank('secret',v,candidates,seen)[0],seen[0])
        with self.assertRaises(ValueError):a.visit_id('same')

    def test_approved_house_fallback_and_paid_priority(self):
        for host in a.HOSTS:
            offer=a.internal_promotion(host,a.DEFAULT,paid_available=False,eligible=True)
            self.assertEqual(offer['kind'],'internal_plus');self.assertEqual(offer['placement'],host)
            self.assertNotIn('token',offer);self.assertNotIn('advertiser',offer)
            self.assertNotIn('creative',offer);self.assertIn('An ad-free experience',offer['benefits'])
            self.assertIsNone(a.internal_promotion(host,a.DEFAULT,paid_available=True,eligible=True))
            self.assertIsNone(a.internal_promotion(host,a.DEFAULT,paid_available=False,eligible=False))
        for host in ('focus','assessment','ai_answer','private_chat','payment','auth','emergency','push','gigs'):
            self.assertIsNone(a.internal_promotion(host,a.DEFAULT,paid_available=False,eligible=True))
        self.assertIsNone(a.internal_promotion('home',{**a.DEFAULT,'mode':'allowlist'},paid_available=False,eligible=True))
        self.assertNotEqual(a.internal_promotion('home',a.DEFAULT,paid_available=False,eligible=True)['promotion_id'],a.internal_promotion('campus_life',a.DEFAULT,paid_available=False,eligible=True)['promotion_id'])

    def test_shared_house_rendering_and_nonbillable_event(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        source=(root/'backend/accounts/campaign_delivery_r65.py').read_text()
        self.assertIn('len(events)+internal_count',source)
        self.assertIn("key='internal-plus-served:'+token,kind=INTERNAL_SERVED",source)
        self.assertIn('for page in _candidate_pages(placement)',source)
        self.assertIn('if candidates:break',source)
        mobile=(root/'mobile/lib/widgets/sponsor_placement_r70.dart').read_text()
        self.assertIn('placement_card_r249.html',(root/'backend/accounts/templates/accounts/campus_life_r142.html').read_text())
        web=(root/'backend/accounts/templates/accounts/placement_card_r249.html').read_text()
        self.assertIn("item['kind']=='internal_plus'",mobile)
        self.assertIn('Subscription055iScreen()',mobile)
        self.assertIn("offer?['kind']=='internal_plus'",mobile)
        self.assertIn("promotion.kind == 'internal_plus'",web)
        self.assertIn('data-m27c-internal="yes"',web)
        self.assertIn("internal_click",web)
        self.assertIn("internal_impression",(root/'backend/accounts/static/accounts/placement_m27b.js').read_text())
        self.assertIn("redirect('cw_billing')",(root/'backend/accounts/campus_life_web_r142.py').read_text())

if __name__=='__main__':unittest.main()
