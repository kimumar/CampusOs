import json, unittest
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from types import SimpleNamespace
from cwic.generation_entitlement_r99 import eligible
from cwic.model_policy_r99 import validate_evidence,verify_installed,REQUIRED_CHECKS,configured_policy
from cwic.model_identity_r180 import MODEL, LICENSE, PUBLISHED_MANIFEST_PREFIX
from cwic.academic_generation_r90 import validate_output
from campus_gigs.beginner_rules_r82 import visible_vacancy_text,requirements_without_experience
from unittest.mock import patch
NOW=datetime(2026,12,10,tzinfo=timezone.utc)
DIGEST=PUBLISHED_MANIFEST_PREFIX+'1'*(64-len(PUBLISHED_MANIFEST_PREFIX))

def evidence(**kw):
    return {'version':1,'model':MODEL,'digest':DIGEST,'license':LICENSE,'evidence_sha256':'2'*64,'reviewed_at':NOW.isoformat(),'expires_at':(NOW+timedelta(days=1)).isoformat(),'checks':dict.fromkeys(REQUIRED_CHECKS,True),'limits':{'per_minute':3,'per_day':30},'runtime_version':'0.40.21',**kw}
class GroupBR99(unittest.TestCase):
    def test_lifetime_and_account_boundary(self):
        user=SimpleNamespace(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=True)
        self.assertTrue(eligible(user,NOW));user.is_active=False;self.assertFalse(eligible(user,NOW));user.is_active=True;user.email_verified=False;self.assertFalse(eligible(user,NOW));self.assertFalse(eligible(None,NOW))
    def test_model_disabled_without_evidence(self):
        with patch.dict('os.environ',{'CW_ACADEMIC_LOCAL_AI_R90':'1','CW_ACADEMIC_LOCAL_MODEL_R90':MODEL,'CW_ACADEMIC_LOCAL_ACCEPTANCE_R99':''}):self.assertIsNone(configured_policy(NOW))
    def test_acceptance_fail_closed(self):
        self.assertEqual(validate_evidence(evidence(),MODEL,NOW)['digest'],DIGEST)
        for data in (evidence(digest='bad'),evidence(expires_at=NOW.isoformat()),evidence(expires_at=(NOW+timedelta(days=32)).isoformat()),evidence(checks=dict.fromkeys(REQUIRED_CHECKS,False)),evidence(limits={'per_minute':4,'per_day':30}),evidence(model='cloud')):
            with self.assertRaises(ValueError):validate_evidence(data,MODEL,NOW)
    def test_actual_inventory_pin(self):
        class Conn:
            version='0.40.21'
            def __init__(self,host,port,timeout):assert (host,port)==('127.0.0.1',11434)
            def request(self,method,path):self.path=path
            def getresponse(self):return self
            status=200
            def read(self,n):return json.dumps({'models':[{'name':MODEL,'digest':DIGEST}]} if self.path=='/api/tags' else {'version':self.version}).encode()
            def close(self):pass
        policy=validate_evidence(evidence(),MODEL,NOW)
        verify_installed(policy,connection=Conn)
        Conn.version='0.40.14'
        with self.assertRaises(ValueError):verify_installed(policy,connection=Conn)
        Conn.version='0.40.21';Conn.read=lambda self,n:json.dumps({'models':[{'name':'qwen3.5:2b-q4_K_M','digest':'1'*64}]} if self.path=='/api/tags' else {'version':self.version}).encode()
        with self.assertRaises(ValueError):verify_installed(policy,connection=Conn)
    def test_grounded_draft_digest(self):
        excerpt='A measured observation is not a prediction of future academic grades.'
        out=validate_output({'done':True,'done_reason':'stop','response':json.dumps({'answer':'Check the observation.','evidence':'observation is not a prediction','practice_question':''})},excerpt,'explain')
        self.assertEqual(out['source_sha256'],sha256(excerpt.encode()).hexdigest());self.assertEqual(out['evidence_start'],excerpt.index(out['evidence']));self.assertFalse(out['verified'])
    def test_hidden_qualifications_not_visible(self):
        hidden='<div hidden><h2>Requirements</h2><p>Strong communication skills</p><p>Basic computer literacy</p></div>'
        prefix='<main><h1>Support specialist</h1><p>We provide customer support services and process requests throughout the day.</p>'
        for attrs in ('hidden','aria-hidden="true"','style="display: none"','inert','class="d-none"'):
            raw=(prefix+hidden.replace('hidden',attrs)+'</main>').encode();self.assertIsNone(visible_vacancy_text(raw,'Support specialist'))
        raw=(prefix+hidden.replace(' hidden','')+'<p>Ability to work in a team</p></main>').encode();self.assertTrue(requirements_without_experience(visible_vacancy_text(raw,'Support specialist')))
