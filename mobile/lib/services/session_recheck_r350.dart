/// Foreground-only verification cadence. This class schedules requests; it
/// cannot grant or extend any local or online entitlement.
class SessionRecheckR350 {
  static const int periodicVerificationMs = 300000;
  static const int normalProbeMs = 30000;
  int _probeDueAt = 0;
  int _failedProbeDelay = normalProbeMs;
  int _retryDueAt = 0;
  int _failedVerificationDelay = normalProbeMs;
  bool _transportPending = false;

  static int _nextDelay(int value) =>
      value >= periodicVerificationMs ~/ 2 ? periodicVerificationMs : value * 2;

  bool probeDue(int nowMs, {required bool foreground}) =>
      foreground && nowMs >= _probeDueAt;

  void probeStarted(int nowMs) {
    _probeDueAt = nowMs + normalProbeMs;
  }

  void probeSucceeded(int nowMs) {
    _failedProbeDelay = normalProbeMs;
    _probeDueAt = nowMs + normalProbeMs;
  }

  void probeFailed(int nowMs) {
    _probeDueAt = nowMs + _failedProbeDelay;
    _failedProbeDelay = _nextDelay(_failedProbeDelay);
  }

  void verificationFinished(int nowMs,
      {required bool verified, required bool transportFailure}) {
    _transportPending = !verified && transportFailure;
    if (!_transportPending) {
      _failedVerificationDelay = normalProbeMs;
      _retryDueAt = 0;
      return;
    }
    _retryDueAt = nowMs + _failedVerificationDelay;
    _failedVerificationDelay = _nextDelay(_failedVerificationDelay);
  }

  bool shouldVerifyAfterProbe(int nowMs,
      {required bool foreground, required bool verified, required bool changedRevision}) =>
      foreground &&
      ((verified && changedRevision) ||
          (!verified && _transportPending && nowMs >= _retryDueAt));

  bool periodicVerificationDue(int elapsedMs,
      {required bool foreground, required bool verificationDue}) =>
      foreground && verificationDue && elapsedMs >= periodicVerificationMs;
}
