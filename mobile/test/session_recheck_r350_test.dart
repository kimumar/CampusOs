import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/session_recheck_r350.dart';

void main() {
  test('offline probe retries back off and never start in background', () {
    final p = SessionRecheckR350();
    expect(p.probeDue(0,foreground:false), isFalse);
    expect(p.probeDue(0,foreground:true), isTrue);
    p.probeStarted(0);
    p.probeFailed(0);
    expect(p.probeDue(29999,foreground:true), isFalse);
    expect(p.probeDue(30000,foreground:true), isTrue);
    p.probeStarted(30000);
    p.probeFailed(30000);
    expect(p.probeDue(89999,foreground:true), isFalse);
    expect(p.probeDue(90000,foreground:true), isTrue);
    p.probeSucceeded(90000);
    expect(p.probeDue(119999,foreground:true), isFalse);
    expect(p.probeDue(120000,foreground:true), isTrue);
  });
  test('unchanged revision can recover transport but not a server denial', () {
    final p = SessionRecheckR350();
    p.verificationFinished(0,verified:false,transportFailure:true);
    expect(p.shouldVerifyAfterProbe(30000,foreground:true,verified:false,changedRevision:false),isTrue);
    expect(p.shouldVerifyAfterProbe(30000,foreground:false,verified:false,changedRevision:true),isFalse);
    p.verificationFinished(30000,verified:false,transportFailure:true);
    expect(p.shouldVerifyAfterProbe(60000,foreground:true,verified:false,changedRevision:true),isFalse);
    expect(p.shouldVerifyAfterProbe(90000,foreground:true,verified:false,changedRevision:false),isTrue);
    p.verificationFinished(90000,verified:false,transportFailure:false);
    expect(p.shouldVerifyAfterProbe(120000,foreground:true,verified:false,changedRevision:true),isFalse);
    expect(p.shouldVerifyAfterProbe(120000,foreground:true,verified:true,changedRevision:true),isTrue);
    expect(p.shouldVerifyAfterProbe(120000,foreground:true,verified:true,changedRevision:false),isFalse);
    expect(p.periodicVerificationDue(300000,foreground:false,verificationDue:true),isFalse);
    expect(p.periodicVerificationDue(300000,foreground:true,verificationDue:true),isTrue);
  });
}
