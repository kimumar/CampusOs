from pathlib import Path
import importlib.util
import unittest

ROOT=Path(__file__).resolve().parents[1]

def read(path):
    return (ROOT/path).read_text(encoding='utf-8')

spec=importlib.util.spec_from_file_location('platform_checkout_rules_m25c',ROOT/'backend/accounts/platform_checkout_rules_m25c.py')
rules=importlib.util.module_from_spec(spec);spec.loader.exec_module(rules)

class PlatformCheckoutRules(unittest.TestCase):
    def test_default_play_billing_mode_preserves_existing_purchase_readiness(self):
        self.assertEqual(rules.google_play_purchase_policy(distribution='store',mode='billing',public_url='https://campuswalk.com'),
            {'mode':'billing','new_purchases_allowed':True,'website_upgrade_origin':None})

    def test_consumption_only_suspends_new_purchases_but_returns_only_verified_origin_text(self):
        result=rules.google_play_purchase_policy(distribution='store',mode='consumption_only',public_url='https://campuswalk.com/')
        self.assertEqual(result,{'mode':'consumption_only','new_purchases_allowed':False,'website_upgrade_origin':'https://campuswalk.com'})

    def test_non_play_distribution_never_starts_new_play_purchase(self):
        for profile in ('private-hardware','compat-online'):
            with self.subTest(profile=profile):
                result=rules.google_play_purchase_policy(distribution=profile,mode='billing',public_url='https://campuswalk.com')
                self.assertEqual(result,{'mode':'not_applicable','new_purchases_allowed':False,'website_upgrade_origin':None})

    def test_invalid_mode_fails_closed(self):
        for mode in ('',None,'enabled','external','consumption-only'):
            with self.subTest(mode=mode),self.assertRaises(ValueError):rules.validate_play_purchase_mode(mode)

    def test_untrusted_or_non_origin_urls_never_become_play_text(self):
        invalid=(
            '',None,'http://campuswalk.example','https://user@campuswalk.example',
            'https://campuswalk.com/path','https://campuswalk.com/billing/',
            'https://campuswalk.com?x=1','https://campuswalk.com#frag',
            'https://campuswalk.com:444','https://localhost','https://127.0.0.1',
            'https://campuswalk.invalid','https://campuswalk.test','not-a-url'
        )
        for value in invalid:
            with self.subTest(value=value):self.assertIsNone(rules.verified_public_origin(value))

