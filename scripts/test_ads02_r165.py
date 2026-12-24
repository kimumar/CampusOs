"""Portable source-contract tests for the M25C-assigned ADS02 overlay."""
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def read(path): return (ROOT/path).read_text(encoding='utf-8')

class ADS02SourceContracts(unittest.TestCase):
    def test_server_delivery_gate_checks_entitlement_privacy_assessment_and_focus(self):
        src=read('backend/accounts/campaign_delivery_r65.py')
        gate=src.split('def placement_context_allowed(',1)[1].split('\ndef permitted(',1)[0]
        self.assertIn("access['paid_access']",gate)
        self.assertIn("access['features'].get(FEATURE[placement])",gate)
        self.assertIn('privacy_ready(user)',gate)
        self.assertIn('if active(user,now):return False',gate)
        self.assertIn("GrowthFocusM03.objects.filter(user=user,state='open'",gate)
        self.assertIn('except (DatabaseError,ValueError,KeyError,TypeError,ObjectDoesNotExist,AttributeError)',gate)

    def test_serve_click_and_media_recheck_current_context(self):
        src=read('backend/accounts/campaign_delivery_r65.py')
        serve=src.split('def serve(',1)[1].split('\ndef click(',1)[0]
        click=src.split('def _interaction(',1)[1].split('\ndef metrics(',1)[0]
        media=src.split('def served_media(',1)[1]
        self.assertIn('placement_context_allowed(user,placement,now)',serve)
        self.assertIn('permitted(user,c.payload,row.payload[\'placement\'],now)',click)
        self.assertIn('permitted(user,c.payload,row.payload[\'placement\'],now)',media)
        self.assertIn('context_checked=True',serve)
        self.assertIn("row.payload['viewer']!=identity(user,row.payload['day'])",click)
        self.assertIn("now-row.created_at>timedelta(minutes=10)",media)

    def test_web_placement_space_is_suppressed_when_context_is_ineligible(self):
        web=read('backend/accounts/campus_life_web_r142.py')
        self.assertIn('delivery.placement_context_allowed(user,HOSTS[section])',web)
        self.assertIn('delivery.placement_context_allowed(fresh,HOSTS[section])',web)
        self.assertIn('context.update(placement_available=False,promotion=None)',web)
        endpoint=read('backend/accounts/group_d_views_r70.py')
        self.assertIn('@never_cache\n@api_view([\'POST\'])',endpoint)
        self.assertIn("delivery.serve(user,host,visit_id(p.get('visit')))",endpoint)

    def test_paid_students_keep_voluntary_deal_catalogue_but_not_unsolicited_ads(self):
        delivery=read('backend/accounts/campaign_delivery_r65.py')
        self.assertIn("if not access['features'].get(FEATURE[placement]):return False",delivery)
        self.assertIn("if access['paid_access']:return False",delivery)
        mobile=read('mobile/lib/screens/student_deals_r69.dart')
        self.assertIn("AuthApi.canOpenCwic('connect/')",mobile)
        self.assertIn('merchantDirectoryR69()',mobile)
        self.assertIn('Reviewed student offers',mobile)
        catalogue=read('backend/accounts/campus_life_r142.py')
        self.assertIn("elif section=='deals'",catalogue)
        self.assertIn("'merchants':directory(user,limit=limit),'offers':offers(user,limit=limit)",catalogue)
        self.assertNotIn("if access['paid_access']",catalogue)

    def test_mobile_does_not_request_placements_without_online_free_eligibility(self):
        widget=read('mobile/lib/widgets/sponsor_placement_r70.dart')
        self.assertIn('AuthApi.onlineSessionVerified',widget)
        self.assertIn('AuthApi.mayDisplayUnsolicitedAds',widget)
        self.assertNotIn('!AuthApi.hasUnlimitedAcademicUsage',widget)
        self.assertIn('Subscription055i.confirmedFree(account)',read('mobile/lib/services/auth_api.dart'))
        self.assertIn('if(!accessible || !visibleHost || revoked || loading || requested)return;',widget)
        self.assertIn('if(!accessible||revoked||ModalRoute.isCurrentOf(context)==false)return const SizedBox.shrink();',widget)
        self.assertIn('if(item==null)',widget)

    def test_ads_are_not_embedded_in_ai_private_chat_or_checkout_surfaces(self):
        for path in [
            'mobile/lib/screens/campus_ai_r161.dart',
            'mobile/lib/services/chat_vault_r161.dart',
            'mobile/lib/screens/subscription055i_screen.dart',
        ]:
            self.assertNotIn('SponsorPlacementR70',read(path),path)
        delivery=read('backend/accounts/campaign_delivery_r65.py')
        self.assertNotIn('send_push',delivery)
        self.assertNotIn('notification_service',delivery)

    def test_ad_responses_and_media_are_private_non_cacheable_and_bounded(self):
        endpoint=read('backend/accounts/group_d_views_r70.py')
        views=read('backend/accounts/campaign_views_r64.py')
        delivery=read('backend/accounts/campaign_delivery_r65.py')
        self.assertIn('@never_cache\n@api_view([\'POST\'])',endpoint)
        self.assertIn('@never_cache\n@login_required(login_url=\'/join/login/\')\n@require_http_methods([\'GET\'])\ndef served_creative',views)
        self.assertIn("response['Cache-Control']='private, no-store'",views)
        self.assertIn("sum(e['campaign']==cid for e in events)>=data['terms']['frequency']",delivery)
        self.assertIn("len(events)+internal_count>=config['daily_limit']",delivery)
        self.assertIn("seen_advertisers.count(advertiser_key(partner))>=config['advertiser_limit']",delivery)
        self.assertIn('found,result=_same_visit',delivery)
        self.assertIn("resource_lock('m27b-ad-delivery');svc.lock()",delivery)

if __name__=='__main__': unittest.main(verbosity=2)
