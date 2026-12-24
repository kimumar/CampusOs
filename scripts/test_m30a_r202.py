"""Executable reference signature checks and source wiring; not Flutter/ORM execution."""
import unittest,json
from datetime import datetime,timedelta,timezone
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cwic.signing import issue,verify,b64,unb64,canonical
from cwic.subscription_rules055i import offline_hours
from cwic.trust_primitives052 import challenge_bytes,check_proof
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
R=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,13,tzinfo=timezone.utc)
def read(p):return (R/p).read_text()
class SignatureCases(unittest.TestCase):
 def setUp(self):
  self.key=Ed25519PrivateKey.generate();self.args=dict(public_keys={'k':self.key.public_key()},account='a',device_key_id='d',now=NOW,minimum_version=2,expected_version=2,required_scope='academics')
 def token(self,**kw):return issue(self.key,**(dict(account='a',device_key_id='d',key_id='k',now=NOW,paid_until=NOW+timedelta(days=4),scope=['academics','premium'],entitlement_version=2,hours=48)|kw))
 def test_caps(self):
  self.assertEqual(offline_hours(48,signed=False),24);self.assertEqual(offline_hours(48,signed=True),48)
  for hours in (0,49,True,720):
   with self.assertRaises(ValueError):self.token(hours=hours)
  for h in (1,24,48):
   p=verify(self.token(hours=h),**self.args);self.assertEqual(p['expires_at']-p['issued_at'],h*3600)
 def test_exact_coverage_and_expiry(self):
  token=self.token(paid_until=NOW+timedelta(minutes=3));self.assertEqual(verify(token,**self.args)['expires_at'],int(NOW.timestamp())+180)
  for t in (NOW-timedelta(seconds=1),NOW+timedelta(minutes=3)):
   with self.assertRaises(ValueError):verify(token,**(self.args|{'now':t}))
 def test_identity_and_version(self):
  for kw in ({'account':'b'},{'device_key_id':'z'},{'minimum_version':3},{'expected_version':1},{'expected_version':True},{'required_scope':'gigs'},{'public_keys':{}}):
   with self.subTest(kw=kw),self.assertRaises(ValueError):verify(self.token(),**(self.args|kw))
  with self.assertRaises(ValueError):self.token(entitlement_version=0)
 def test_forged_or_noncanonical(self):
  body,sig=self.token().split('.');p=json.loads(unb64(body));p['scope']=['academics','gigs','premium'];changed=b64(canonical(p))+'.'+sig
  for token in (changed,body+'=.'+sig,body+'.'+b64(b'x'*64),body+'.'+sig+'.extra'):
   with self.assertRaises(ValueError):verify(token,**self.args)
 def test_valid_signature_malformed_fields(self):
  p=json.loads(unb64(self.token().split('.')[0]))
  for v in (p|{'scope':['premium','academics']},p|{'entitlement_version':True},p|{'expires_at':p['issued_at']+172801},p|{'extra':True}):
   raw=canonical(v)
   with self.assertRaises(ValueError):verify(b64(raw)+'.'+b64(self.key.sign(raw)),**self.args)
 def test_replay_against_new_version_and_device_proof(self):
  old=self.token();new=self.token(entitlement_version=3);self.assertEqual(verify(new,**(self.args|{'expected_version':3,'minimum_version':3}))['entitlement_version'],3)
  with self.assertRaises(ValueError):verify(old,**(self.args|{'minimum_version':3,'expected_version':3}))
  pub=b64(self.key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw));n='a'*43;msg=challenge_bytes('refresh',n,pub,'old');sig=b64(self.key.sign(msg));check_proof(pub,sig,'refresh',n,'old')
  with self.assertRaises(ValueError):check_proof(pub,sig,'refresh',n,'new')
class Wiring(unittest.TestCase):
 def test_fresh_issue_and_switch(self):
  t=read('backend/cwic/trust052.py');self.assertIn('select_for_update().filter(pk=user.pk,is_active=True',t);self.assertIn('device__key_id=request.auth.get',t);self.assertIn('session=session,expires_at__gt=now',t);self.assertIn("signed=access['paid_access']",t);self.assertIn('if replaced:',t);self.assertIn('bump_entitlement(user)',t)
 def test_reconnect_fence(self):
  t=read('mobile/lib/services/auth_api.dart');self.assertIn('requireProfileSession()',t);self.assertIn('version!=Subscription055i.snapshot(result)',t);self.assertIn("envelope['device_key_id']!=await CampusTrust.deviceId()",t);self.assertIn('await SessionStorage.clearVerifiedAccount()',t);self.assertIn('cached[\'certificate_digest\']==digest',t);self.assertIn('cached[\'refresh_digest\']!=await CampusTrust.digest',t)
 def test_record_witness_and_browser(self):
  t=read('mobile/lib/services/session_storage_native.dart');self.assertIn('campusos_offline_witness',t);self.assertIn('sessionStorageBlocked()',t);self.assertIn("value:'revoked'",t);self.assertIn('campusos_offline_bound_r204',t);self.assertIn('binding_version',t);self.assertIn('readVerifiedAccount({String? refresh}) async => null',read('mobile/lib/services/session_storage_web.dart'))
 def test_free_cap_and_recovery(self):
  t=read('mobile/lib/services/auth_api.dart');self.assertIn('Subscription055i.freeOfflineCurrent',t);self.assertNotIn('freeOfflineUntil',t);self.assertIn('=> verified!=null;',read('mobile/lib/services/subscription055i.dart'));self.assertIn('RestrictedCampusHome',read('mobile/lib/main.dart'));self.assertIn('Academic records preserved',read('mobile/lib/screens/restricted_campus_home.dart'))
 def test_device_and_clock_floor(self):
  t=read('mobile/lib/services/trust052.dart');self.assertIn('await deviceId()!=device',t);self.assertIn('signature.length!=64',t);self.assertIn('rejectOlder:true',t);self.assertIn('Invalid secure authority floor',t);self.assertIn('checkClockFloor',read('mobile/lib/services/auth_api.dart'))
