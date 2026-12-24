import 'package:campusos_mobile/widgets/career_visual_r85.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('labels preserve unknown and provider-only evidence', () {
    expect(jobPayR85({}), 'Compensation not disclosed');
    expect(jobEligibilityR85({'nigeria_eligibility_status':'potential'}), 'Potentially eligible');
    expect(jobVerificationR85({'verification_method':'provider_status_api'}), 'Awaiting independent re-verification');
    expect(jobVerificationR85({'verification_method':'provider_status_api','provider_status_verified':true}), 'Provider status checked');
    expect(jobApplicationUriR85('http://example.com'), isNull);
    expect(jobApplicationUriR85('https://name@example.com'), isNull);
    expect(jobApplicationUriR85('https://example.com/jobs/1')?.host,'example.com');
  });
  for (final brightness in Brightness.values) {
    testWidgets('career card narrow, scaled text $brightness', (tester) async {
      await tester.binding.setSurfaceSize(const Size(320, 900));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      var opened = 0;
      await tester.pumpWidget(MaterialApp(theme: ThemeData(brightness:brightness,useMaterial3:true), home: MediaQuery(data: const MediaQueryData(textScaler: TextScaler.linear(1.8)), child: Scaffold(body: ListView(children: [CareerJobCardR85(job: const {'title':'Graduate engineering assistant with extended title','employer':'Example employer','payment_status':'unconfirmed','nigeria_eligibility_status':'potential','experience_status':'experience_not_stated'}, onTap: () => opened++)])))));
      expect(tester.takeException(),isNull);
      expect(find.text('Experience not stated'),findsOneWidget);
      await tester.tap(find.text('Graduate engineering assistant with extended title'));
      expect(opened,1);
    });
  }
}
