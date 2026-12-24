"""Current-policy negative and synthetic-boundary regression tests, no daemon."""
import json,unittest
from unittest.mock import patch
from accounts.ai_transition_rules_r177 import require_transport
from cwic.model_identity_r180 import MODEL
from cwic.inference_gateway_r136 import scope, AdmissionDenied
from cwic.academic_generation_r90 import LocalModelConnection
from cwic.model_admission_r96 import _fenced
from test_m18a_r136 import admitted, model_body, synthetic_reservations
from cwic.tutor_rules_r181 import validated_response

class ActualSuspension(unittest.TestCase):
    def test_no_env_override(self):
        with patch.dict('os.environ',{'CW_ACADEMIC_LOCAL_AI_R90':'1','CW_FREE_PROMO_INFERENCE_ENABLED':'1'}):
            with self.assertRaisesRegex(ValueError,'suspended'):require_transport()
            with patch('http.client.HTTPConnection.request') as send:
                with self.assertRaises(AdmissionDenied):LocalModelConnection('127.0.0.1',11434).request('POST','/api/generate',body=model_body(MODEL))
                send.assert_not_called()
    def test_approved_model_no_scope_while_suspended(self):
        with _fenced(lambda:None) as fence,patch('cwic.inference_gateway_r136._acquire_model_slot') as slot:
            with self.assertRaises(AdmissionDenied):
                with scope('paid_academic',MODEL,fence=fence,authorize=lambda:True,maximum=1):self.fail('unexpected admission')
            slot.assert_not_called()
    def test_retired_never_gets_slot_even_in_synthetic_policy(self):
        with synthetic_reservations('retired:q4') as policy, _fenced(lambda:None) as fence,patch('cwic.inference_gateway_r136._acquire_model_slot') as slot:
            with self.assertRaisesRegex(AdmissionDenied,'replacement model'):
                with scope('paid_academic','retired:q4',fence=fence,authorize=lambda:True,maximum=1,policy=policy):self.fail('unexpected admission')
            slot.assert_not_called()
    def test_malformed_and_thinking_denied_without_consuming_grant(self):
        with patch('http.client.HTTPConnection.request') as send,admitted('paid_academic',MODEL,fence=lambda:None,authorize=lambda:True,maximum=1):
            conn=LocalModelConnection('127.0.0.1',11434)
            for body in (None,'[]','invalid',json.dumps(dict(json.loads(model_body()),think=True)),model_body('retired:q4'),'x'*65537):
                with self.subTest(body=str(body)[:30]),self.assertRaises(AdmissionDenied):conn.request('POST','/api/generate',body=body)
            send.assert_not_called()
            conn.request('POST','/api/generate',body=model_body());self.assertEqual(send.call_count,1)
            with self.assertRaises(AdmissionDenied):conn.request('POST','/api/generate',body=model_body())
    def test_default_think_false(self):
        with patch('http.client.HTTPConnection.request') as send,admitted('paid_academic',MODEL,fence=lambda:None,authorize=lambda:True,maximum=1):
            body=json.loads(model_body());del body['think']
            LocalModelConnection('127.0.0.1',11434).request('POST','/api/generate',body=json.dumps(body))
            self.assertIs(json.loads(send.call_args.kwargs['body'])['think'],False)
    def test_no_policy_even_with_legacy_flags(self):
        from cwic.model_policy_r99 import configured_policy
        with patch.dict('os.environ',{'CW_ACADEMIC_LOCAL_AI_R90':'1','CW_ACADEMIC_LOCAL_REVIEW_R127':'legacy.json'}):self.assertIsNone(configured_policy())

class Followup(unittest.TestCase):
    def test_multiline_normalized(self):
        feedback={'feedback':'Revisit units.','hint':'Use SI units.','correction':'F = ma.','next_question':'Find the force\nfor a 2 kg mass.','difficulty':'reinforce'}
        r=validated_response({'done':True,'done_reason':'stop','response':json.dumps(feedback)},'assess',plus=True)
        self.assertEqual(r['practice_question'],'Find the force for a 2 kg mass.')
        self.assertIn('Next practice (reinforce): Find the force for a 2 kg mass.',r['answer'])

class Expiry(unittest.TestCase):
    def test_overlapping_sources_and_exact_boundary(self):
        from datetime import datetime,timezone,timedelta
        from types import SimpleNamespace
        from cwic.subscription_rules055i import snapshot
        now=datetime(2026,12,12,12,tzinfo=timezone.utc)
        u=SimpleNamespace(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,paid_until=now,google_paid_until=now+timedelta(seconds=1),complimentary_until=now,ambassador_until=None,trial_expires_at=now+timedelta(days=1),trial_started_at=now-timedelta(days=1),trial_duration_days=3,sponsored_until=None)
        self.assertTrue(snapshot(u,now)['paid_access']);self.assertEqual(snapshot(u,now)['paid_expires_at'],u.google_paid_until)
        ended=snapshot(u,now+timedelta(seconds=1));self.assertFalse(ended['paid_access']);self.assertTrue(ended['academic_access']);self.assertFalse(ended['features']['gigs']);self.assertIsNone(ended['paid_expires_at'])
        u.sponsored_until=now+timedelta(hours=1);self.assertTrue(snapshot(u,now+timedelta(seconds=1))['paid_access'])
        u.complimentary_lifetime=True;self.assertTrue(snapshot(u,now+timedelta(days=2))['paid_access']);self.assertIsNone(snapshot(u,now+timedelta(days=2))['paid_expires_at'])
        u.is_active=False;self.assertFalse(snapshot(u,now)['paid_access'])
