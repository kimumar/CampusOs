import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/subscription055i.dart';

void main() {
  test('current premium has exact expiry, requires a timezone and ignores independent Gigs switch', () {
    final now=DateTime.utc(2026,12,12,12);
    Map<String,dynamic> account(Object? expiry,{bool paid=true,bool lifetime=false})=>{'subscription':{'paid_access':paid,'lifetime':lifetime,'paid_expires_at':expiry,'features':{'gigs':false,'academics':true}}};
    expect(Subscription055i.currentPremium(account('2026-12-12T13:00:00+01:00'),now),false);
    expect(Subscription055i.currentPremium(account('2026-12-12T13:00:01+01:00'),now),true);
    expect(Subscription055i.currentPremium(account('2026-12-12T13:00:00'),now),false);
    expect(Subscription055i.currentPremium(account(null),now),false);
    expect(Subscription055i.currentPremium(account(null,lifetime:true),now),true);
    expect(Subscription055i.currentPremium(account(null,paid:false,lifetime:true),now),false);
  });
  test('sponsored access uses a distinct label and authoritative feature policy', () {
    expect(Subscription055i.label('sponsored'), 'Sponsored Campus Walk Plus');
    expect(Subscription055i.permits({'subscription': {'features': {'gigs': true}}}, 'gigs'), true);
  });
  test('authoritative monthly-only price; legacy quarterly fields are ignored', () {
    expect(Subscription055i.prices(null), 'Connect to retrieve current monthly prices');
    expect(Subscription055i.prices({'monthly_price_ngn': 1000, 'quarterly_price_ngn': 3000}), '₦1000 monthly');
    expect(Subscription055i.prices({'monthly_price_ngn': 1000, 'monthly_sales_enabled': false}), 'New purchases temporarily paused');
  });
  test('intro offer is account specific', () {
    final account = {'monthly_price_ngn': 1000, 'subscription': {'intro_eligible': true, 'monthly_intro_price_ngn': 300}};
    expect(Subscription055i.prices(account), '₦300 first month, then ₦1000/month');
  });
  test('server deny cannot be overridden by display', () {
    final account = {'subscription': {'features': {'academics': false, 'connect': true}}};
    expect(Subscription055i.permits(account, 'academics'), false);
    expect(Subscription055i.permits(account, 'connect'), true);
    expect(Subscription055i.permits(account, 'unknown'), false);
  });
  test('checkout requires HTTPS exact path and no credentials or query', () {
    expect(Subscription055i.checkoutUri('https://example.test/billing/'), isNotNull);
    for (final invalid in ['http://example.test/billing/', 'https://u:p@example.test/billing/', 'https://example.test/billing/?token=x', 'https://example.test/other/', 'https://example.test:444/billing/']) {
      expect(Subscription055i.checkoutUri(invalid), isNull);
    }
  });

  test('website checkout CTA is available only on web/PWA or Android direct APK', () {
    const url='https://campuswalk.example/billing/';
    expect(Subscription055i.websiteCheckoutAllowed(isWeb:true,isAndroid:false,isIos:false,raw:url),isTrue);
    expect(Subscription055i.websiteCheckoutAllowed(isWeb:false,isAndroid:true,isIos:false,raw:url),isTrue);
    expect(Subscription055i.websiteCheckoutAllowed(isWeb:false,isAndroid:false,isIos:true,raw:url),isFalse);
    expect(Subscription055i.websiteCheckoutAllowed(isWeb:false,isAndroid:false,isIos:false,raw:url),isFalse);
    expect(Subscription055i.websiteCheckoutAllowed(isWeb:true,isAndroid:false,isIos:false,raw:'http://campuswalk.example/billing/'),isFalse);
  });

  test('Play consumption-only website instruction is plain text and mutually exclusive with billing', () {
    final instruction=Subscription055i.playConsumptionInstruction({'purchase_mode':'consumption_only','website_upgrade_origin':'https://campuswalk.example'});
    expect(instruction,'To upgrade, open your browser and visit https://campuswalk.example. Sign in to your Campus Walk account to continue.');
    expect(Subscription055i.playConsumptionInstruction({'purchase_mode':'billing','website_upgrade_origin':'https://campuswalk.example'}),isNull);
    expect(Subscription055i.playConsumptionInstruction({'purchase_mode':'consumption_only','website_upgrade_origin':'http://campuswalk.example'}),isNull);
    expect(Subscription055i.playConsumptionInstruction({'purchase_mode':'consumption_only','website_upgrade_origin':'https://campuswalk.example/billing/'}),isNull);
  });
}
