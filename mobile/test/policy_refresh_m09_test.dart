import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/policy_refresh_m09.dart';

void main() {
  testWidgets('confirmation invalidates without executing the action', (tester) async {
    String token = 'original';
    int actions = 0;
    await tester.pumpWidget(MaterialApp(home: PolicyConfirmationM09(
      revision: token, readRevision: () async => token,
      staleChild: const Text('Review again'),
      child: TextButton(onPressed: () => actions++, child: const Text('Confirm')),
    )));
    await tester.pump();
    expect(find.text('Confirm'), findsOneWidget);
    token = 'changed';
    await tester.pump(const Duration(seconds: 15));
    await tester.pump();
    expect(find.text('Confirm'), findsNothing);
    expect(find.text('Review again'), findsOneWidget);
    expect(actions, 0);
    await tester.pumpWidget(const SizedBox.shrink());
  });
  testWidgets('offline confirmation is held', (tester) async {
    await tester.pumpWidget(MaterialApp(home: PolicyConfirmationM09(
      revision: 'original', readRevision: () async => throw StateError('offline'),
      staleChild: const Text('Review again'),
      child: const Text('Confirm'),
    )));
    await tester.pump();
    expect(find.text('Review again'), findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
