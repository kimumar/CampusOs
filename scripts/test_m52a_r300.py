import hashlib,json,sys,unittest,copy
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from cwic.academic_knowledge_r300 import *
NOW=datetime(2026,12,14,tzinfo=timezone.utc)

def fixture(provider='wikipedia'):
    wp=provider=='wikipedia'; g=dict(slot=0,approved=True,scope='public_academic',provider=provider,license='CC-BY-SA-4.0' if wp else 'CC0-1.0',source_url='https://en.wikipedia.org/wiki/Example' if wp else 'https://www.wikidata.org/wiki/Q123',license_evidence_url='https://en.wikipedia.org/wiki/Example' if wp else 'https://www.wikidata.org/wiki/Wikidata:Licensing',reviewed_at='2026-12-13T00:00:00Z',expires_at='2026-12-15T00:00:00Z',sha256='0'*64,source_sha256='0'*64,format='mediawiki_query' if wp else 'wikidata_entity',identifier='Example' if wp else 'Q123',discipline='Science',attribution='Synthetic reviewer fixture')
    if wp: obj={'query':{'pages':[{'ns':0,'pageid':123,'title':'Example','extract':'Synthetic study text.','revisions':[{'revid':456,'timestamp':'2026-12-12T00:00:00Z'}]}]}}
    else: obj={'entities':{'Q123':{'id':'Q123','type':'item','labels':{'en':{'language':'en','value':'Example'}},'descriptions':{'en':{'language':'en','value':'Synthetic study text.'}},'lastrevid':456,'modified':'2026-12-12T00:00:00Z'}}}
    raw=canonical(obj);g['source_sha256']=digest(raw);g['sha256']=digest(normalize(raw,g));return g,raw

class Review(unittest.TestCase):
    def setUp(self):self.g,self.raw=fixture()
    def config(self,**kw):return grants(json.dumps([{**self.g,**kw}]),NOW)
    def test_wikipedia(self):
        g=self.config()[0];p=prepare(self.raw,g,NOW);self.assertEqual(reviewed_rows(p,g,NOW)[0]['revision'],'456');self.assertIn('prop=extracts%7Crevisions',request_url(g))
    def test_wikidata(self):
        g,raw=fixture('wikidata');g=grants(json.dumps([g]),NOW)[0];self.assertEqual(reviewed_rows(prepare(raw,g,NOW),g,NOW)[0]['id'],'wd:Q123');self.assertIn('ids=Q123',request_url(g))
    def test_manual_government_pack(self):
        p=prepare(self.raw,self.g,NOW);g={**self.g,'provider':'nigeria','format':'reviewed_pack','license':'CC-BY-4.0','source_url':'https://www.nigerianstat.gov.ng/synthetic','license_evidence_url':'https://www.nigerianstat.gov.ng/synthetic-license','source_sha256':digest(p)};g=grants(json.dumps([g]),NOW)[0];self.assertEqual(prepare(p,g,NOW),p)
        with self.assertRaises(ValueError):request_url(g)
    def test_default_disabled(self):self.assertEqual(grants('',NOW),{})
    def test_raw_change(self):
        with self.assertRaises(ValueError):prepare(self.raw+b' ',self.g,NOW)
    def test_pack_change(self):
        with self.assertRaises(ValueError):prepare(self.raw,{**self.g,'sha256':'0'*64},NOW)
    def test_wrong_identity(self):
        with self.assertRaises(ValueError):self.config(identifier='Other')
    def test_wrong_license(self):
        with self.assertRaises(ValueError):self.config(license='CC0-1.0')
    def test_private_grant(self):
        with self.assertRaises(ValueError):self.config(scope='private')
    def test_expired(self):self.assertEqual(self.config(expires_at='2026-12-14T00:00:00Z'),{})
    def test_excess_expiry(self):
        with self.assertRaises(ValueError):self.config(expires_at='2027-12-14T00:00:00Z')
    def test_slot_bounds(self):
        for bad in (-1,8,True):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.config(slot=bad)
        self.assertEqual(len({slot_key(i) for i in range(SLOTS)}),SLOTS);self.assertLessEqual(SLOTS*PACK_LIMIT,20_000_000)
    def test_duplicate_slot(self):
        with self.assertRaises(ValueError):grants(json.dumps([self.g,self.g]),NOW)
    def test_duplicate_fields(self):
        with self.assertRaises(ValueError):grants('[{"slot":0,"slot":1}]',NOW)
    def test_bad_provider_payload(self):
        x=json.loads(self.raw);x['query']['pages'].append(x['query']['pages'][0]);raw=canonical(x)
        with self.assertRaises(ValueError):normalize(raw,{**self.g,'source_sha256':digest(raw)})
    def test_html_and_bidi(self):
        for summary in ('<script>bad</script>','bad\u202e'):
            x=json.loads(self.raw);x['query']['pages'][0]['extract']=summary;raw=canonical(x)
            with self.assertRaises(ValueError):normalize(raw,{**self.g,'source_sha256':digest(raw)})
    def test_source_limit(self):
        with self.assertRaises(ValueError):normalize(b'x'*(SOURCE_LIMIT+1),self.g)
    def rows(self):return reviewed_rows(prepare(self.raw,self.g,NOW),self.g,NOW)
    def test_exact_selection(self):
        out=select('example',self.rows());self.assertIn('Synthetic study text.',out);self.assertIn('CC-BY-SA-4.0',out);self.assertIsNone(select('different',self.rows()))
    def test_cross_source_conflict(self):
        rows=self.rows();self.assertIn('different summaries',select('Example',rows+[{**rows[0],'summary':'Other claim.'}]))
    def test_cross_discipline(self):
        rows=self.rows();self.assertIn('ambiguous',select('Example',rows+[{**rows[0],'discipline':'Other'}]))
    def test_duplicate_attribution(self):
        rows=self.rows();self.assertEqual(select('Example',rows),select('Example',rows*3))
    def test_grant_changes_identity(self):self.assertNotEqual(grant_key(self.g),grant_key({**self.g,'expires_at':'2026-12-16T00:00:00Z'}))
    def test_review_metadata(self):
        with self.assertRaises(ValueError):reviewed_rows(prepare(self.raw,self.g,NOW),{**self.g,'discipline':'Other'},NOW)
    def test_gate_wiring_static(self):
        s=(ROOT/'backend/cwic/chat_service_r161.py').read_text();part=s[s.index('if wants_research('):s.index("    partial=''",s.index('if wants_research('))];self.assertLess(part.index("if not initial_paid"),part.index('reviewed_lookup(parsed[1])'));self.assertLess(part.index("if data.get('research_consent') is not True"),part.index('reviewed_lookup(parsed[1])'));self.assertLess(part.index('usage=reserve(u,request_id=request_id,payload=data)'),part.index('reviewed_lookup(parsed[1])'))
