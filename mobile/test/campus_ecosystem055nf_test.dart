import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/screens/campus_network050.dart';
import 'package:campusos_mobile/screens/online_feature056.dart';

void main() {
  test('major modules have distinct entry paths and correct access labels', () {
    final modules = CampusModule055nf.values;
    expect(modules.map((m) => m.path).toSet(),
        {'connect/', 'circles/', 'opportunities/', 'worklife/'});
    expect(modules.where((m) => m.isFree).map((m) => m.path).toSet(),
        {'connect/', 'circles/', 'worklife/'});
    expect(CampusModule055nf.opportunities.accessLabel, 'Paid or complimentary');
    // The server owns the configurable quota; the directory must not promise
    // a fixed allowance independently of the current policy.
    expect(CampusModule055nf.circles.accessLabel, 'Free · session limits apply');
  });

  testWidgets('major cards open the appropriate parent, not nested tools', (tester) async {
    Widget? opened;
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: ListView(children: [
      CampusEcosystemCards(onOpen: (screen) async { opened = screen; }),
    ]))));
    expect(find.text('Quick CV Builder'), findsNothing);
    expect(find.text('My opportunity applications'), findsNothing);
    expect(find.text('Representative Centre'), findsNothing);
    expect(find.text('Campus Opportunities'), findsNothing);
    expect(find.text('WorkLife Tools'), findsNothing);
    for (final module in [CampusModule055nf.connect, CampusModule055nf.circles]) {
      final card = find.byKey(ValueKey('campus-module-${module.name}'));
      await tester.ensureVisible(card);
      await tester.tap(card);
      await tester.pump();
      expect(opened, isA<CampusModuleScreen>());
      expect((opened as CampusModuleScreen).module, module);
    }
  });

  testWidgets('restricted directory exposes only free modules', (tester) async {
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: ListView(children: const [
      CampusEcosystemCards(freeOnly: true),
    ]))));
    expect(find.text('Campus Connect'), findsOneWidget);
    expect(find.text('WorkLife Tools'), findsOneWidget);
    expect(find.text('Study Circles'), findsOneWidget);
    expect(find.text('Campus Opportunities'), findsNothing);
  });

  testWidgets('module gate prevents unauthenticated access and carries a deterministic Plus preview', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: CampusModuleScreen(module: CampusModule055nf.opportunities)));
    expect(find.text('Sign in again to use this feature.'), findsOneWidget);
    expect(find.byType(CampusFeedScreen), findsNothing);
    final gate=tester.widget<OnlineFeature056>(find.byType(OnlineFeature056));
    expect(gate.promotion,isNotNull);
  });
}
