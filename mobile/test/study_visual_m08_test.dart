import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/widgets/study_visual_m08.dart';

void main() {
  for (final brightness in Brightness.values) {
    testWidgets('study layout wraps at narrow width and large text ($brightness)', (tester) async {
      await tester.binding.setSurfaceSize(const Size(320, 640));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpWidget(MaterialApp(
        theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: Colors.deepPurple, brightness: brightness)),
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(2)),
          child: child!,
        ),
        home: const Scaffold(body: StudyPageM08(children: [
          StudyHeroM08(title: 'Make time for what matters', subtitle: 'Build a realistic study plan around your timetable.', icon: Icons.school_outlined, eyebrow: 'ACADEMIC AUTOPILOT'),
          StudyPanelM08(title: 'Your revision priorities', icon: Icons.event_note, children: [
            StudyProgressM08(value: 45, target: 90, label: '45 minutes planned out of 90 available'),
            StudyNoticeM08(message: 'No topic evidence yet. Complete a recall activity or mock.'),
          ]),
        ])),
      ));
      expect(find.text('Make time for what matters'), findsOneWidget);
      await tester.scrollUntilVisible(find.text('50%'), 180);
      expect(find.text('50%'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
  testWidgets('answer cards dispatch only enabled callbacks', (tester) async {
    var taps = 0;
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: Column(children: [
      StudyAnswerM08(index: 0, label: 'A long practice answer that may wrap across several lines.', selected: false, onPressed: () => taps++),
      const StudyAnswerM08(index: 1, label: 'Disabled answer', selected: true, onPressed: null),
    ]))));
    await tester.tap(find.text('A long practice answer that may wrap across several lines.'));
    await tester.tap(find.text('Disabled answer'));
    expect(taps, 1);
    expect(tester.takeException(), isNull);
  });
  testWidgets('undefined progress is not presented as a measured zero', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: Scaffold(body: StudyProgressM08(value: 0, target: 0, label: 'No target yet'))));
    expect(find.text('—'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
