import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/core/biometric_presentation056.dart';

void main() {
  test('iOS Face ID and Touch ID use native type only', () {
    expect(biometricKind056(TargetPlatform.iOS, 'face_id').label, 'Face ID');
    expect(biometricKind056(TargetPlatform.iOS, 'touch_id').icon, Icons.fingerprint);
    expect(biometricKind056(TargetPlatform.iOS, 'fingerprint'), BiometricKind056.generic);
  });
  test('Android specific hints and generic fallback', () {
    expect(biometricKind056(TargetPlatform.android, 'fingerprint').label, 'Fingerprint');
    expect(biometricKind056(TargetPlatform.android, 'face').label, 'Face recognition');
    expect(biometricKind056(TargetPlatform.android, 'face_id'), BiometricKind056.generic);
    expect(biometricKind056(TargetPlatform.android, null), BiometricKind056.generic);
    expect(biometricKind056(TargetPlatform.windows, 'face_id'), BiometricKind056.generic);
  });
}
