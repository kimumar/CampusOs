import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/core/app_theme.dart';
import 'package:campusos_mobile/widgets/campus_feedback056.dart';
import 'package:campusos_mobile/widgets/campus_page_header.dart';
import 'package:campusos_mobile/widgets/campus_course_card.dart';
import 'package:campusos_mobile/widgets/campus_lecture_card.dart';
import 'package:campusos_mobile/models/campus_course.dart';
import 'package:campusos_mobile/models/lecture_session.dart';

void main() {
  for (final theme in [CampusTheme.light, CampusTheme.dark, CampusTheme.nightComfort]) {
    testWidgets('shared visual components fit narrow screen and reduced motion', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(MaterialApp(theme: theme,
        builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(
          textScaler: TextScaler.linear(1.4), disableAnimations: true), child: child!),
        home: Scaffold(body: ListView(children: [
          CampusPageHeader(title: 'Academic Intelligence', actions: [TextButton(onPressed: () {}, child: const Text('Review records'))]),
          const CampusLoading056(label: 'Loading results…'),
          const Center(child: SizedBox(width: 80, height: 80, child: CampusProgress056(value: .75, color: Colors.purple))),
        ]))));
      await tester.pumpAndSettle();
      expect(find.text('Loading results…'), findsOneWidget);
      expect(tester.takeException(), isNull);

      // ListView can defer the progress card until it enters the viewport.
      // Exercise the actual scroll interaction before checking its contents.
      final progress = find.byType(CampusProgress056);
      await tester.scrollUntilVisible(progress, 100,
          scrollable: find.byType(Scrollable));
      await tester.pumpAndSettle();
      expect(progress, findsOneWidget);
      expect(find.descendant(of: progress, matching: find.text('75%')),
          findsOneWidget);
      final ring = tester.widget<CircularProgressIndicator>(find.descendant(
          of: progress, matching: find.byType(CircularProgressIndicator)));
      expect(ring.value, closeTo(.75, .0001));
      expect(tester.takeException(), isNull);
    });
    testWidgets('course and lecture actions wrap at large text scale', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final now = DateTime(2026, 12, 4);
      await tester.pumpWidget(MaterialApp(theme: theme,
        builder: (context, child) => MediaQuery(data: MediaQuery.of(context).copyWith(
          textScaler: TextScaler.linear(1.6), disableAnimations: true), child: child!),
        home: Scaffold(body: ListView(children: [
          CampusCourseCard(course: CampusCourse(id: 'test', code: 'MEC 451', title: 'Engineering design', units: 3, createdAt: now, updatedAt: now), onEdit: () {}, onDelete: () {}),
          CampusLectureCard(lecture: LectureSession(id: 'test', courseId: 'test', day: 1, startMinute: 600, endMinute: 720, venue: 'Engineering lecture theatre', lecturer: 'Lecturer', createdAt: now, updatedAt: now), courseCode: 'MEC 451'),
        ]))));
      await tester.pump();
      expect(find.text('Edit'), findsOneWidget);
      expect(find.text('Delete'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
