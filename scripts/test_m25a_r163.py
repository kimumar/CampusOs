"""Executable M25A portable policy, actual media decoding, and service guard tests."""
import io,sys,unittest,tempfile,subprocess,shutil,hashlib,importlib.util
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import ModuleType,SimpleNamespace
from unittest.mock import patch,Mock
from contextlib import nullcontext
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts import listing_rules_r163 as r,listing_media_r163 as m
from accounts.pricing_m09_r30 import INTRO_KOBO,MONTHLY_KOBO,standard_paid_amount
from cwic.subscription_rules055i import snapshot
from accounts.campaign_checkout_rules_r66 import receipt,email_digest
from accounts.campaign_rules_r64 import funded
NOW=datetime(2026,12,25,12,0,tzinfo=timezone.utc)
def user(**kw):return SimpleNamespace(**dict(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,complimentary_until=None,ambassador_until=None,paid_until=None,google_paid_until=None,sponsored_until=None,trial_expires_at=None,trial_started_at=None,trial_duration_days=3,**{})|kw)
class ListingRules(unittest.TestCase):
 def fixture(self,**kw):return dict(listing_rate_revision=0,state='approved',starts_at=(NOW-timedelta(days=3)).isoformat(),ends_at=(NOW-timedelta(days=1)).isoformat(),terms={'kind':'campus_business','days':5},creative={'headline':'Reviewed'})|kw
 def test_default_and_revision(self):
  self.assertEqual(r.DEFAULT_RATE,{'amount_kobo':700000,'days':5});self.assertTrue(r.quote_current(dict(r.DEFAULT_RATE,listing_rate_revision=0),r.DEFAULT_RATE,0))
  for terms in (dict(r.DEFAULT_RATE),dict(r.DEFAULT_RATE,listing_rate_revision=1),dict(r.DEFAULT_RATE,listing_rate_revision=0,amount_kobo=500000)):
   self.assertFalse(r.quote_current(terms,r.DEFAULT_RATE,0))
  for a,d in [(False,5),(0,5),(700000,0),(700000,True),(700000,366),(3.5,5)]:
   with self.assertRaises(ValueError):r.rate(a,d)
 def test_funded_publication_time_and_expiry(self):
  data=self.fixture();self.assertFalse(r.visible_period(data,NOW-timedelta(days=2)))
  start,end=r.publication_window(data,NOW);self.assertEqual((r.aware(end)-r.aware(start)).total_seconds(),432000)
  live=data|dict(starts_at=start,ends_at=end,published_at=start);self.assertTrue(r.visible_period(live,NOW));self.assertTrue(r.visible_period(live,r.aware(end)-timedelta(microseconds=1)));self.assertFalse(r.visible_period(live,r.aware(end)))
  with self.assertRaises(ValueError):r.publication_window(live,NOW+timedelta(days=1))
  for state in ('submitted','closed','paused','rejected'):
   with self.assertRaises(ValueError):r.publication_window(data|{'state':state},NOW)
  with self.assertRaises(ValueError):r.publication_window(data|{'starts_at':(NOW+timedelta(seconds=1)).isoformat()},NOW)
 def test_event_relevance_and_legacy(self):
  data=self.fixture(terms={'kind':'event','days':5},creative={'headline':'Event','event_end':(NOW+timedelta(hours=2)).isoformat()})
  self.assertEqual(r.aware(r.publication_window(data,NOW)[1]),NOW+timedelta(hours=2))
  with self.assertRaises(ValueError):r.publication_window(data,NOW+timedelta(hours=2))
  self.assertTrue(r.visible_period({'starts_at':(NOW-timedelta(days=1)).isoformat(),'ends_at':(NOW+timedelta(days=1)).isoformat()},NOW))
 def test_blank_and_optional_creatives(self):
  self.assertEqual(r.creative({}),{});self.assertFalse(r.meaningful(r.creative({})))
  for field in ('headline','description'):
   self.assertTrue(r.meaningful(r.creative({field:'Reviewed'})))
  for field in ('image','video','logo'):
   self.assertTrue(r.meaningful(r.creative({}, {field:{'name':'a'*32+('.mp4' if field=='video' else '.jpg')}})))
  self.assertFalse(r.meaningful(r.creative({'business_name':'Business'})))
 def test_links_and_public_contact(self):
  for v in ['javascript:alert(1)','http://example.com','https://127.0.0.1','https://user@example.com','https://server.local','https://example.com:123','https://example.com/x y']:
   with self.assertRaises(ValueError):r.creative({'website':v,'contact_consent':True})
  with self.assertRaises(ValueError):r.creative({'phone':'+2341234567'})
  self.assertEqual(r.creative({'phone':'+2341234567','contact_consent':True})['phone'],'+2341234567')
  with self.assertRaises(ValueError):r.creative({'event_date':'2027-01-01T12:00:00'})
  with self.assertRaises(ValueError):r.creative({'headline':'x'*121})
  with self.assertRaises(ValueError):r.creative({}, {'image':{'name':'../../file.jpg'}})
 def test_funding(self):
  for n,returned in [(0,0),(699999,0),(700001,0),(700000,1)]:self.assertFalse(funded(required=700000,collected=n,refunded=returned))
  self.assertTrue(funded(required=700000,collected=700000,refunded=0))
 def test_current_and_historical_provider_prices(self):
  self.assertEqual((INTRO_KOBO,MONTHLY_KOBO),(30000,70000));self.assertTrue(standard_paid_amount(100000,intro=False));self.assertFalse(standard_paid_amount(100000,intro=True))
 def test_shared_entitlements(self):
  end=NOW+timedelta(seconds=1)
  for key in ('paid_until','google_paid_until','sponsored_until','complimentary_until','ambassador_until'):
   s=snapshot(user(**{key:end}),NOW);self.assertTrue(s['paid_access']);self.assertTrue(s['features']['gigs']);self.assertTrue(s['features']['opportunities']);self.assertFalse(snapshot(user(**{key:end}),end)['paid_access'])
  self.assertTrue(snapshot(user(complimentary_lifetime=True),NOW)['paid_access'])
  self.assertFalse(snapshot(user(complimentary_lifetime=True,is_active=False),NOW)['paid_access'])
  self.assertFalse(snapshot(user(trial_expires_at=end),NOW)['paid_access'])
 def test_provider_receipt_exact(self):
  ref='cwc_'+'a'*32;email='fixture@example.com';data=dict(domain='live',status='success',currency='NGN',reference=ref,amount=700000,customer={'email':email},fees=100,id=42,paid_at=NOW.isoformat())
  args=(ref,700000,email_digest(email),NOW-timedelta(minutes=1),NOW)
  self.assertEqual(receipt(data,*args)['gross_kobo'],700000)
  for bad in ({'amount':500000},{'currency':'USD'},{'status':'pending'},{'domain':'test'},{'customer':{'email':'other@example.com'}},{'reference':'cw_'+'a'*32}):
   with self.assertRaises(ValueError):receipt(data|bad,*args)
