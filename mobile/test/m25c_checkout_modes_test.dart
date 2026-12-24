import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/subscription055i.dart';

void main() {
  group('M25C platform-specific checkout policy', () {
    const websiteUrl = 'https://campuswalk.com/billing/';

    test('website/PWA and permitted Android direct APK can use server checkout', () {
      expect(Subscription055i.websiteCheckoutAllowed(
        isWeb: true, isAndroid: false, isIos: false, raw: websiteUrl), isTrue);
      expect(Subscription055i.websiteCheckoutAllowed(
        isWeb: false, isAndroid: true, isIos: false, raw: websiteUrl), isTrue);
    });

    test('native iOS never receives a website checkout CTA without separate permission', () {
      expect(Subscription055i.websiteCheckoutAllowed(
        isWeb: false, isAndroid: false, isIos: true, raw: websiteUrl), isFalse);
    });

    test('Play consumption-only mode produces plain-text manual instructions only', () {
      final text = Subscription055i.playConsumptionInstruction({
        'purchase_mode': 'consumption_only',
        'website_upgrade_origin': 'https://campuswalk.com',
      });
      expect(text, contains('open your browser and visit https://campuswalk.com'));
      expect(Subscription055i.playConsumptionInstruction({
        'purchase_mode': 'billing',
        'website_upgrade_origin': 'https://campuswalk.com',
      }), isNull);
    });

    test('invalid website origin cannot become an instruction or checkout CTA', () {
      for (final invalid in [
        'http://campuswalk.com',
        'https://campuswalk.com/billing/',
        'https://user@campuswalk.com',
        'https://campuswalk.com?token=x',
      ]) {
        expect(Subscription055i.playConsumptionInstruction({
          'purchase_mode': 'consumption_only',
          'website_upgrade_origin': invalid,
        }), isNull);
        expect(Subscription055i.websiteCheckoutAllowed(
          isWeb: true, isAndroid: false, isIos: false, raw: invalid), invalid == websiteUrl ? isTrue : isFalse);
      }
    });
  });
}
