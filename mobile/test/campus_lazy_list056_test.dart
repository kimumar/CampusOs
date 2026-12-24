import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/core/app_theme.dart';
import 'package:campusos_mobile/widgets/campus_section_list056.dart';

void main() {
  testWidgets('large record list constructs only nearby cards and keeps controls', (tester) async {
    var built = 0;
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: CampusSectionList056(
      header: const [Text('Header')], footer: const [Text('Footer')], itemCount: 1000,
      itemBuilder: (_, i) { built++; return SizedBox(height: 70, child: Text('Record $i')); },
    ))));
    expect(find.text('Header'), findsOneWidget);
    expect(built, lessThan(40));
    expect(find.text('Record 999'), findsNothing);
    expect(tester.takeException(), isNull);
  });
  for (final theme in [CampusTheme.light, CampusTheme.dark, CampusTheme.nightComfort]) {
    testWidgets('feature banner supports narrow large text', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(MaterialApp(theme: theme, builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(1.6), disableAnimations: true), child: child!),
        home: const Scaffold(body: CampusSectionList056(header: [CampusFeatureBanner056(
          icon: Icons.school_outlined, title: 'Campus Opportunities', description: 'Review the original funding and eligibility evidence.')],
          itemCount: 0, itemBuilder: _empty))));
      expect(find.text('Campus Opportunities'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
Widget _empty(BuildContext context, int index) => const SizedBox.shrink();