class ResearchConsumer(unittest.TestCase):
    def setUp(self):
        from unittest.mock import Mock,patch
        from types import ModuleType,SimpleNamespace
        from cwic import chat_service_r161 as service,academic_research_m39c as research
        self.service=service;self.research=research;self.actor=object();self.paid=True
        self.authorize=Mock(return_value=True);self.generate=Mock(side_effect=AssertionError('generation forbidden'))
        self.debit=Mock(return_value={'remaining':29});self.lookup=Mock(return_value='Reviewed fixture');self.stamp=Mock(return_value=((0,'approved'),));self.metric=Mock();self.network=Mock(side_effect=AssertionError('unexpected network'))
        def mod(name,**attrs):
            m=ModuleType(name);m.__dict__.update(attrs);return m
        mods={'cwic.access056':mod('cwic.access056',decisions=lambda u:{'paid_access':self.paid}), 'cwic.feature_gateway_r158':mod('cwic.feature_gateway_r158',generation_owner=lambda u,k:self.actor if self.paid else None), 'cwic.academic_knowledge_store_r300':mod('cwic.academic_knowledge_store_r300',registry_stamp=self.stamp,lookup=self.lookup), 'django':mod('django'), 'django.utils':mod('django.utils',timezone=SimpleNamespace(now=lambda:NOW)), 'cwic.capacity_m27b':mod('cwic.capacity_m27b',sampled_logical_metric=self.metric)}
        for p in [patch.dict(sys.modules,mods),patch.object(service,'owner',lambda u:u),patch.object(service,'authority',lambda u:('account','epoch')),patch.object(service,'reserve',self.debit),patch.object(research,'enabled',return_value=False),patch.object(research,'research',self.network)]:p.start();self.addCleanup(p.stop)
    def turn(self,consent=True):
        return self.service.turn(self.actor,{'action':'ask','question':'research public sources: Example','previous':None,'research_consent':consent},self.authorize,self.generate,request_id='11111111-1111-4111-8111-111111111111')
    def test_paid_cached_turn(self):
        out=self.turn();self.assertEqual(out['answer'],'Reviewed fixture');self.assertFalse(out['generated']);self.debit.assert_called_once();self.lookup.assert_called_once_with('Example');self.metric.assert_called_once();self.network.assert_not_called();self.generate.assert_not_called()
    def test_free_remains_blocked(self):
        self.paid=False;out=self.turn();self.assertIn('Plus',out['answer']);self.lookup.assert_not_called();self.debit.assert_called_once_with(self.actor,consume=False)
    def test_no_consent(self):
        self.assertIn('consent',self.turn(False)['answer']);self.lookup.assert_not_called();self.metric.assert_not_called()
    def test_revocation(self):
        self.stamp.side_effect=[((0,'approved'),),()]
        with self.assertRaises(PermissionError):self.turn()
        self.metric.assert_not_called();self.network.assert_not_called()
    def test_miss_no_network(self):
        self.lookup.return_value=None;self.assertIn('not enabled',self.turn()['answer']);self.debit.assert_called_once();self.network.assert_not_called()
    def test_account_changed(self):
        self.authorize.side_effect=[True,True,False]
        with self.assertRaises(PermissionError):self.turn()
        self.lookup.assert_not_called();self.metric.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