class Media(unittest.TestCase):
 def image(self):
  b=io.BytesIO();Image.new('RGB',(1900,1200),'red').save(b,'JPEG',exif=b'Exif\x00\x00'+b'x'*30);return b.getvalue()
 def test_image_real_decode_and_metadata(self):
  result=m.normalize_image(self.image())
  with Image.open(io.BytesIO(result)) as im:self.assertEqual(im.format,'JPEG');self.assertLessEqual(max(im.size),1280);self.assertNotIn('exif',im.info)
  for v in [b'',b'<svg/>',b'x'*(m.IMAGE_LIMIT+1),self.image()[:100]]:
   with self.assertRaises(ValueError):m.normalize_image(v)
 def test_video_real_decode_and_limits(self):
  self.assertTrue(shutil.which('ffmpeg') and shutil.which('ffprobe'))
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'fixture.mp4';subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=320x240:r=24','-t','1','-c:v','libx264','-pix_fmt','yuv420p',str(p)],check=True,timeout=15)
   self.assertIn(b'ftyp',m.normalize_video(p.read_bytes())[:16])
   with patch.object(m,'MAX_DURATION',0.5):
    with self.assertRaises(ValueError):m.normalize_video(p.read_bytes())
  with self.assertRaises(ValueError):m.normalize_video(b'\x00\x00\x00\x00ftyp'+b'bad')
 def test_store_capacity_integrity_and_concurrent_slot(self):
  with tempfile.TemporaryDirectory() as d,patch.object(m,'root',return_value=Path(d)):
   data=m.normalize_image(self.image());ref=m.store_normalized(data,'image');self.assertEqual(m.checked_file(ref).read_bytes(),data)
   with patch.object(m,'STORE_LIMIT',len(data)):
    with self.assertRaises(ValueError):m.store_normalized(data,'image')
   with m.processing_slot():
    with self.assertRaises(ValueError):
     with m.processing_slot():pass
   with m.processing_slot():pass
   m.checked_file(ref).write_bytes(b'changed')
   with self.assertRaises(ValueError):m.checked_file(ref)
