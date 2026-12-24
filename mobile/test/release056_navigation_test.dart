import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/screens/campus_career056.dart';
import 'package:campusos_mobile/screens/campus_gigs_screen.dart';
import 'package:campusos_mobile/screens/campus_network050.dart';

void main() {
  for (final brightness in [Brightness.light, Brightness.dark]) {
    testWidgets('career siblings fit 320dp with scaled text ($brightness)', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(MaterialApp(theme: ThemeData(brightness: brightness),
        builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(1.4)), child: child!),
        home: const CampusCareer056()));
      expect(find.text('Campus Gigs'), findsOneWidget);
      expect(find.text('Campus Opportunities'), findsOneWidget);
      expect(find.byType(CampusGigsScreen), findsNothing);
      expect(find.byType(CampusFeedScreen), findsNothing);
      await tester.tap(find.text('Campus Opportunities'));
      await tester.pump();
      expect(find.text('Campus Gigs'), findsOneWidget);
      expect(find.text('Campus Opportunities'), findsOneWidget);
      expect(find.byType(CampusFeedScreen), findsNothing);
      expect(tester.takeException(), isNull);
      await tester.tap(find.text('Campus Gigs'));
      await tester.pump();
      expect(find.byType(CampusGigsScreen), findsNothing);
      expect(tester.takeException(), isNull);
    });
  }
}
