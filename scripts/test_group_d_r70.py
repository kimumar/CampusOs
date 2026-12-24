"""Executable portable rules and explicit source integration checks; not native ORM tests."""
import base64,sys,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.group_d_rules_r70 import TYPES,MODES,configuration,ranks,deal,proof,PROOF_MAX

class GroupD70(unittest.TestCase):
    def config(self,kind='general_knowledge',mode='individual',maximum=100,minimum=1,limit=10,cash=100,noncash='Certificate'):
        return configuration(kind,mode,maximum,minimum,limit,'Independent reviewed criteria',cash,noncash)
    def test_all_approved_types_and_modes(self):
        self.assertEqual(len(TYPES),12);self.assertEqual(len(MODES),4)
        for kind in TYPES:self.assertEqual(self.config(kind,'university' if kind=='battle_of_universities' else 'individual')['kind'],kind)
        for mode in MODES:self.assertEqual(self.config(mode=mode)['mode'],mode)
    def test_invalid_config(self):
        for params in ({'kind':'unknown'},{'kind':'battle_of_universities','mode':'team'},{'minimum':2},{'limit':0},{'maximum':True},{'cash':-1},{'noncash':' '*4}):
            with self.subTest(params=params),self.assertRaises(ValueError):self.config(**params)
    def test_normalization_uses_every_member_including_zero(self):
        roster={'a':'Large','b':'Large','c':'Small'}
        result=ranks(roster,{'a':100,'c':60},1,100)
        self.assertEqual([(r['group'],r['rank'],r['numerator'],r['denominator']) for r in result],[('Small',1,60,1),('Large',2,50,1)])
    def test_ties_and_exact_fraction(self):
        r=ranks({'a':'A','b':'A','c':'A','d':'B','e':'B','f':'B','g':'C'},{'a':10,'d':10,'g':1},1,100)
        self.assertEqual([(x['rank'],x['numerator'],x['denominator']) for x in r],[(1,10,3),(1,10,3),(3,1,1)])
    def test_minimum_and_nonpositive(self):
        r=ranks({'a':'A','b':'A','c':'B'},{'c':100},2,100)
        self.assertEqual(len(r),1);self.assertEqual(r[0]['positive'],[])
    def test_invalid_scores(self):
        for values in ({'b':1},{'a':101},{'a':True},{'a':-1}):
            with self.assertRaises(ValueError):ranks({'a':'A'},values,1,100)
    def test_offer_expiry(self):
        now=datetime.now(timezone.utc)
        self.assertEqual(deal('Title','Details','Terms',now+timedelta(seconds=1),now)['title'],'Title')
        for value in (None,now,now-timedelta(seconds=1),now.replace(tzinfo=None)):
            with self.assertRaises(ValueError):deal('Title','Details','Terms',value,now)
    def test_proof_duplicate_text_normalization_and_file_digest(self):
        self.assertEqual(proof('  SAME   text')['digest'],proof('same text')['digest'])
        raw=b'%PDF-fixture';encoded=base64.b64encode(raw).decode();a=proof('One',encoded);b=proof('Another',encoded)
        self.assertEqual(a['digest'],b['digest']);self.assertEqual(a['size'],len(raw));self.assertEqual(a['ext'],'pdf')
    def test_proof_bounds_and_file_type(self):
        for value in ('?',base64.b64encode(b'<script>').decode(),base64.b64encode(b'%PDF-'+b'a'*PROOF_MAX).decode()):
            with self.assertRaises(ValueError):proof('Fixture',value)
    def test_every_financial_award_consumer_and_commitment(self):
        for f in ('campaign_finance_r65.py','campaign_noncash_r66.py','ambassador_prize_r68.py'):
            self.assertIn('authorize_award(', (ROOT/'backend/accounts'/f).read_text())
        for f in ('campaign_finance_r65.py','campaign_deductions_r68.py','ambassador_prize_r68.py'):
            self.assertIn('committed_cash(', (ROOT/'backend/accounts'/f).read_text())
    def test_route_host_and_activation_contract(self):
        settings=(ROOT/'backend/config/settings.py').read_text();service=(ROOT/'backend/accounts/group_d_r70.py').read_text();views=(ROOT/'backend/accounts/group_d_views_r70.py').read_text()
        for gate in ('CW_GROUP_D_RELEASE_ACCEPTED','CW_GROUP_D_CHALLENGES_ENABLED','CW_GROUP_D_PAID_PLACEMENTS_ENABLED'):
            self.assertIn(f'os.environ.get("{gate}","0")',settings)
        self.assertIn('def release_ready()',service);self.assertIn('CW_REQUEST_PROOF_REQUIRED',service)
        self.assertIn("fresh_content_state(u,'connect')",views);self.assertNotIn('paid_access',views)
        for file,placement in [('academic_report_screen.dart','weekly_report'),('academic_intelligence_m02.dart','exam_rescue'),('home_screen.dart','daily_missions'),('campus_life_screen056.dart','campus_life'),('sponsored_challenges_r70.dart','events')]:
            self.assertIn(f"placement:'{placement}'",(ROOT/'mobile/lib/screens'/file).read_text())
        self.assertIn('if access[\'paid_access\']:return False',(ROOT/'backend/accounts/campaign_delivery_r65.py').read_text())
    def test_retention_and_evidence_boundary_contract(self):
        views=(ROOT/'backend/accounts/group_d_views_r70.py').read_text();service=(ROOT/'backend/accounts/group_d_r70.py').read_text();retention=(ROOT/'backend/cwic/retention_inventory_m08.py').read_text()
        self.assertIn('not owner(request) or not fresh(request)',views);self.assertIn('application/octet-stream',views);self.assertIn("del data['encoded']",service)
        self.assertIn('unlinked_identity_reference',retention);self.assertIn("Cast('payload'",retention);self.assertIn("review_digest==e.payload['digest']",service)

if __name__=='__main__':unittest.main()
