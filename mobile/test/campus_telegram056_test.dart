import 'package:campusos_mobile/widgets/campus_telegram056.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('uses exact Campus Walk invitation', () {
    expect(CampusTelegram056.invitation.toString(), 'https://t.me/+eiphrpLnYXk0M2Rk');
    expect(CampusTelegram056.telegramApp.toString(), 'tg://join?invite=eiphrpLnYXk0M2Rk');
  });
  testWidgets('launches Telegram first without subscription checks', (tester) async {
    final calls = <Uri>[];
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: CampusTelegram056(
      launcher: (uri) async { calls.add(uri); return true; },
    ))));
    await tester.tap(find.text('Join Campus Walk Telegram'));
    await tester.pumpAndSettle();
    expect(calls, [CampusTelegram056.telegramApp]);
    expect(tester.takeException(), isNull);
  });
  testWidgets('unavailable Telegram app falls back to HTTPS invitation', (tester) async {
    final calls = <Uri>[];
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: CampusTelegram056(
      launcher: (uri) async { calls.add(uri); return uri.scheme == 'https'; },
    ))));
    await tester.tap(find.text('Join Campus Walk Telegram'));
    await tester.pumpAndSettle();
    expect(calls, [CampusTelegram056.telegramApp, CampusTelegram056.invitation]);
    expect(tester.takeException(), isNull);
  });
  testWidgets('launcher exceptions do not crash the profile', (tester) async {
    final calls = <Uri>[];
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: CampusTelegram056(
      launcher: (uri) async { calls.add(uri); throw StateError('Unavailable'); },
    ))));
    await tester.tap(find.text('Join Campus Walk Telegram'));
    await tester.pumpAndSettle();
    expect(calls, [CampusTelegram056.telegramApp, CampusTelegram056.invitation]);
    expect(find.text('Unable to open Telegram. Check your connection and try again.'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
