import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/core/auth_help_m06.dart';
import 'package:campusos_mobile/core/app_theme.dart';
import 'package:campusos_mobile/widgets/feature_help_m01.dart';
import 'package:campusos_mobile/widgets/campus_home_navigation056.dart';
import 'package:campusos_mobile/widgets/campus_form_sheet.dart';

void main() {
  test('all six actual auth modes have concise distinct guidance', () {
    expect(AuthHelpM06.guides.length, 6);
    expect(AuthHelpM06.guides.values.map((g) => g.$1).toSet().length, 6);
    for (final mode in AuthHelpM06.guides.keys) {
      expect(AuthHelpM06.forMode(mode).$2.length, 3);
    }
  });
  for (final theme in [CampusTheme.light, CampusTheme.dark, CampusTheme.nightComfort]) {
    testWidgets('large text help stays readable and close remains reachable', (tester) async {
      tester.view.physicalSize = const Size(320, 480);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(MaterialApp(theme: theme,
        builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(2)), child: child!),
        home: const Scaffold(body: Center(child: FeatureHelpM01(feature: 'Courses', steps: ['Enter course details.', 'Choose credit units.', 'Save the record.'])))));
      await tester.tap(find.text('How to use'));
      await tester.pumpAndSettle();
      expect(find.text('1. Enter course details.'), findsOneWidget);
      await tester.ensureVisible(find.text('Close'));
      await tester.tap(find.text('Close'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    });
  }
  testWidgets('short keyboard-constrained form keeps Save reachable', (tester) async {
    tester.view.physicalSize = const Size(320, 480);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var saved = false;
    await tester.pumpWidget(MaterialApp(builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(1.8), viewInsets: const EdgeInsets.only(bottom: 200)), child: child!),
      home: Scaffold(resizeToAvoidBottomInset: false, body: CampusFormSheet(title: 'Edit lecture', primaryLabel: 'Save lecture', helpSteps: const ['Choose a time.', 'Save.'], onPrimaryPressed: () => saved = true, child: const TextField(decoration: InputDecoration(labelText: 'Course code'))))));
    await tester.ensureVisible(find.text('Save lecture'));
    await tester.tap(find.text('Save lecture'));
    expect(saved, isTrue);
    expect(tester.takeException(), isNull);
  });
  testWidgets('scaled navigation can still select Profile', (tester) async {
    tester.view.physicalSize = const Size(320, 480);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    int? selected;
    await tester.pumpWidget(MaterialApp(builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(2)), child: child!), home: Scaffold(bottomNavigationBar: CampusHomeNavigation056(selectedIndex: 0, onDestinationSelected: (index) => selected = index))));
    await tester.ensureVisible(find.text('Profile'));
    await tester.tap(find.text('Profile'));
    expect(selected, 5);
    expect(tester.takeException(), isNull);
  });
}