class M25CSourceContracts(unittest.TestCase):
    def test_google_purchase_gate_does_not_disable_existing_verification(self):
        billing=read('backend/accounts/google_billing_m01.py')
        live=read('backend/accounts/google_live_m01.py')
        views=read('backend/accounts/commerce_views_m01.py')
        self.assertIn('google_play_purchase_policy(',billing)
        self.assertIn('website_checkout_ready=False',billing)
        self.assertIn('website_checkout_ready=bool(',billing)
        settings=read('backend/config/settings.py')
        self.assertIn('CW_GOOGLE_PLAY_PURCHASE_MODE',settings)
        self.assertIn("'purchase_allowed':purchase_allowed",billing)
        reserve=live.split('def reserve(',1)[1].split('\ndef project(',1)[0]
        self.assertIn("not status['purchase_allowed']",reserve)
        verify=live.split('def verify_live(',1)[1].split('\ndef ',1)[0]
        self.assertIn('prior=CommerceReceiptM01.objects.filter',verify)
        self.assertIn('allow_known_refresh(',verify)
        self.assertIn('GoogleOrderM01',verify)
        verify_view=views.split('def play_verify(',1)[1].split('\n@',1)[0]
        self.assertIn('verify_purchase(request.user',verify_view)
        self.assertNotIn("purchase_allowed",verify_view)
        self.assertIn('restore',read('mobile/lib/widgets/play_billing_m01.dart').lower())

    def test_store_and_web_checkout_paths_are_mutually_exclusive(self):
        sub=read('backend/accounts/subscription055i.py')
        self.assertIn("CW_TRUST_DISTRIBUTION','store')=='store':return None",sub)
        self.assertIn("CW_SUBSCRIPTION_EXTERNAL_CHECKOUT",sub)
        self.assertIn('checkout_configured()',sub)
        self.assertIn('distribution_profile',sub)
        urls=read('backend/config/urls.py')
        self.assertIn("path(\"billing/\", web_portal.billing",urls)
        self.assertIn("path(\"billing/webhook/\", web_portal.paystack_webhook",urls)
        portal=read('backend/accounts/web_portal.py')
        self.assertIn("signing.dumps({'account':str(request.user.pk)",portal)
        self.assertIn("signing.loads(raw,salt='cw-subscription-quote-v1',max_age=600)",portal)
        self.assertIn("quote.get('account')!=str(user.pk)",portal)
        self.assertIn("quote.get('monthly')!=base_amount",portal)
        self.assertIn("webhook_reference(request.body",portal)
        self.assertIn("confirmed_receipt(data,payment.external_reference",portal)
        mobile=read('mobile/lib/screens/subscription055i_screen.dart')
        self.assertIn('websiteCheckoutAllowed(',mobile)
        self.assertIn('defaultTargetPlatform==TargetPlatform.iOS',mobile)
        self.assertIn('LaunchMode.platformDefault',mobile)

    def test_consumption_only_ui_is_plain_text_and_never_an_external_action(self):
        dart=read('mobile/lib/widgets/play_billing_m01.dart')
        helper=read('mobile/lib/services/subscription055i.dart')
        self.assertIn('Text(consumptionInstruction)',dart)
        self.assertIn("mode=='consumption_only'",dart)
        self.assertIn('playConsumptionInstruction',helper)
        self.assertNotIn('launchUrl',dart)
        self.assertNotIn('url_launcher',dart)
        self.assertNotIn('SelectableText(consumptionInstruction)',dart)

    def test_paid_career_content_is_gated_on_all_server_entry_points(self):
        remote=read('backend/accounts/remote_enforcement_rules_r36.py')
        self.assertIn("'/api/v1/gigs/': 'gigs'",remote)
        self.assertIn("'/api/v1/cwic/opportunities/': 'opportunities'",remote)
        gigs=read('backend/campus_gigs/views.py')
        self.assertIn('@permission_classes([HasGigsPremium])',gigs)
        cwic=read('backend/cwic/views.py')
        self.assertIn('if not opportunity_access(request):return opportunity_private(status=403)',cwic)
        web_gigs=read('backend/accounts/student_web_r133.py')
        self.assertLess(web_gigs.index('denied=_gigs_gate(request)'),web_gigs.index('result=catalogue('))
        web_opps=read('backend/accounts/student_opportunities_r137.py')
        self.assertLess(web_opps.index('denied=_gate(request)'),web_opps.index('response={\'browse\':opportunity_catalogue'))
        assistant=read('backend/cwic/career_assistant_r137.py')
        self.assertIn('_fresh_user(user,current,spec.feature)',assistant)
        self.assertGreaterEqual(assistant.count('_fresh_user(user,current,spec.feature)'),2)

    def test_search_inbox_and_push_do_not_leak_opportunity_content_to_free(self):
        search=read('backend/cwic/ecosystem055n.py')
        self.assertIn("if searchable('opportunities'):",search)
        inbox=read('backend/cwic/notification053.py')
        self.assertIn("permits_feature_content(request.user,'opportunities',now)",inbox)
        push=read('backend/cwic/push054.py')
        self.assertIn('permits_feature_content(endpoint.session.user,feature,now)',push)

    def test_locked_previews_have_no_live_inventory_or_counts_and_one_opportunity_cta(self):
        template=read('backend/accounts/templates/accounts/student_web_r133.html')
        locked=template.split("screen == 'opportunity_locked'",1)[1].split('{% elif',1)[0]
        gigs_locked=template.split("screen == 'locked'",1)[1].split("{% elif screen == 'legal'",1)[0]
        for forbidden in ('results','category','count','source_url','deadline','item.','job_id','opportunity_id','verified_total'):
            self.assertNotIn(forbidden,locked)
            self.assertNotIn(forbidden,gigs_locked)
        promo=read('mobile/lib/screens/career_promo_m24.dart')
        for forbidden in ('AuthApi.gigs','AuthApi.cwic','source_url','deadline','total','results'):
            self.assertNotIn(forbidden,promo)
        network=read('mobile/lib/screens/campus_network050.dart')
        self.assertIn('promotion: module == CampusModule055nf.opportunities',network)
        self.assertIn('CareerPromoM24(opportunities:true)',network)

    def test_private_api_and_browser_responses_are_not_cacheable(self):
        middleware=read('backend/cwic/trust_logs055g.py')
        self.assertIn("request.path.startswith('/api/v1/')",middleware)
        self.assertIn("request.path.startswith('/app/')",middleware)
        self.assertIn("response['Cache-Control']='private, no-store, max-age=0'",middleware)


    def test_website_checkout_uses_signed_account_bound_quote_and_server_price(self):
        web=read('backend/accounts/web_portal.py')
        billing=web.split('def billing(request):',1)[1].split('\ndef _confirm_payment',1)[0]
        self.assertIn("signing.loads(raw,salt='cw-subscription-quote-v1',max_age=600)",billing)
        self.assertIn("quote.get('account')!=str(user.pk)",billing)
        self.assertIn("new_sale_price(business,plan,intro_eligible=eligible)",billing)
        self.assertIn("quote.get('monthly')!=base_amount",billing)
        self.assertIn("SubscriptionPayment.objects.create(user=user,plan=plan,amount_ngn=charged_amount,quoted_amount_ngn=charged_amount",billing)
        self.assertNotIn("request.POST.get('amount'",billing)
        self.assertIn("checkout_allowed('paystack',base_amount*100)",billing)

    def test_paystack_activation_requires_provider_verified_reference_amount_and_identity(self):
        web=read('backend/accounts/web_portal.py')
        confirm=web.split('def _confirm_payment(payment):',1)[1].split('\n@login_required',1)[0]
        self.assertIn("data=provider_verify(payment.external_reference)",confirm)
        self.assertIn("confirmed_receipt(data,payment.external_reference,payment.amount_ngn*100,payment.user.email",confirm)
        self.assertIn("verify_recorded_payment(payment.pk,provider_confirmed=True)",confirm)
        service=read('backend/accounts/paystack_service.py')
        self.assertIn("def checkout_configured()",service)
        self.assertIn("def verify(reference)",service)
        self.assertIn("webhook_reference(request.body,request.headers.get('X-Paystack-Signature'",web)

    def test_play_mode_blocks_only_new_reservations_and_preserves_existing_lifecycle(self):
        billing=read('backend/accounts/google_billing_m01.py')
        self.assertIn("purchase_mode=getattr(settings,'CW_GOOGLE_PLAY_PURCHASE_MODE','billing')",billing)
        self.assertIn("'purchase_suspended':not (allows('google') and platform_policy['new_purchases_allowed'])",billing)
        live=read('backend/accounts/google_live_m01.py')
        reserve=live.split('def reserve(',1)[1].split('\ndef project(',1)[0]
        self.assertGreaterEqual(reserve.count("not status['purchase_allowed']"),2)
        verify=live.split('def verify_live(',1)[1].split('\ndef reconcile(',1)[0]
        self.assertIn('allow_known_refresh(',verify)
        self.assertIn('CommerceReceiptM01.objects.get_or_create',verify)
        self.assertIn('GoogleOrderM01.objects.get_or_create',verify)
        self.assertIn('record_verified_refund',verify)
        self.assertNotIn("purchase_allowed",verify)
        self.assertIn("verify_live(row.receipt.user,token,reconcile_existing=True)",live)

    def test_server_entitlement_snapshot_is_the_shared_access_authority(self):
        sub=read('backend/accounts/subscription055i.py')
        self.assertIn('result=decisions(user,now)',sub)
        self.assertIn("result['entitlement_version']=",sub)
        rules=read('backend/cwic/subscription_rules055i.py')
        self.assertIn('def snapshot(',rules)
        remote=read('backend/accounts/remote_enforcement_rules_r36.py')
        self.assertIn("'/api/v1/gigs/': 'gigs'",remote)
        self.assertIn("'/api/v1/cwic/opportunities/': 'opportunities'",remote)
        mobile=read('mobile/lib/screens/subscription055i_screen.dart')
        self.assertIn("final raw = dashboard['subscription']",mobile)
        self.assertIn("result['entitlements_snapshot'] = dashboard['entitlements']",mobile)

    def test_checkout_modes_keep_platform_actions_mutually_exclusive(self):
        dart=read('mobile/lib/widgets/play_billing_m01.dart')
        self.assertIn("if (mode!='consumption_only' && mode!='not_applicable') FilledButton",dart)
        self.assertIn("OutlinedButton(onPressed: busy ? null : restore",dart)
        screen=read('mobile/lib/screens/subscription055i_screen.dart')
        self.assertIn("isIos:!kIsWeb && defaultTargetPlatform==TargetPlatform.iOS",screen)
        self.assertIn("if (state != 'lifetime' && state != 'complimentary' && state != 'sponsored' && _websiteCheckoutAllowed",screen)
        self.assertIn("if (current['distribution_profile']=='store' && !kIsWeb && defaultTargetPlatform==TargetPlatform.iOS)",screen)

if __name__=='__main__':unittest.main(verbosity=2)
