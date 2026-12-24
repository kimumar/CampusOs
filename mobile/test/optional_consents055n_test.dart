import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/screens/optional_consents055n.dart';
import 'package:campusos_mobile/services/auth_api.dart';

void main() {
  testWidgets('optional consent requires verified account and offers local help', (tester) async {
    final previous = AuthApi.account;
    AuthApi.account = null;
    addTearDown(() { AuthApi.account = previous; });
    await tester.pumpWidget(const MaterialApp(home: OptionalConsents055n()));
    expect(find.text('Verify your account.'), findsOneWidget);
    expect(find.byIcon(Icons.refresh), findsOneWidget);
    expect(find.text('Grant consent'), findsNothing);
    await tester.tap(find.text('How to use'));
    await tester.pumpAndSettle();
    expect(find.text('How to use Optional consent'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
