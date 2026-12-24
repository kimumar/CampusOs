import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/widgets/feature_help_m01.dart';

void main() {
  testWidgets('feature guide shows the labelled question mark and ordered steps', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: Scaffold(body: FeatureHelpM01(feature: 'Courses', steps: ['Add a course.', 'Save it.']))));
    expect(find.byIcon(Icons.help_outline), findsOneWidget);
    await tester.tap(find.text('How to use'));
    await tester.pumpAndSettle();
    expect(find.text('How to use Courses'), findsOneWidget);
    expect(find.text('1. Add a course.'), findsOneWidget);
    expect(find.text('2. Save it.'), findsOneWidget);
    await tester.tap(find.text('Close'));
    await tester.pumpAndSettle();
    expect(find.text('How to use Courses'), findsNothing);
  });
}
