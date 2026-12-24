import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/widgets/sponsor_placement_r70.dart';

void main() {
  testWidgets('unverified/offline session renders no sponsored placement', (tester) async {
    await tester.pumpWidget(const MaterialApp(
      home: Scaffold(body: SponsorPlacementR70(placement: 'daily_missions')),
    ));
    await tester.pumpAndSettle();
    expect(find.text('Sponsored'), findsNothing);
    expect(find.text('View optional sponsored content'), findsNothing);
  });
}