class Service(unittest.TestCase):
 def test_actual_publication_guards(self):
  svc=ModuleType('accounts.campaigns_r64');svc.lock=Mock();svc.require_revision=lambda row,expected:None if row.pk==expected else (_ for _ in ()).throw(ValueError('stale'))
  svc.campus_partner_current=Mock(return_value=True);svc.funding=Mock(return_value=(True,700000,0));svc.append=Mock(side_effect=lambda kind,i,p,a:p)
  row=SimpleNamespace(pk=4,payload=ListingRules().fixture());row.payload.update(partner='business',identity='cid')
  svc.latest=lambda k,i:row if k=='campaign' else SimpleNamespace(payload={'enabled':True})
  mods={n:ModuleType(n) for n in ('django','django.db','django.utils','django.utils.timezone','django.utils.dateparse','accounts.business_m09','accounts.models')}
  class Tx:
   def atomic(self,fn=None):return fn if fn else nullcontext()
  mods['django.db'].transaction=Tx();mods['django.utils'].timezone=mods['django.utils.timezone'];mods['django.utils.timezone'].now=lambda:NOW;mods['django.utils.dateparse'].parse_datetime=r.aware
  mods['accounts.business_m09'].owner=lambda a:None if a=='owner' else (_ for _ in ()).throw(PermissionError('owner'))
  mods['accounts.models'].StudentUser=SimpleNamespace(objects=SimpleNamespace(filter=lambda **kw:SimpleNamespace(exists=lambda:True)))
  mods['accounts.campaigns_r64']=svc
  with patch.dict(sys.modules,mods),patch('accounts.campaigns_r64',svc,create=True):
   spec=importlib.util.spec_from_file_location('accounts._listing_test_r163',ROOT/'backend/accounts/listing_service_r163.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
   for actor,rev in [('other',4),('owner',3)]:
    with self.assertRaises((PermissionError,ValueError)):mod.publish_listing(actor,'cid',rev,'review')
   svc.funding.return_value=(False,0,0)
   with self.assertRaises(ValueError):mod.publish_listing('owner','cid',4,'review')
   svc.funding.return_value=(True,700000,0);svc.campus_partner_current.return_value=False
   with self.assertRaises(ValueError):mod.publish_listing('owner','cid',4,'review')
   svc.campus_partner_current.return_value=True;data=mod.publish_listing('owner','cid',4,'review');self.assertEqual(r.aware(data['ends_at'])-NOW,timedelta(days=5));self.assertEqual(data['request_ends_at'],row.payload['ends_at']);row.payload=data
   with self.assertRaises(ValueError):mod.publish_listing('owner','cid',4,'review')
   self.assertEqual(svc.append.call_count,1)
 def test_integrations(self):
  src=lambda f:(ROOT/f).read_text()
  c=src('backend/accounts/campaigns_r64.py');self.assertIn('package_current(row)',c);self.assertIn('validate_creative',c);self.assertIn('visible_period(data,now)',c);self.assertIn('Renewal already proposed',c)
  v=src('backend/accounts/campaign_views_r64.py');self.assertIn('if not fresh(request)',v);self.assertIn('listings.publish_listing',v);self.assertIn('row.payload[\'partner\']!=str(request.user.pk)',v);self.assertIn("response['Cache-Control']='private, no-store'",v)
  w=src('backend/accounts/web_portal.py');self.assertIn("current_access=snapshot(request.user,timezone.now())",w);self.assertIn("snapshot(user,timezone.now())['state'] in ('lifetime','complimentary','sponsored')",w)
  a=src('backend/accounts/subscription055i.py');self.assertIn("=='store':return None",a)
  d=src('backend/accounts/campaign_delivery_r65.py');self.assertIn("if access['paid_access']:return False",d);self.assertIn('c.pk!=row.payload[\'revision\']',d);self.assertIn('active(user,now)',d)
if __name__=='__main__':unittest.main()
