"""Executable recovery primitive tests and integration wiring checks; not native tests."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from cwic.trust_rotation_r204 import rotation_binding,remember,recover,clear,FIELDS
from cwic.trust_primitives052 import token_digest,challenge_bytes,check_proof
from cwic.signing import b64
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
R=Path(__file__).resolve().parents[1]
class Recovery(unittest.TestCase):
 def setUp(self):
  self.old=token_digest('old');self.op='a'*43;self.secret='synthetic-secret';self.new='new-token';self.saved=[]
  self.s=SimpleNamespace(pk='session1',refresh_digest=token_digest(self.new),save=lambda **kw:self.saved.append(kw),**dict.fromkeys(FIELDS,''))
 def remember(self):remember(self.s,self.old,self.op,self.new,self.secret)
 def test_retry_returns_same_successor(self):
  self.remember();self.assertEqual(recover(self.s,self.old,self.op,self.secret),self.new);self.assertEqual(recover(self.s,self.old,self.op,self.secret),self.new);self.assertEqual(len(self.saved),1)
  self.assertNotIn(self.new,self.s.rotation_encrypted_refresh);self.assertNotEqual(self.op,self.s.rotation_operation_digest)
 def test_wrong_operation_or_previous_token(self):
  self.remember();self.assertIsNone(recover(self.s,self.old,'b'*43,self.secret));self.assertIsNone(recover(self.s,token_digest('older'),self.op,self.secret));self.assertIsNone(recover(self.s,self.old,None,self.secret))
 def test_wrong_session_and_key(self):
  self.remember()
  with self.assertRaises(RuntimeError):recover(self.s,self.old,self.op,'different')
  self.s.pk='session2'
  with self.assertRaises(RuntimeError):recover(self.s,self.old,self.op,self.secret)
 def test_corruption_never_returns_token(self):
  self.remember();self.s.rotation_encrypted_refresh='corrupt'
  with self.assertRaises(RuntimeError):recover(self.s,self.old,self.op,self.secret)
 def test_successor_must_remain_current(self):
  self.remember();self.s.refresh_digest=token_digest('third')
  with self.assertRaises(RuntimeError):recover(self.s,self.old,self.op,self.secret)
  with self.assertRaises(ValueError):self.remember()
 def test_legacy_rotation_removes_recovery(self):
  self.remember();remember(self.s,self.old,None,self.new,self.secret);self.assertIsNone(recover(self.s,self.old,self.op,self.secret));self.assertTrue(all(getattr(self.s,k)=='' for k in FIELDS))
 def test_replacement_and_clear(self):
  self.remember();self.s.refresh_digest=token_digest('third');remember(self.s,token_digest(self.new),'b'*43,'third',self.secret);self.assertIsNone(recover(self.s,self.old,self.op,self.secret));self.assertEqual(recover(self.s,token_digest(self.new),'b'*43,self.secret),'third');clear(self.s);self.assertIsNone(recover(self.s,token_digest(self.new),'b'*43,self.secret))
 def test_device_proof_binds_operation_and_nonce(self):
  k=Ed25519PrivateKey.generate();pub=b64(k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw));nonce='c'*43;b=rotation_binding(self.old,self.op);sig=b64(k.sign(challenge_bytes('refresh',nonce,pub,b)));check_proof(pub,sig,'refresh',nonce,b)
  for n,bind in [('d'*43,b),(nonce,rotation_binding(self.old,'b'*43)),(nonce,self.old)]:
   with self.assertRaises(ValueError):check_proof(pub,sig,'refresh',n,bind)
  self.assertEqual(rotation_binding(self.old,None),self.old)
  for op in ('','short','!'*43,123):
   with self.assertRaises(ValueError):rotation_binding(self.old,op)
class Wiring(unittest.TestCase):
 def test_server_atomic_rotation_and_revocation(self):
  s=(R/'backend/cwic/trust052.py').read_text();self.assertLess(s.index('successor=recover('),s.index('trust.refresh_replay'));self.assertIn('remember(s,digest,operation',s);self.assertIn('clear_rotation(s)',s);self.assertIn('select_for_update()',s)
 def test_journal_order_and_tombstone(self):
  a=(R/'mobile/lib/services/auth_api.dart').read_text();s=(R/'mobile/lib/services/session_storage_native.dart').read_text();self.assertLess(a.index("proof=await _proof('refresh'"),a.index('await SessionStorage.beginRotation'));self.assertLess(a.index('await SessionStorage.prepareRotation'),a.index('await SessionStorage.writeRefresh(nextRefresh)'));self.assertIn("if(bound=='revoked')return null",s);self.assertIn("'certificate_digest':null",s);self.assertIn("pending['next_digest']==digest",s);self.assertIn('versionCurrent && clockSafe',a)
