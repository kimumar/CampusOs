import 'package:campusos_mobile/core/foreground_privacy056.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('protected session stays covered after cancellation and unlocks on success', (tester) async {
    var allowed = false;
    var touches = 0;
    await tester.pumpWidget(MaterialApp(builder: (context, child) => ForegroundPrivacy056(
      authenticated: true, sessionGeneration: 1, requiresUnlock: () async => true,
      verifyUnlock: () async => allowed, signOut: () async {}, child: child!,
    ), home: Scaffold(body: Center(child: TextButton(onPressed: () => touches++, child: const Text('Private course'))))));
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await tester.pump();
    expect(find.text('Campus Walk is protected'), findsOneWidget);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(find.text('Unlock'), findsOneWidget);
    await tester.tap(find.text('Unlock')); await tester.pumpAndSettle();
    expect(find.text('Campus Walk is protected'), findsOneWidget);
    expect(touches, 0);
    allowed = true;
    await tester.tap(find.text('Unlock')); await tester.pumpAndSettle();
    expect(find.text('Campus Walk is protected'), findsNothing);
    await tester.tap(find.text('Private course')); await tester.pump();
    expect(touches, 1);
  });
  testWidgets('unprotected session resumes without biometric prompt', (tester) async {
    var prompts = 0;
    await tester.pumpWidget(MaterialApp(builder: (context, child) => ForegroundPrivacy056(
      authenticated: true, sessionGeneration: 1, requiresUnlock: () async => false,
      verifyUnlock: () async { prompts++; return true; }, signOut: () async {}, child: child!,
    ), home: const Scaffold(body: Text('Academic records'))));
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(find.text('Campus Walk is protected'), findsNothing);
    expect(prompts, 0);
  });
}
